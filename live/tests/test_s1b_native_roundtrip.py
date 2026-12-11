"""Ordered memory transport through original Live and Tag correlation owners."""
import asyncio
import base64
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from live.sophon_live import realtime
from live.sophon_live.adapters import VllmOmniAdapter
from live.sophon_live.s1_application import S1ApplicationSession, ApplicationError
from live.sophon_live.s1_routes import RouteSession
from live.tests.test_mario_integration import MemoryWS
from live.tests.test_s1_application import Peer
import test_s1b_native_correlation as native

POLICY = 's1b_direct_readonly_v1'


class NativeWire:
    def __init__(self, control):
        self.control=control; self.q=asyncio.Queue(); self.frames=[]; self.updates=[]
        control._out.emit=lambda event:self.q.put_nowait(json.dumps(event))
        control._out.emit_error=lambda code,message,**kw:self.q.put_nowait(json.dumps({
            'type':'error','error':{'code':code,'message':message,**kw}}))

    async def send(self, raw):
        event=json.loads(raw)
        if event['type']=='session.update':
            self.updates.append(event)
            await self.control.on_session_update(event['session'],realtime_event_id=event['event_id'])
        else:
            assert set(event)=={'type','audio','format','sample_rate_hz'}
            assert event['type']=='input_audio_buffer.append'
            pcm=np.frombuffer(base64.b64decode(event['audio']),'<f4')
            buf=self.control._ctx.model_state.audio_buffer
            self.frames.append((buf.input_item_id,pcm.copy()))
            # Installed runner strips append metadata; no ID is injected here.
            buf.prepare_append({k:event[k] for k in ('audio','format','sample_rate_hz')},
                operation_id='memory_append',chunk_period_ms=20,allow_emit=False)

    def __aiter__(self):return self
    async def __anext__(self):
        raw=await self.q.get()
        if raw is None:raise StopAsyncIteration
        return raw
    async def close(self):self.q.put_nowait(None)


class OnePoll:
    def __init__(self, events):self.events=events;self.calls=0
    def get(self,*args,**kwargs):
        self.calls+=1; outer=self
        class Response:
            async def __aenter__(self):
                if outer.calls>1:raise asyncio.CancelledError
                return self
            async def __aexit__(self,*args):return False
            async def json(self):return {'events':outer.events}
        return Response()
    async def close(self):pass


class NativeRoundtripTests(unittest.IsolatedAsyncioTestCase):
    async def make(self):
        ctl,buf,native_state,acks,errors,ns=native.NativeMetadataHandlerTests().make()
        route=RouteSession('s1_b','session_roundtrip',s1b_direct_readonly=True)
        wire=NativeWire(ctl)
        engine=VllmOmniAdapter('ws://native.invalid/v1/realtime','http://bridge.invalid')
        engine.ws=wire;engine.key=buf.bridge_key
        engine.cfg={'instructions':route.instructions,'extra_body':{'tools':route.tools}}
        engine._tasks=[asyncio.create_task(engine._recv())]
        instruction_updates=[]
        async def initial_only(text):instruction_updates.append(text);return True,None
        engine.set_instructions=initial_only
        with patch.object(realtime.backend,'MODEL',''):
            gateway=realtime.RealtimeSession(MemoryWS(),SimpleNamespace(s1b_direct_readonly=True,mode='debug'),
                None,asyncio.Lock(),lambda pcm,source,target:pcm,'synthetic')
        gateway.engine=engine
        self.addAsyncCleanup(gateway.close)
        self.addAsyncCleanup(route.close)
        await gateway.on_update({'session':{'tools':route.tools,'tool_execution_policy':POLICY,
            'audio':{'input':{'format':{'type':'audio/pcm','rate':16000}}}}})
        return gateway,engine,wire,ctl,buf,route,instruction_updates

    async def feed(self,gateway):
        quiet=np.zeros(3200,dtype='<i2');voice=np.full(6400,5000,dtype='<i2')
        with patch.object(realtime,'VAD_KIND','energy'):
            for pcm in (quiet,voice):
                await gateway.on_event({'type':'input_audio_buffer.append',
                    'audio':base64.b64encode(pcm.tobytes()).decode()})
        return np.concatenate([quiet,voice]).astype(np.float32)/32768

    async def application(self,gateway,route):
        upstream=Peer();browser=Peer()
        app=S1ApplicationSession(browser,upstream,'s1_b',lambda *args:route)
        self.addAsyncCleanup(app.close)
        await app.on_upstream({'type':'session.created','session':{'id':route.session_id}})
        for event in gateway.ws.events:
            if event['type'] in ('session.updated','input_audio_buffer.speech_started'):
                await app.on_upstream(event)
        return app,upstream

    def publish(self,ctl,buf):
        buf.pending_reply=True
        reservation=buf.prepare_append({'audio':'','format':'pcm_f32le','sample_rate_hz':16000},
            operation_id='reply_reservation',chunk_period_ms=20,allow_emit=True)
        payload=reservation.payload;reservation.commit()
        _,info=native.plan_reply(ctl._ctx.plugin,buf,payload)
        ctl._ctx.plugin._announce(info)
        return info,ctl._bridge_events[-1][1]

    async def test_real_ordered_producer_gateway_application_executes_once(self):
        gateway,engine,wire,ctl,buf,route,updates=await self.make()
        expected=await self.feed(gateway)
        self.assertIsNotNone(gateway.user_item)
        self.assertTrue(all(owner==gateway.user_item for owner,pcm in wire.frames if np.any(pcm)))
        np.testing.assert_array_equal(np.concatenate([pcm for _,pcm in wire.frames]),expected)
        self.assertEqual(len(updates),1)  # Initial config only; no metadata prompt reload.
        info,published=self.publish(ctl,buf)
        self.assertEqual(info['input_item_id'],gateway.user_item)
        self.assertEqual(published['input_item_id'],gateway.user_item)
        self.assertEqual(len(ctl._bridge_events),1)
        engine._http=OnePoll([published]);await engine._poll()
        gateway._queue_tool(await engine.q.get())
        await asyncio.wait_for(gateway._tool_queue.join(),2)
        proposals=[e for e in gateway.ws.events if e['type']=='response.function_call_arguments.done']
        self.assertEqual(len(proposals),1)
        app,upstream=await self.application(gateway,route)
        await app.on_upstream(proposals[0])
        self.assertEqual(app.claims[published['call_id']][2],gateway.user_item)
        continued=asyncio.Event()
        async def receipt(raw):
            event=json.loads(raw);upstream.sent.append(event)
            if event['type']=='conversation.item.create':
                await app.on_upstream({'type':'conversation.item.created','item':event['item']})
            elif event['type']=='response.create':continued.set()
        upstream.send=receipt
        task=asyncio.create_task(app.execute_tools());app.tasks.append(task)
        await asyncio.wait_for(continued.wait(),2)
        outputs=[e['item'] for e in upstream.sent if e['type']=='conversation.item.create']
        self.assertEqual(len(outputs),1)
        result=json.loads(outputs[0]['output'])
        self.assertEqual(result['status'],'skill')
        self.assertEqual(result['result']['vehicle_id'],'DEMO_CAR')
        self.assertEqual(result['result']['seats'],4)
        self.assertEqual(route.snapshot()['operations'],1)
        self.assertEqual(route.snapshot()['current_script'],'Script_1')

    async def test_actual_old_producer_token_and_missing_mismatched_tokens_rejected(self):
        gateway,engine,wire,ctl,buf,route,_=await self.make()
        await self.feed(gateway)
        info,published=self.publish(ctl,buf);old=gateway.user_item
        new=gateway._user()
        await engine.send_audio(np.zeros(320,np.float32),input_item_id=new)
        await gateway.send({'type':'input_audio_buffer.speech_started','item_id':new})
        self.assertNotEqual(old,new)
        app,_=await self.application(gateway,route)
        for index,owner in enumerate((None,'unbound_source',old)):
            event=dict(published,call_id=published['call_id']+'_'+str(index))
            if owner is None:event.pop('input_item_id')
            else:event['input_item_id']=owner
            gateway._queue_tool(event)
            await asyncio.wait_for(gateway._tool_queue.join(),2)
            proposal=dict(type='response.function_call_arguments.done',call_id=event['call_id'],
                name=event['name'],arguments=json.dumps(event['arguments']))
            if owner is not None:proposal['input_item_id']=owner
            with self.assertRaises(ApplicationError):await app.on_upstream(proposal)
        self.assertFalse(gateway.calls);self.assertFalse(app.claims)
        self.assertEqual(route.snapshot()['operations'],0)
        # Even an already planned A cannot later publish under B.
        before=len(ctl._bridge_events);ctl._ctx.plugin._announce(info)
        self.assertEqual(len(ctl._bridge_events),before)
        self.assertEqual(info['input_item_id'],old)


def _make_projection_harness():
    """Return real vllm_omni projection classes when installed, else exact-contract stubs."""
    import contextlib
    from collections.abc import Mapping
    from dataclasses import dataclass, field, fields, replace
    import sys
    import types
    from uuid import uuid4

    try:
        from vllm_omni.engine.duplex.config import DuplexSessionState
        from vllm_omni.engine.duplex.realtime_events import (
            RealtimeProjectionState,
            project_internal_event,
            realtime_session_payload,
        )
        from vllm_omni.engine.duplex.session.emitter import SessionEmitter
        from vllm_omni.protocol.duplex.events import ErrorEvent, SessionUpdated, error_event

        return contextlib.nullcontext({
            "real_vllm_omni": True,
            "DuplexSessionState": DuplexSessionState,
            "RealtimeProjectionState": RealtimeProjectionState,
            "project_internal_event": project_internal_event,
            "realtime_session_payload": realtime_session_payload,
            "SessionEmitter": SessionEmitter,
            "SessionUpdated": SessionUpdated,
            "ErrorEvent": ErrorEvent,
            "error_event": error_event,
            "replace": replace,
        })
    except ImportError:
        pass

    @dataclass
    class _StubProjectionState:
        session_id: str = ""
        model: str = ""
        initial_session_update: bool = False
        input_audio_format: str = "pcm_f32le"
        output_audio_format: str = "pcm16"
        input_sample_rate_hz: int = 16000
        output_sample_rate_hz: int = 24000

    def _wire_value(value):
        if isinstance(value, Mapping):
            return {str(k): _wire_value(v) for k, v in value.items()}
        if isinstance(value, (tuple, list)):
            return [_wire_value(v) for v in value]
        return value

    def _new_event_id():
        return f"event_{uuid4().hex}"

    _id_fields = frozenset({"session_id", "epoch", "event_id"})

    @dataclass(frozen=True, slots=True, kw_only=True)
    class _RealtimeEvent:
        wire_type = ""
        session_id: str = ""
        epoch: int | None = None
        event_id: str = field(default_factory=_new_event_id)

        def _wire_fields(self):
            return {
                f.name: _wire_value(getattr(self, f.name))
                for f in fields(self)
                if f.name not in _id_fields
            }

        def to_realtime(self):
            return {"type": self.wire_type, "event_id": self.event_id, **self._wire_fields()}

    @dataclass(frozen=True, slots=True, kw_only=True)
    class _SessionUpdated(_RealtimeEvent):
        wire_type = "session.updated"
        session: Mapping[str, object] = field(default_factory=dict)

    @dataclass(frozen=True, slots=True, kw_only=True)
    class _ErrorEvent(_RealtimeEvent):
        wire_type = "error"
        code: str = "internal_error"
        message: str = ""
        related_event_id: str | None = None
        extra: Mapping[str, object] = field(default_factory=dict)

        def _wire_fields(self):
            err = {"type": "invalid_request_error", "code": self.code, "message": self.message}
            if self.related_event_id:
                err["event_id"] = self.related_event_id
            err.update(_wire_value(self.extra))
            return {"error": err}

    def _error_event(code, message, *, event_id=None, extra=None):
        return _ErrorEvent(
            code=code,
            message=message,
            related_event_id=event_id if isinstance(event_id, str) and event_id else None,
            extra=dict(extra or {}),
        )

    def _realtime_session_payload(state, session):
        payload = dict(session) if isinstance(session, Mapping) else {}
        payload.setdefault("object", "realtime.session")
        payload.setdefault("type", "realtime")
        payload.setdefault("id", payload.get("id") or state.session_id)
        payload.setdefault("model", payload.get("model") or state.model)
        payload.setdefault("input_audio_format", state.input_audio_format)
        payload.setdefault("output_audio_format", state.output_audio_format)
        payload.setdefault("modalities", payload.get("modalities") or ["text", "audio"])
        payload.setdefault("output_modalities", payload.get("output_modalities") or payload.get("modalities"))
        payload.setdefault("audio", {
            "input": {"format": {"type": "audio/pcm", "rate": state.input_sample_rate_hz},
                      "sample_rate_hz": state.input_sample_rate_hz},
            "output": {"format": {"type": "audio/pcm", "rate": state.output_sample_rate_hz}},
        })
        return payload

    def _project_internal_event(state, event):
        if event.get("type") == "session.updated":
            return [_SessionUpdated(session=_realtime_session_payload(state, event.get("session")))]
        raise AssertionError(f"unexpected internal event type: {event.get('type')!r}")

    class _StubSessionEmitter:
        def __init__(self, ctx, *, promote_deferred_overlap):
            self._ctx = ctx
            self._promote_deferred_overlap = promote_deferred_overlap
            self._projector = ctx.session.projector

        def require_projector(self):
            if self._projector is None:
                s = self._ctx.session
                self._projector = _StubProjectionState(
                    session_id=s.session_id, model=s.config.model, initial_session_update=False,
                )
                self._ctx.session.projector = self._projector
            return self._projector

        def emit_events(self, events):
            for ev in events:
                self._ctx.manager.emit(self._ctx.session, ev)

        def emit_error(self, code, message, *, event_id=None, retryable=None):
            extra = {} if retryable is None else {"retryable": retryable}
            self.emit_events([_error_event(code, message, event_id=event_id, extra=extra)])

        def emit(self, payload):
            self.emit_events(_project_internal_event(self.require_projector(), payload))

    @contextlib.contextmanager
    def _patched_modules():
        mods = {
            "vllm_omni": types.ModuleType("vllm_omni"),
            "vllm_omni.engine": types.ModuleType("vllm_omni.engine"),
            "vllm_omni.engine.duplex": types.ModuleType("vllm_omni.engine.duplex"),
            "vllm_omni.engine.duplex.realtime_events": types.ModuleType("vllm_omni.engine.duplex.realtime_events"),
            "vllm_omni.protocol": types.ModuleType("vllm_omni.protocol"),
            "vllm_omni.protocol.duplex": types.ModuleType("vllm_omni.protocol.duplex"),
            "vllm_omni.protocol.duplex.events": types.ModuleType("vllm_omni.protocol.duplex.events"),
        }
        mods["vllm_omni.engine.duplex.realtime_events"].realtime_session_payload = _realtime_session_payload
        mods["vllm_omni.engine.duplex.realtime_events"].project_internal_event = _project_internal_event
        mods["vllm_omni.engine.duplex.realtime_events"].RealtimeProjectionState = _StubProjectionState
        mods["vllm_omni.protocol.duplex.events"].SessionUpdated = _SessionUpdated
        mods["vllm_omni.protocol.duplex.events"].ErrorEvent = _ErrorEvent
        mods["vllm_omni.protocol.duplex.events"].error_event = _error_event
        with patch.dict(sys.modules, mods):
            yield {
                "real_vllm_omni": False,
                "DuplexSessionState": SimpleNamespace(OPEN="open", CLOSED="closed"),
                "RealtimeProjectionState": _StubProjectionState,
                "project_internal_event": _project_internal_event,
                "realtime_session_payload": _realtime_session_payload,
                "SessionEmitter": _StubSessionEmitter,
                "SessionUpdated": _SessionUpdated,
                "ErrorEvent": _ErrorEvent,
                "error_event": _error_event,
                "replace": replace,
            }

    return _patched_modules()


class ProjectedNativeWire:
    """Exercise real/contract SessionEmitter -> manager.emit(replace) -> to_realtime() -> adapter."""

    def __init__(self, control, harness):
        self.control = control
        self.q = asyncio.Queue()
        self.wire_out = []
        self.typed_out = []
        self.frames = []
        self.updates = []
        replace_fn = harness["replace"]

        class _Manager:
            def emit(_, session, event):
                bound = replace_fn(event, session_id=session.session_id, epoch=session.epoch)
                self.typed_out.append(bound)
                payload = bound.to_realtime()
                self.wire_out.append(payload)
                self.q.put_nowait(json.dumps(payload))

        control._ctx.manager = _Manager()
        control._out = harness["SessionEmitter"](control._ctx, promote_deferred_overlap=lambda *_: None)

    async def send(self, raw):
        event = json.loads(raw)
        if event["type"] == "session.update":
            self.updates.append(event)
            await self.control.on_session_update(event["session"], realtime_event_id=event["event_id"])
        else:
            assert set(event) == {"type", "audio", "format", "sample_rate_hz"}
            assert event["type"] == "input_audio_buffer.append"
            pcm = np.frombuffer(base64.b64decode(event["audio"]), "<f4")
            buf = self.control._ctx.model_state.audio_buffer
            self.frames.append((buf.input_item_id, pcm.copy()))
            buf.prepare_append(
                {k: event[k] for k in ("audio", "format", "sample_rate_hz")},
                operation_id="projected_append",
                chunk_period_ms=20,
                allow_emit=False,
            )

    def __aiter__(self):
        return self

    async def __anext__(self):
        raw = await self.q.get()
        if raw is None:
            raise StopAsyncIteration
        return raw

    async def close(self):
        self.q.put_nowait(None)


class ProjectedOwnershipAckTests(unittest.IsolatedAsyncioTestCase):
    async def make_projected(self, harness):
        ctl, buf, session, _, _, _ = native.NativeMetadataHandlerTests().make()
        session.session_id = "native_session"
        session.epoch = 3
        session.state = harness["DuplexSessionState"].OPEN
        session.config.model = "Sophon-Realtime-32B-Tag"
        session.projector = harness["RealtimeProjectionState"](
            session_id="native_session",
            model="Sophon-Realtime-32B-Tag",
            initial_session_update=False,
        )
        ctl._ctx.run = SimpleNamespace(closing=False, close_reason=None)
        ctl._ctx.model_state.input_since_commit = False
        ctl._ctx.model_state.deferred_response_create = False
        ctl._ctx.model_state.deferred_precreate_response = False

        async def _ordinary_on_session_update(payload, *, realtime_event_id=None):
            public = dict(session.as_public_dict())
            if isinstance(payload.get("metadata"), dict):
                public["metadata"] = dict(payload["metadata"])
            patched._out.emit({"type": "session.updated", "session": public})

        ns_cls = native.original_classes(
            "tag/plugin/sophon_realtime/duplex.py",
            ["_input_metadata_update", "_input_metadata_patch"],
            {"SophonBuffer": type(buf), "DuplexRuntimeConfigError": ValueError},
        )

        class _RealLikeControl:
            async def on_session_update(self, payload, *, realtime_event_id=None):
                return await _ordinary_on_session_update(payload, realtime_event_id=realtime_event_id)

        ns_cls["_input_metadata_patch"](SimpleNamespace(Control=_RealLikeControl))
        patched = _RealLikeControl()
        patched._ctx = ctl._ctx
        patched._wait_for_append_tail = ctl._wait_for_append_tail
        patched._bridge_events = ctl._bridge_events

        wire = ProjectedNativeWire(patched, harness)
        adapter = VllmOmniAdapter("ws://native.invalid/v1/realtime", "http://bridge.invalid")
        adapter.ws = wire
        adapter.key = buf.bridge_key
        adapter.cfg = {"instructions": session.config.instructions, "extra_body": {"tools": session.config.tools}}
        adapter._input_ack_timeout_s = 0.25
        adapter._tasks = [asyncio.create_task(adapter._recv())]
        self.addAsyncCleanup(adapter.close)
        return patched, buf, session, wire, adapter

    async def test_raw_emitter_emit_drops_initiating_event_id(self):
        with _make_projection_harness() as harness:
            ctl, _, _, wire, _ = await self.make_projected(harness)
            ctl._out.emit({
                "type": "session.updated",
                "event_id": "evt_should_be_dropped_by_projection",
                "session": {"id": "native_session", "metadata": {"input_item_id": "input_A"}},
            })
            self.assertEqual(len(wire.wire_out), 1)
            emitted = wire.wire_out[0]
            self.assertEqual(emitted["type"], "session.updated")
            self.assertTrue(emitted["event_id"].startswith("event_"))
            self.assertNotEqual(emitted["event_id"], "evt_should_be_dropped_by_projection")
            self.assertEqual(emitted["session"]["metadata"]["input_item_id"], "input_A")

    async def test_input_metadata_update_through_projection_satisfies_strict_adapter(self):
        with _make_projection_harness() as harness:
            ctl, buf, session, wire, adapter = await self.make_projected(harness)
            cfg_before, runtime_before, tools_before = session.config, session.runtime_config, session.config.tools

            idle_pcm = np.zeros(320, dtype=np.float32)
            await asyncio.wait_for(adapter.send_audio(idle_pcm, input_item_id=None), 1.0)
            self.assertTrue(buf.input_correlation)
            self.assertIsNone(buf.input_item_id)
            self.assertEqual(len(wire.updates), 1)
            self.assertEqual(len(wire.wire_out), 1)
            self.assertEqual(wire.wire_out[0]["type"], "session.updated")
            self.assertEqual(wire.wire_out[0]["event_id"], wire.updates[0]["event_id"])
            self.assertTrue(wire.wire_out[0]["event_id"].startswith("evt_"))
            self.assertEqual(wire.wire_out[0]["session"]["object"], "realtime.session")
            self.assertEqual(wire.wire_out[0]["session"]["id"], "native_session")
            self.assertEqual(
                wire.wire_out[0]["session"]["metadata"],
                {"retained": "value", "input_item_id": None},
            )
            self.assertEqual(wire.typed_out[0].session_id, "native_session")
            self.assertEqual(wire.typed_out[0].epoch, 3)

            voice_pcm = np.full(640, 0.25, dtype=np.float32)
            await asyncio.wait_for(adapter.send_audio(voice_pcm, input_item_id="input_A"), 1.0)
            self.assertEqual(buf.input_item_id, "input_A")
            self.assertEqual(len(wire.updates), 2)
            self.assertEqual(len(wire.wire_out), 2)
            self.assertEqual(wire.wire_out[1]["event_id"], wire.updates[1]["event_id"])
            self.assertEqual(
                wire.wire_out[1]["session"]["metadata"],
                {"retained": "value", "input_item_id": "input_A"},
            )
            self.assertEqual([owner for owner, _ in wire.frames], [None, "input_A"])
            np.testing.assert_array_equal(wire.frames[0][1], idle_pcm)
            np.testing.assert_array_equal(wire.frames[1][1], voice_pcm)
            self.assertIs(session.config, cfg_before)
            self.assertIs(session.runtime_config, runtime_before)
            self.assertIs(session.config.tools, tools_before)
            self.assertEqual(session.config_generation, 7)

    async def test_ordinary_projected_session_update_still_gets_server_id_and_is_rejected(self):
        with _make_projection_harness() as harness:
            ctl, buf, _, wire, adapter = await self.make_projected(harness)
            await ctl.on_session_update({"metadata": {"other": True}}, realtime_event_id="evt_ordinary_1")
            self.assertFalse(buf.input_correlation)
            self.assertEqual(len(wire.wire_out), 1)
            self.assertTrue(wire.wire_out[0]["event_id"].startswith("event_"))

            adapter._input_ack_timeout_s = 0.05
            orig_send = wire.send

            async def _generic_echo_send(raw):
                ev = json.loads(raw)
                if ev["type"] == "session.update":
                    ctl._out.emit({
                        "type": "session.updated",
                        "event_id": ev["event_id"],
                        "session": {"id": "native_session", "metadata": {"input_item_id": "input_A"}},
                    })
                else:
                    await orig_send(raw)

            wire.send = _generic_echo_send
            with self.assertRaises(RuntimeError) as caught:
                await adapter.send_audio(np.ones(320, dtype=np.float32), input_item_id="input_A")
            self.assertIn("timed out", str(caught.exception))
            self.assertEqual(wire.frames, [])

    async def test_projected_append_tail_failure_and_stale_owner_fail_closed_fast(self):
        with _make_projection_harness() as harness:
            ctl, buf, _, wire, adapter = await self.make_projected(harness)
            adapter._input_ack_timeout_s = 2.0

            async def _fail_tail():
                return False

            ctl._wait_for_append_tail = _fail_tail
            with self.assertRaises(RuntimeError) as caught:
                await asyncio.wait_for(
                    adapter.send_audio(np.ones(320, dtype=np.float32), input_item_id="input_A"),
                    1.0,
                )
            self.assertIn("was not confirmed", str(caught.exception))
            self.assertFalse(buf.input_correlation)
            self.assertIsNone(buf.input_item_id)
            self.assertEqual(wire.frames, [])
            self.assertEqual(wire.wire_out[-1]["type"], "error")
            self.assertEqual(wire.wire_out[-1]["error"]["event_id"], wire.updates[-1]["event_id"])

        with _make_projection_harness() as harness:
            ctl, buf, _, wire, adapter = await self.make_projected(harness)
            adapter._input_ack_timeout_s = 2.0
            await asyncio.wait_for(adapter.send_audio(np.ones(160, dtype=np.float32), input_item_id="input_A"), 1.0)
            await asyncio.wait_for(adapter.send_audio(np.ones(160, dtype=np.float32), input_item_id="input_B"), 1.0)
            with self.assertRaises(RuntimeError) as caught:
                await asyncio.wait_for(
                    adapter.send_audio(np.ones(160, dtype=np.float32), input_item_id="input_A"),
                    1.0,
                )
            self.assertIn("was not confirmed", str(caught.exception))
            self.assertEqual(buf.input_item_id, "input_B")
            self.assertEqual([owner for owner, _ in wire.frames], ["input_A", "input_B"])
            self.assertEqual(wire.wire_out[-1]["type"], "error")
            self.assertEqual(wire.wire_out[-1]["error"]["event_id"], wire.updates[-1]["event_id"])

class SoftOnsetProvenanceTests(unittest.IsolatedAsyncioTestCase):
    make = NativeRoundtripTests.make
    publish = NativeRoundtripTests.publish

    async def test_native_voiced_soft_prefix_waits_for_real_owner_before_reservation(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        gateway.in_fmt = ('pcm',16000)
        source = np.concatenate([np.zeros(320*12,np.int16),np.full(320*2,426,np.int16),
                                 np.full(320*20,5000,np.int16)])
        with patch.object(realtime,'VAD_KIND','energy'):
            for offset in range(0,len(source),197):
                await gateway.on_event({'type':'input_audio_buffer.append',
                    'audio':base64.b64encode(source[offset:offset+197].tobytes()).decode()})
        np.testing.assert_array_equal(np.concatenate([pcm for _,pcm in wire.frames]),source/32768)
        owners = [owner for owner,pcm in wire.frames if np.any(np.abs(pcm)>.012)]
        self.assertTrue(owners)
        self.assertTrue(all(owner==gateway.user_item for owner in owners))
        self.assertEqual(buf.utt_input_item_id,gateway.user_item)
        info,event = self.publish(ctl,buf)
        self.assertEqual(info['input_item_id'],gateway.user_item)
        self.assertEqual(event['input_item_id'],gateway.user_item)
        self.assertEqual(len(ctl._bridge_events),1)

    async def test_pinned_real_onsets_remain_bound_through_original_buffer_and_planner(self):
        import hashlib
        import wave
        from test_logging_boundaries import original_classes
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        gateway.in_fmt = ('pcm',24000)
        gateway.resample = original_classes('live/sophon_live/gateway.py',['resample'],{'np':np})['resample']
        pins = ('8e6583aabbd53ed616e62c000077c6c7528a8ea682b59690f92d093d79e1045a',
                '9e6504f6af8114f4112a98284c2fa972b58cf85dd05f5f09c4e452a168256016')
        with patch.object(realtime,'VAD_KIND','energy'):
            for turn,pin in enumerate(pins,1):
                with self.subTest(turn=turn):
                    path=native.ROOT/f'live/cases/s1b-tool-flow-v1/turn{turn}.wav'
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),pin)
                    with wave.open(str(path),'rb') as wav:
                        self.assertEqual((wav.getframerate(),wav.getnchannels(),wav.getsampwidth()),(24000,1,2))
                        raw=wav.readframes(wav.getnframes())
                    for offset in range(0,len(raw),4800):
                        await gateway.on_event({'type':'input_audio_buffer.append',
                            'audio':base64.b64encode(raw[offset:offset+4800]).decode()})
                    self.assertEqual(buf.utt_input_item_id,gateway.user_item)
                    info,event=self.publish(ctl,buf)
                    self.assertEqual(info['input_item_id'],gateway.user_item)
                    self.assertEqual(event['input_item_id'],gateway.user_item)
                    ctl._ctx.plugin._reqs.clear()  # model-free terminal boundary, not native execution
                    buf.inflight_t=0.;buf.t_reply=0.  # no premature merge across completed fixture turns

    async def test_silero_soft_onset_keeps_native_energy_sample_origin(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        gateway.in_fmt=('pcm',16000)
        class SyntheticSilero:
            def run(self, _, feed):
                probability=.9 if np.max(np.abs(feed['input'][0,64:]))>.05 else .01
                return np.array([[probability]],np.float32),feed['state']
        source=np.concatenate([np.zeros(512*12,np.int16),np.full(512,426,np.int16),
                               np.full(512*6,5000,np.int16)])
        with patch.object(realtime,'VAD_KIND','silero'), patch.object(realtime,'VAD_START_MS',96), \
                patch.object(realtime,'_silero',return_value=SyntheticSilero()):
            for offset in range(0,len(source),197):
                await gateway.on_event({'type':'input_audio_buffer.append',
                    'audio':base64.b64encode(source[offset:offset+197].tobytes()).decode()})
        np.testing.assert_array_equal(np.concatenate([pcm for _,pcm in wire.frames]),source/32768)
        self.assertTrue(all(owner==gateway.user_item for owner,pcm in wire.frames if np.any(np.abs(pcm)>.012)))
        self.assertEqual(buf.utt_input_item_id,gateway.user_item)
        _,event=self.publish(ctl,buf)
        self.assertEqual(event['input_item_id'],gateway.user_item)

    async def append_pcm(self, gateway, pcm):
        await gateway.on_event({'type':'input_audio_buffer.append',
            'audio':base64.b64encode(pcm.astype('<i2').tobytes()).decode()})

    async def test_unresolved_soft_only_onset_rolls_with_bounded_emitted_metadata(self):
        for prior in (None, 'input_A'):
            with self.subTest(prior_owner=prior):
                gateway,engine,wire,ctl,buf,route,_ = await self.make()
                gateway.in_fmt=('pcm',16000)
                if prior is not None: gateway._user(prior)
                clock=10_000_000_000
                with patch.object(realtime,'VAD_KIND','energy'), \
                        patch.object(realtime.time,'monotonic_ns',side_effect=lambda:clock):
                    await self.append_pcm(gateway,np.zeros(320*12,np.int16))
                    before=len(wire.frames)
                    source=np.full(320*110,426,np.int16)
                    with self.assertLogs(realtime.log,level='INFO') as captured:
                        await self.append_pcm(gateway,source)
                        self.assertEqual(gateway._direct_evicted_samples,3200)
                        self.assertEqual(gateway._direct_candidate_samples,32000)
                        np.testing.assert_array_equal(np.concatenate(gateway._direct_candidate),
                            source[-32000:].astype(np.float32)/32768)
                        clock+=5_000_000_000
                        await self.append_pcm(gateway,np.full(320,426,np.int16))
                    rows=[json.loads(r.getMessage()) for r in captured.records]
                    rows=[r for r in rows if r.get('schema')=='sophon.realtime.preroll_eviction.v1']
                    self.assertEqual(len(rows),2)  # not one diagnostic per dropped frame
                    self.assertEqual([r['evicted_samples'] for r in rows],[320,3200])
                    self.assertEqual([r['evicted_samples_total'] for r in rows],[320,3520])
                    self.assertEqual([r['eviction_events_total'] for r in rows],[1,11])
                    for row in rows:
                        self.assertEqual(row['buffered_samples'],32000)
                        self.assertEqual(row['capacity_samples'],32000)
                        self.assertEqual(row['sample_rate_hz'],16000)
                        self.assertEqual(row['sample_domain'],'gateway_input_source')
                        self.assertAlmostEqual(row['evicted_rms_min'],426/32768,places=6)
                        self.assertAlmostEqual(row['evicted_rms_max'],426/32768,places=6)
                        self.assertGreater(row['gateway_energy_threshold_rms'],row['evicted_rms_max'])
                        self.assertEqual(row['signal_interpretation'],'rms_not_speech_classification')
                        self.assertEqual(row['clock_domain'],'backend_monotonic')
                        self.assertTrue(row['clock_origin'].startswith('process-'))
                        self.assertEqual(row['mono_ms'],round(row['mono_ms'],3))
                        self.assertTrue(row['ts_utc'].endswith('+00:00'))
                        self.assertEqual(row['gateway_session'],gateway.id)
                        self.assertEqual(row['session_id'],'unbound')
                        for key in ('turn_id','generation_id','delivery_id','input_item_id'):
                            self.assertEqual(row[key],'unbound')
                        self.assertFalse(row['trace_complete'])
                        self.assertNotIn('metadata_omitted',row)
                        for key in ('audio','pcm','transcript','history','credentials'):
                            self.assertNotIn(key,row)
                        self.assertLess(len(json.dumps(row).encode('utf-8')),4000)
                self.assertEqual(len(wire.frames),before)
                self.assertEqual(gateway.user_item,prior)
                self.assertFalse(gateway._direct_audio_failed)
                self.assertFalse(gateway.closed)
                self.assertFalse(gateway.ws.closed)

    async def test_late_onset_after_eviction_waits_for_ack_and_flushes_newest_exact_window(self):
        for detector,prior,n,soft_frames,onset_frames in (
                ('energy',None,320,110,15),('energy','input_A',320,110,15),
                ('silero','input_A',512,70,8)):
            with self.subTest(detector=detector,prior_owner=prior):
                gateway,engine,wire,ctl,buf,route,_ = await self.make()
                gateway.in_fmt=('pcm',16000)
                if prior is not None: gateway._user(prior)
                engine._input_ack_timeout_s=2
                class SyntheticSilero:
                    def run(self, _, feed):
                        probability=.9 if np.max(np.abs(feed['input'][0,64:]))>.05 else .01
                        return np.array([[probability]],np.float32),feed['state']
                with patch.object(realtime,'VAD_KIND',detector), \
                        patch.object(realtime,'_silero',return_value=SyntheticSilero()):
                    await self.append_pcm(gateway,np.zeros(n*12,np.int16))
                    before=len(wire.frames)
                    soft=(400+np.arange(n*soft_frames)%35).astype(np.int16)
                    voice=np.full(n*onset_frames,5000,np.int16)
                    source=np.concatenate([soft,voice,np.full(123,5000,np.int16)])
                    ack_ready=asyncio.Event(); receipts=[]
                    original_emit=ctl._out.emit
                    def delayed_receipt(event):
                        if event['type']=='session.updated':
                            receipts.append(event); ack_ready.set()
                        else: original_emit(event)
                    ctl._out.emit=delayed_receipt
                    async def feed_source():
                        for offset in range(0,len(source),197):
                            await self.append_pcm(gateway,source[offset:offset+197])
                    task=asyncio.create_task(feed_source())
                    self.addAsyncCleanup(self.cancel_task,task)
                    await asyncio.wait_for(ack_ready.wait(),2)
                    self.assertEqual(len(wire.frames),before)  # actual native latch, NO PCM before receipt
                    self.assertFalse(task.done())
                    self.assertIsNotNone(gateway.user_item)
                    self.assertNotEqual(gateway.user_item,prior)
                    self.assertEqual(buf.input_item_id,gateway.user_item)
                    self.assertEqual(receipts[0]['event_id'],engine._input_ack['event_id'])
                    self.assertEqual(receipts[0]['session']['metadata']['input_item_id'],gateway.user_item)
                    wire.q.put_nowait(json.dumps(receipts[0]))
                    await asyncio.wait_for(task,2)
                forwarded=wire.frames[before:]
                self.assertTrue(forwarded)
                self.assertTrue(all(owner==gateway.user_item for owner,_ in forwarded))
                expected=source[:-123][-32000:].astype(np.float32)/32768
                np.testing.assert_array_equal(np.concatenate([pcm for _,pcm in forwarded]),expected)
                np.testing.assert_array_equal(gateway._direct_audio_rem,
                    source[-123:].astype(np.float32)/32768)
                self.assertEqual(gateway._direct_candidate_samples,0)
                self.assertFalse(gateway.closed)

    async def cancel_task(self, task):
        if not task.done(): task.cancel()
        await asyncio.gather(task,return_exceptions=True)

    async def test_late_onset_failed_ack_never_leaks_candidate_pcm(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        gateway.in_fmt=('pcm',16000); gateway._user('input_A')
        with patch.object(realtime,'VAD_KIND','energy'):
            await self.append_pcm(gateway,np.zeros(320*12,np.int16))
            before=len(wire.frames)
            await self.append_pcm(gateway,np.full(320*110,426,np.int16))
            async def rejected_tail(): return False
            ctl._wait_for_append_tail=rejected_tail
            await self.append_pcm(gateway,np.full(320*15,5000,np.int16))
        self.assertEqual(len(wire.frames),before)
        self.assertEqual(buf.input_item_id,'input_A')
        self.assertTrue(gateway.closed)
        self.assertTrue(gateway.ws.closed)
        self.assertTrue(gateway._direct_audio_failed)
        self.assertEqual(gateway._direct_candidate,[])
        self.assertEqual(gateway._direct_audio_rem.size,0)
        errors=[e for e in gateway.ws.events if e['type']=='error']
        self.assertEqual(len(errors),1)
        self.assertEqual(errors[0]['error']['code'],'server_error')

    async def fatal_trace(self,gateway,engine):
        order=[]
        original_send=gateway.ws.send; original_close=gateway.ws.close; engine_close=engine.close
        async def send(raw):
            event=json.loads(raw)
            if event['type']=='error': order.append('error')
            await original_send(raw)
        async def close(): order.append('transport_close'); await original_close()
        async def close_engine(): order.append('engine_close'); await engine_close()
        gateway.ws.send=send; gateway.ws.close=close; engine.close=close_engine
        return order

    async def test_fatal_processing_error_is_safe_once_and_precedes_transport_close(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        order=await self.fatal_trace(gateway,engine)
        secret='PRIVATE_AUDIO_HISTORY_CREDENTIAL_SENTINEL'
        with patch.object(gateway,'resample',side_effect=RuntimeError(secret)), \
                self.assertLogs(realtime.log,level='INFO') as logs:
            await self.append_pcm(gateway,np.ones(320,np.int16))
        await self.append_pcm(gateway,np.ones(320,np.int16))
        await gateway.close()
        self.assertEqual(order,['error','engine_close','transport_close'])
        errors=[e for e in gateway.ws.events if e['type']=='error']
        self.assertEqual(len(errors),1)
        self.assertEqual(errors[0]['error']['code'],'server_error')
        self.assertEqual(errors[0]['error']['message'],'Realtime session processing failed.')
        self.assertNotIn(secret,json.dumps(gateway.ws.events)+str(logs.output))
        self.assertTrue(gateway.closed)
        self.assertTrue(gateway.ws.closed)

    async def test_owned_background_fatal_error_uses_same_error_before_close_path(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        order=await self.fatal_trace(gateway,engine)
        async def start(**kwargs): pass
        gateway.args.engine='ws://native.invalid/v1/realtime'; gateway.args.bridge='http://bridge.invalid'
        gateway.engine=None
        with patch.object(realtime,'VllmOmniAdapter',return_value=engine), patch.object(engine,'start',start):
            await gateway.on_event({'type':'session.update','session':{}})
        # Fail the real session-owned engine pump, not a manually scheduled wrapper.
        engine.q.put_nowait({'t':'text','rid':'fatal_fixture','delta':{'PRIVATE_BACKGROUND_SENTINEL':True}})
        await asyncio.wait_for(asyncio.gather(*gateway.tasks,return_exceptions=True),2)
        self.assertTrue(all(task.done() for task in gateway.tasks))
        self.assertEqual(order,['error','engine_close','transport_close'])
        self.assertNotIn('PRIVATE_BACKGROUND_SENTINEL',json.dumps(gateway.ws.events))
        self.assertTrue(gateway.closed)

    async def test_processing_cancellation_propagates_without_fatal_error(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        with patch.object(gateway,'resample',side_effect=asyncio.CancelledError):
            with self.assertRaises(asyncio.CancelledError):
                await self.append_pcm(gateway,np.ones(320,np.int16))
        self.assertFalse(gateway.closed)
        self.assertFalse(any(e['type']=='error' for e in gateway.ws.events))

    async def test_rejected_soft_candidate_does_not_invent_or_replace_owner(self):
        gateway,engine,wire,ctl,buf,route,_ = await self.make()
        gateway.in_fmt=('pcm',16000);gateway._user('input_A')
        with patch.object(realtime,'VAD_KIND','energy'):
            await gateway._ingest_audio(np.zeros(320*12,np.float32))
            before=len(wire.frames); updates=len(wire.updates)
            await gateway._ingest_audio(np.full(320*2,.013,np.float32))
            self.assertEqual(len(wire.frames),before)
            await gateway._ingest_audio(np.zeros(320*3,np.float32))
        self.assertEqual(len(wire.updates),updates)
        self.assertEqual(gateway.user_item,'input_A')
        self.assertTrue(all(owner=='input_A' for owner,_ in wire.frames[before:]))
        np.testing.assert_array_equal(np.concatenate([pcm for _,pcm in wire.frames[before:]]),
            np.zeros(320*3,np.float32))  # rejected soft samples are discarded, NOT sent under A
        self.assertEqual(gateway._direct_candidate,[])
