"""Actual owned methods, inert transports and stdlib numeric fixtures; no model imports."""
import ast
import asyncio
import base64
from collections import OrderedDict, deque
import contextlib
import copy
from dataclasses import dataclass, field
import io
import itertools
import json
import logging
import math
import os
from pathlib import Path
import struct
import sys
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
import uuid
from unittest.mock import patch

from test_logging_contract import ROOT, load_helper

LU = load_helper(ROOT / 'live/sophon_live/logging_utils.py')
UI = load_helper(ROOT / 'live/sophon_live/ui_mode.py')
POLICY = load_helper(ROOT / 'live/sophon_live/s1_policy.py')
SECRET = 'PRIVATE_SENTINEL\nhttps://private.invalid/?query=hidden'


class Samples(list):
    """Small numeric dependency fake; VAD/ownership methods themselves are original."""
    @property
    def size(self): return len(self)
    def __getitem__(self, key):
        value = super().__getitem__(key)
        return Samples(value) if isinstance(key, slice) else value
    def __pow__(self, power): return Samples(x ** power for x in self)
    def __mul__(self, other):
        return Samples(a * b for a, b in zip(self, other)) if isinstance(other, list) else Samples(x * other for x in self)
    def mean(self): return sum(self) / len(self)
    def copy(self): return Samples(self)
    def reshape(self, *_): return self
    def tobytes(self): return struct.pack('<' + 'f' * len(self), *self)


def percentile(values, p):
    def one(q):
        data = sorted(values); at = (len(data) - 1) * q / 100
        lo = int(at); hi = min(lo + 1, len(data) - 1)
        return data[lo] + (data[hi] - data[lo]) * (at - lo)
    return [one(q) for q in p] if isinstance(p, list) else one(p)


NP = SimpleNamespace(zeros=lambda n, *_: Samples([0.] * n), zeros_like=lambda a: Samples([0.] * len(a)),
                     concatenate=lambda arrays: Samples(x for a in arrays for x in a),
                     frombuffer=lambda raw, **_: Samples(struct.unpack('<' + 'f' * (len(raw) // 4), raw)),
                     asarray=lambda a, *_, **_kwargs: Samples(a), sqrt=math.sqrt, mean=lambda a: sum(a) / len(a),
                     percentile=percentile, float32=float, int16=int, ndarray=Samples)


class Disconnected(Exception): pass


class Wire:
    def __init__(self, fail=False): self.events, self.fail = [], fail
    async def send(self, data):
        if self.fail: raise Disconnected(SECRET)
        self.events.append(json.loads(data))
    async def close(self): pass


class Engine:
    def __init__(self):
        self.events = []
        self.cfg = {'extra_body': {'tools': []}}
        self.receipt = {'status': 'unsupported'}
        self.accept = True
    async def send_audio(self, a): self.events.append(('audio', list(a)))
    async def say(self, text): self.events.append(('say', text)); return self.accept
    async def tool_result(self, cid, out, speak=True):
        self.events.append(('result', cid, out, speak)); return self.accept
    async def speech_control(self, op, owner, **values):
        self.events.append(('control', op, owner, values)); return self.receipt
    async def close(self): self.events.append(('close',))


def original_classes(path, names, namespace):
    """Compile whole original class/function ASTs, not replicas of their algorithms."""
    source = (ROOT / path).read_text(encoding='utf-8')
    nodes = [n for n in ast.parse(source).body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert {n.name for n in nodes} == set(names)
    module = ModuleType('sophon_boundary_' + uuid.uuid4().hex)
    module.__dict__.update(namespace)
    if path == 'tag/plugin/sophon_realtime/duplex.py':
        # Whole original AST methods now call the opt-in diagnostic helper.
        module.__dict__['_tool_diagnostics'] = load_helper(ROOT / 'tag/plugin/sophon_realtime/tool_diagnostics.py')
    sys.modules[module.__name__] = module
    tree = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)] + nodes, type_ignores=[])
    exec(compile(ast.fix_missing_locations(tree), str(ROOT / path), 'exec'), module.__dict__)
    return module.__dict__


class BoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stream = io.StringIO(); self.console = io.StringIO()
        self.log = logging.getLogger('sophon_logging_boundaries')
        self.log.handlers = [logging.StreamHandler(self.stream)]; self.log.propagate = False
        self.log.setLevel(logging.DEBUG)
        self.ns = dict(asyncio=asyncio, base64=base64, copy=copy, json=json, os=os, time=time,
                       uuid=uuid, np=NP, log=self.log, logger=self.log, Context=LU.Context, Output=LU.Output,
                       validate_mode=UI.validate_mode, select_mode=UI.select_mode, presentation=UI.presentation,
                       DIRECT_POLICY=POLICY.DIRECT_POLICY, is_direct_contract=POLICY.is_direct_contract,
                       is_direct_action=POLICY.is_direct_action, VAD_E_STOP_MS=500,
                       emit=LU.emit, deque=deque, OrderedDict=OrderedDict,
                       websockets=SimpleNamespace(ConnectionClosed=Disconnected),
                       backend=SimpleNamespace(MODEL=''), grounding=SimpleNamespace(check=lambda *_: [], failure_hint=lambda *_: ''),
                       GROUND=False, VAD_KIND='energy', VAD_RMS=.015, VAD_K=3., VAD_E_START_MS=300,
                       VAD_ON_P=.6, VAD_OFF_P=.35, VAD_START_MS=250, VAD_STOP_MS=500,
                       decode_audio=lambda *_: (Samples([.1] * 320), 16000), encode_audio=lambda *_: SECRET,
                       BARGE_MS=200, BARGE_MIN_RMS=.015, DEFAULT_VOICE='chelsie', FRAME_MS=100)
        self.rns = original_classes('live/sophon_live/realtime.py', ['RealtimeSession'], dict(self.ns, _id=self.ids()))
        self.R = self.rns['RealtimeSession']
        self.G = original_classes('live/sophon_live/gateway.py', ['LiveSession'], self.ns)['LiveSession']
        self.A = original_classes('live/sophon_live/adapters.py', ['VllmOmniAdapter'], self.ns)['VllmOmniAdapter']

    def ids(self):
        counter = itertools.count()
        return lambda prefix: prefix + '_' + str(next(counter))

    def session(self):
        self.rns['_id'] = self.ids()
        s = self.R(Wire(), SimpleNamespace(), None, asyncio.Lock(), lambda a, *_: a, 'model')
        s.engine = Engine()
        return s

    def records(self): return [json.loads(line) for line in self.stream.getvalue().splitlines()]
    def reset(self, level):
        self.stream.seek(0); self.stream.truncate(); self.log.setLevel(level)

    def assert_private(self):
        for raw in (self.stream.getvalue(), self.console.getvalue()):
            self.assertNotIn('PRIVATE_SENTINEL', raw)
            self.assertNotIn('private.invalid', raw)
        self.assertTrue(all(len(line.encode('utf-8')) <= 4096 for line in self.stream.getvalue().splitlines()))

    async def test_default_barge_hold_cancel_truncate_wire_parity(self):
        traces = []
        for level in (logging.INFO, logging.DEBUG):
            self.reset(level); s = self.session()
            with contextlib.redirect_stdout(self.console), contextlib.redirect_stderr(self.console):
                s.hold = {'id': 'held', 'done': False}
                for _ in range(50): await s.on_event({'type': 'input_audio_buffer.append', 'audio': SECRET})
                await s.on_event({'type': 'response.cancel'})
                await s.on_event({'type': 'conversation.item.truncate', 'item_id': 'held', 'audio_end_ms': 55})
            self.assertEqual(s._generation, 1)
            self.assertEqual(len(s.held), 50)
            self.assertTrue(all(not any(a) for _, a in s.engine.events))
            self.assertEqual(s.ws.events[-1]['audio_end_ms'], 55)
            records = self.records()
            self.assertEqual(sum(r['event'] == 'input_hold' for r in records), 1)
            control = [r for r in records if r['event'] == 'speech_control']
            self.assertEqual([r['outcome'] for r in control], ['local_only', 'local_only'])
            self.assertEqual(control[-1]['position_source'], 'client_claimed')
            self.assertEqual(control[-1]['history'], 'unsupported')
            self.assert_private(); traces.append((s.ws.events, s.engine.events))
        self.assertEqual(*traces)

    async def test_control_receipt_accepted_unsupported_and_terminal_once(self):
        for status in ('fenced', 'unsupported'):
            s = self.session(); s._speech_enabled = True; s._speech_lock = asyncio.Lock()
            s.engine.receipt = {'status': status}
            r = await s._begin(); r['erid'] = 'native_one'
            await s.on_event({'type': 'response.cancel', 'response_id': r['id']})
            await s._finish(r, 'cancelled')
            self.assertTrue(r['done']); self.assertTrue(r['speech_fenced'])
            self.assertEqual(s.ws.events[-2]['type'], 'sophon.speech_control')
            receipt = [e for e in self.records() if e['event'] == 'speech_control'][-1]
            self.assertEqual(receipt['outcome'], status)
            self.assertEqual(receipt['native_stop'], 'unsupported')
            self.assertEqual(receipt['playback'], 'unknown')
        self.assertEqual(sum(r['event'] == 'output_terminal' for r in self.records()), 2)
        self.assert_private()

    async def test_energy_silero_and_gateway_vad_actual_transitions(self):
        for detector in ('energy', 'silero'):
            s = self.session()
            if detector == 'energy':
                await s._vad_energy(Samples([0.] * 8000))
                await s._vad_energy(Samples([.1] * 5120))
                await s._vad_energy(Samples([0.] * 8320))
            else:
                s.svad = SimpleNamespace(feed=lambda a: [.9] * 10 if a[0] else [0.] * 20)
                s.sv_buf = []
                await s._vad_silero(Samples([.1] * 5120), None)
                await s._vad_silero(Samples([0.] * 10240), None)
            records = [r for r in self.records() if r['event'] in ('vad_start', 'vad_stop') and r.get('detector') == detector]
            self.assertEqual([r['event'] for r in records], ['vad_start', 'vad_stop'])
            self.assertEqual(records[0]['input_item'], records[1]['input_item'])
            self.assertFalse(s.vad_on)
        g = self.G(Wire(), SimpleNamespace(), None, asyncio.Lock())
        g.cur_rid = 'native_active'; g.play.append((Samples([.1]), 'native_active'))
        g._barge_check(Samples([.1] * 3200))
        self.assertFalse(g.play)
        drop = [r for r in self.records() if r['event'] == 'playback_discard'][-1]
        self.assertEqual(drop['native_stop'], 'unverified')
        self.assertEqual(drop['owner_id'], 'native_active')
        self.assert_private()

    async def test_guard_result_dedup_conflict_acceptance_and_replay_wire_parity(self):
        traces = []
        for level in (logging.INFO, logging.DEBUG):
            self.reset(level); s = self.session()
            s.engine.cfg['extra_body']['tools'] = [{'type': 'function', 'name': 'lookup', 'parameters': {'type': 'object'}}]
            bad = {'call_id': 'bad', 'name': 'missing', 'arguments': {'instructions': SECRET}}
            self.assertTrue(await s._guard(bad))
            good = {'call_id': 'call_one', 'name': 'lookup', 'arguments': {}}
            self.assertFalse(await s._guard(good))
            await s._call(good)
            await s._finish(s.resp)  # Receipt after the origin response ended is not permission to re-execute.
            for output in (SECRET, SECRET, 'conflicting ' + SECRET):
                await s._receive_output({'call_id': 'call_one', 'output': output}, None, None)
            self.assertEqual(len(s.pending_outputs), 1)
            s.engine.accept = False
            await s._flush_outputs(None, None)
            self.assertFalse(s.calls['call_one']['accepted'])
            s.engine.accept = True
            await s._flush_outputs(None, None)
            self.assertTrue(s.calls['call_one']['accepted'])
            self.assertFalse(s.pending_outputs)
            reasons = {r.get('reason') for r in self.records()}
            self.assertTrue({'duplicate', 'conflict', 'response_finished'} <= reasons)
            delivery = [r['outcome'] for r in self.records() if r['event'] == 'tool_result_delivery']
            self.assertEqual(delivery, ['not_accepted', 'accepted'])
            self.assertEqual(len([e for e in s.engine.events if e[0] == 'result']), 3)
            self.assert_private(); traces.append((copy.deepcopy(s.ws.events), copy.deepcopy(s.engine.events)))
            await s.close()
        self.assertEqual(*traces)

    async def test_native_generation_many_chunks_reused_and_unbound_ids(self):
        adapter = self.A('unused', 'unused')
        adapter._diag.bind(native_session='native_one')
        for _ in range(1000):
            adapter._observe('rid_one', 'audio', samples=2400, rate=24000, byte_count=4800)
            adapter._observe('rid_one', 'text', count=len(SECRET))
        adapter._observe('rid_one', 'done', outcome='completed')
        adapter._observe('rid_one', 'done', outcome='failed')
        for _ in range(100): adapter._observe('rid_one', 'text', count=2)
        adapter._observe(None, 'text', count=4)
        records = self.records()
        terminal = [r for r in records if r['event'] == 'output_terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['audio_samples'], 2400000)
        self.assertEqual(terminal[0]['audio_bytes'], 4800000)
        self.assertEqual(terminal[0]['operation'], 'generation')
        self.assertLess(len(records), 8)
        await adapter.close(); await adapter.close()
        self.assertFalse(adapter._outputs); self.assertFalse(adapter._diag._seen)
        self.assert_private()

    def tag(self):
        ns = dict(self.ns, dataclass=dataclass, field=field, PcmAppendBuffer=object, PcmAppendReservation=object,
                  DuplexModelPlugin=object, SR=16000, VAD_MINSTAT=False, MERGE_WINDOW=2., RES_TIMEOUT=15.,
                  PERIODIC_S=0, CHECKS=[.2], THRS=[.9], IGNORE_SHORT=False, FALLBACK_S=2., BC_RESUME=False,
                  MIN_RELEASE=0, MIN_RELEASE_AFTER=0, SPEC_AT=0, SPEC_MIN_SPEECH=.3, RETRY_MAX=3,
                  _diag=LU.Context(self.log, 'tag'), threading=SimpleNamespace(Lock=threading.Lock,
                  Thread=lambda target, **_: SimpleNamespace(start=target)))
        ns = original_classes('tag/plugin/sophon_realtime/duplex.py',
                              ['_Res', 'SophonBuffer', 'SophonRealtimeDuplexPlugin', '_trim_said', '_request_diag'], ns)
        plugin = object.__new__(ns['SophonRealtimeDuplexPlugin'])
        plugin._reqs, plugin._bufs, plugin._keys = {}, {}, {}
        plugin._spec_rid, plugin._spec_pending, plugin._orphan_say = {}, {}, {}
        plugin._spec_lock = threading.Lock()
        return ns, plugin, ns['SophonBuffer']()

    async def test_tag_history_estimated_merge_retry_and_turn_wait_release(self):
        ns, plugin, buf = self.tag()
        buf._diag.bind(native_session='native_tag', epoch=3, turn=4, mapping='exact')
        entry = {'a_text': SECRET * 10, 'a_audio': Samples([0.] * 16000)}
        buf.last_play = {'t0': time.monotonic() - .7, 'dur': 2., 'entry': entry, 'text': SECRET * 10}
        buf.latch_input_item_id('input_same'); buf.prev_user_input_item_id = 'input_same'
        buf.prev_user = Samples([0.] * 1600); buf.prev_rid = 'previous'; buf.t_reply = time.monotonic()
        payload = {'format': 'pcm_f32le', 'sample_rate_hz': 16000,
                   'audio': base64.b64encode(Samples([.1] * 1920).tobytes()).decode()}
        self.assertIsNone(buf.prepare_append(payload, operation_id='operation_one', chunk_period_ms=100, allow_emit=False))
        self.assertTrue(buf.merge_pending)
        self.assertIn('被用户打断', entry['a_text'])
        history = [r for r in self.records() if r['event'] == 'history_cut']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['position_source'], 'estimated')
        self.assertEqual(history[0]['playback'], 'unknown')
        ns['turn_prob_http'] = lambda *_: (.2, .1)
        buf._start_check(.8, 1)
        self.assertFalse(buf.pending_reply)
        self.assertEqual(self.records()[-1]['outcome'], 'wait')
        ns['turn_prob_http'] = lambda *_: (.95, .01)
        buf._start_check(.8, 2)
        self.assertTrue(buf.pending_reply)
        self.assertEqual(self.records()[-1]['outcome'], 'reply')
        buf._not_sent({'sophon_kind': 'reply', 'instructions': SECRET})
        self.assertEqual(buf.retry['sophon_retry'], 1)
        buf._not_sent({'sophon_kind': 'reply', 'sophon_retry': 3})
        self.assertEqual(self.records()[-1]['outcome'], 'exhausted')
        self.assert_private()

    async def test_tag_prefix_mapping_result_receipt_conflict_and_stale(self):
        for level in (logging.INFO, logging.DEBUG):
            self.reset(level); ns, plugin, buf = self.tag()
            info = {'kind': 'reply', 'buf': buf, '_diag': LU.Context(self.log, 'tag_request', native_session='native_one')}
            plugin._reqs['req_1'] = info
            for _ in range(1000): self.assertIs(plugin._match('req_1_stage_2'), info)
            self.assertIsNone(plugin._match('req_10'))
            mapping = [r for r in self.records() if r['event'] == 'output_mapping']
            self.assertEqual(len(mapping), 1)
            self.assertEqual(mapping[0]['mapping'], 'prefix_compat')
            call = {'id': 'call_one'}; entry = {'tool_calls': [call]}
            buf.history = [entry]; buf.tool_mode = 'client'; buf.bridge_key = SECRET
            buf.call_entry['call_one'] = entry
            buf.call_state['call_one'] = {'call': call, 'gen': buf.gen, 'key': SECRET}
            plugin._keys[SECRET] = buf; plugin._bufs[1] = buf
            self.assertTrue(plugin._bridge_result(SECRET, 'call_one', SECRET, True))
            self.assertTrue(plugin._bridge_result(SECRET, 'call_one', SECRET, True))
            self.assertFalse(plugin._bridge_result(SECRET, 'call_one', 'different ' + SECRET, True))
            self.assertEqual(len(entry['chain']), 1)
            self.assertTrue(buf.tool_followup)
            call2 = {'id': 'call_stale'}; entry['tool_calls'].append(call2)
            buf.call_entry['call_stale'] = entry
            buf.call_state['call_stale'] = {'call': call2, 'gen': -1, 'key': SECRET}
            self.assertFalse(plugin._bridge_result(SECRET, 'call_stale', SECRET, True))
            self.assertTrue(plugin._bridge_say(SECRET, SECRET))
            self.assert_private()
            reasons = {r.get('reason') for r in self.records()}
            self.assertTrue({'duplicate', 'conflict', 'stale'} <= reasons)

    async def test_adapter_control_validation_timeout_update_ack_and_failure_privacy(self):
        ns = self.A._speech_http.__globals__
        ns['aiohttp'] = SimpleNamespace(ClientTimeout=lambda **_: None, ClientError=OSError)
        with patch.dict(os.environ, {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': '1'}):
            a = self.A(SECRET, SECRET)
        a._native_session_id, a._control_session = 'native_a', 'control_session'
        commands = []
        class Response:
            status = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *_): pass
            async def readexactly(self, _):
                raise asyncio.IncompleteReadError(json.dumps(self.body).encode(), 4097)
            @property
            def content(self): return self
        def request(method, url, json, timeout):
            commands.append((method, url, copy.deepcopy(json)))
            response = Response()
            response.body = dict(version=1, session_id='control_session', native_session_id='native_a',
                control_id=json['control_id'], generation=1, current_owner='owner_one', status='accepted',
                replayed=False, native_stop='unsupported', native_drain='unsupported', device_playback='unknown',
                history='unsupported', position_source='unknown')
            return response
        a._http = SimpleNamespace(request=request)
        cap = {'generation': 0, 'current_owner': None, 'request_id': None}
        receipt = await a._speech_command('claim', cap, owner='owner_one', lease_ms=30000)
        self.assertEqual(receipt['status'], 'accepted')
        receipt = await a._speech_command('cancel', cap, target_rid=None)
        self.assertEqual(receipt['status'], 'unsupported')
        class TimedOut(Response):
            async def __aenter__(self): raise TimeoutError(SECRET)
        a._http.request = lambda *_args, **_kwargs: TimedOut()
        self.assertIsNone(await a._speech_http('GET'))
        self.assertIn('timeout', {r.get('reason') for r in self.records()})
        a.ws = Wire(); a.cfg = {'extra_body': {}}
        with patch.object(asyncio, 'wait_for', side_effect=TimeoutError(SECRET)):
            ok, error = await a.set_instructions(SECRET)
        self.assertFalse(ok); self.assertEqual(error['code'], 'engine_timeout'); self.assertFalse(a._acks)
        self.assertTrue(commands)
        self.assert_private()

    async def test_gateway_realtime_send_failure_stale_routing_and_cleanup(self):
        for session in (self.session(), self.G(Wire(True), SimpleNamespace(), None, asyncio.Lock())):
            session.ws.fail = True
            await session.send({'type': 'error', 'transcript': SECRET, 'audio': SECRET})
            self.assertTrue(session.closed)
        s = self.session()
        r = await s._begin(erid='native_reused')
        self.assertIs(s._route('native_reused'), r)
        await s._finish(r)
        r2 = await s._begin()
        self.assertFalse(s._bind_native(r2, 'native_reused'))
        self.assertIsNone(s._route('native_reused'))
        await s.close(); await s.close()
        self.assertFalse(s._native_responses); self.assertFalse(s._diag._seen)
        self.assert_private()

    async def test_backoffice_attempt_retry_model_labels_wire_and_business_counts(self):
        traces = []
        for level in (logging.INFO, logging.DEBUG):
            self.reset(level); wire, tools = [], []
            outcomes = [TimeoutError(SECRET), {'choices': [{'message': {'tool_calls': [
                {'id': 'backend_call', 'function': {'name': 'lookup', 'arguments': json.dumps({'query': SECRET})}}]}}]},
                {'model': 'fixture-model', 'choices': [{'message': {'content': SECRET}}]}]
            class Response:
                status = 200
                async def __aenter__(self):
                    value = outcomes.pop(0)
                    if isinstance(value, Exception): raise value
                    self.value = value; return self
                async def __aexit__(self, *_): pass
                async def json(self, **_): return self.value
            class HTTP:
                def __init__(self, **_): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *_): pass
                def post(self, url, **kwargs):
                    wire.append((url, copy.deepcopy(kwargs))); return Response()
            ns = dict(self.ns, aiohttp=SimpleNamespace(ClientSession=HTTP, ClientTimeout=lambda **_: None),
                      MODEL=SECRET, URL=SECRET, _key=lambda: SECRET, MAX_STEPS=2, THINK=False,
                      THINK_BUDGET=0, RELAY=True, BACK_SYS=SECRET, ANSWER_SYS=SECRET, MAX_FAILS=2)
            ns = original_classes('live/sophon_live/backend.py', ['BackOffice', '_say'], ns)
            async def call_tool(name, args): tools.append((name, args)); return SECRET
            result = await ns['BackOffice']('sess_backend').run(SECRET, [{'name': 'lookup'}], SECRET, call_tool)
            self.assertEqual(result, SECRET.strip())
            self.assertEqual(len(wire), 3); self.assertEqual(len(tools), 1)
            outcomes_logged = [r['outcome'] for r in self.records() if r['event'] == 'model_request' and r['phase'] == 'terminal']
            self.assertEqual(outcomes_logged, ['failed', 'completed', 'completed'])
            self.assert_private(); traces.append((wire, tools))
        self.assertEqual(*traces)

    async def test_business_run_external_unobserved_stale_and_commentary_ack(self):
        from live.sophon_live.mario_runtime import MarioRuntime
        from live.sophon_live.mario_live_client import MarioLiveClient
        calls, publications = [], []
        state = SimpleNamespace(revision=1)
        async def run(uid, text, **kwargs):
            calls.append((uid, text)); return SimpleNamespace(revision=1, text=SECRET)
        library = SimpleNamespace(run=run, manager=SimpleNamespace(get_session=lambda _: state), last_outcomes={})
        factory = SimpleNamespace(library=library)
        async def emit(event, *identity): publications.append((event, identity))
        ns = original_classes('live/sophon_live/mario_bridge.py', ['SessionBridge'], dict(self.ns, MarioRuntime=MarioRuntime))
        bridge = ns['SessionBridge'](factory, SECRET, 'sess_business', emit)
        request = SimpleNamespace(task=SECRET, delegation_id='delegation_one')
        self.assertEqual(await bridge._business(request), SECRET)
        await bridge._emit({'type': 'session.commentary.append', 'content': SECRET})
        self.assertEqual(len(publications), 1)
        bridge.invalidate()
        await bridge._emit({'type': 'session.commentary.append', 'content': SECRET})
        self.assertEqual(len(publications), 1)
        self.assertEqual(len(calls), 1)
        business = [r for r in self.records() if r['event'] == 'business_run']
        self.assertTrue(all(r['model_role'] == 'external_unobserved' for r in business))
        self.assertNotIn('model_request', {r['event'] for r in self.records()})
        outgoing = []
        async def send(event, *, active): outgoing.append(event); return active()
        client = MarioLiveClient()
        client._diag = LU.Context(self.log, 'mario_client', gateway_session='sess_business')
        client.closed = False; client.status = 'business-running'; client.accepted = False
        client.bridge = SimpleNamespace(valid=lambda *_: True)
        client.records = [{'delegation_id': 'delegation_one', 'commentary_event_id': None}]
        client.send, client.clock = send, time.monotonic
        client.invalidated = False
        await client._emit({'type': 'session.commentary.append', 'content': SECRET}, 1, 1, 'delegation_one')
        self.assertFalse(client.accepted)
        self.assertEqual(client.status, 'awaiting-commentary-ack')
        await client.on_event({'type': 'session.commentary.appended', 'client_event_id': outgoing[0]['event_id']})
        self.assertTrue(client.accepted)
        await client._emit({'type': 'session.commentary.append', 'content': SECRET}, 1, 1, 'delegation_one')
        self.assertEqual(len(outgoing), 1)
        records = [r for r in self.records() if r['event'] == 'commentary']
        self.assertEqual([r['outcome'] for r in records], ['sent', 'acknowledged', 'observed'])
        self.assert_private()

    async def test_fixture_clarification_duplicate_inflight_and_stale_eligibility(self):
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def execute(*args): calls.append(args); entered.set(); await release.wait(); return {'private': SECRET}
        canonical = SimpleNamespace(status='EVIDENCE', equipment_status='STANDARD')
        ns = dict(self.ns, dataclass=dataclass, replace=__import__('dataclasses').replace,
                  RequestContext=SimpleNamespace, query_payload=lambda *_: None, FIXTURE_CLARIFICATION='clarify',
                  retrieve=lambda *_args, **_kwargs: canonical, validate_result=lambda *_args, **_kwargs: canonical,
                  MAX_RESULT_BYTES=65536)
        ns = original_classes('live/sophon_live/mario_vehicle_workflow.py',
            ['FixtureRun', 'FixtureSelection', 'FixtureReadReceipt', 'FixtureReadOutcome', 'FixtureVehicleWorkflow'], ns)
        workflow = ns['FixtureVehicleWorkflow']()
        workflow._diag = LU.Context(self.log, 'mario_workflow')
        workflow._current, workflow._outcomes, workflow._pending, workflow.receipts = {}, {}, set(), {}
        workflow.executor, workflow.snapshot = execute, object()
        selection = ns['FixtureSelection'](SimpleNamespace(), 'K1', 'case_one', SECRET)
        run = ns['FixtureRun'](SECRET, 1, 'run_one', selection, SECRET, SECRET)
        workflow._current[run.uid] = run
        active = lambda: True
        task = asyncio.create_task(workflow.read(run, 'Script_6', SECRET, active=active))
        await asyncio.wait_for(entered.wait(), 1)
        with self.assertRaisesRegex(ValueError, 'Duplicate in-flight'):
            await workflow.read(run, 'Script_6', SECRET, active=active)
        workflow.update(run, selection)
        release.set(); result = await asyncio.wait_for(task, 1)
        self.assertFalse(result.receipt.eligible)
        self.assertEqual(len(calls), 1)
        workflow._current[run.uid] = run
        self.assertIs(await workflow.read(run, 'Script_6', SECRET, active=active), result)
        canonical.status = 'CLARIFICATION'; workflow._outcomes.clear()
        result = await workflow.read(run, 'Script_6', SECRET, active=active)
        self.assertEqual(result.text, 'clarify'); self.assertIsNone(result.receipt)
        self.assertEqual(len(calls), 1)
        reasons = {r.get('reason') for r in self.records()}
        self.assertTrue({'context_changed', 'in_flight', 'duplicate', 'clarification'} <= reasons)
        self.assertFalse(workflow._pending)
        self.assert_private()

    def test_no_payload_logging_calls_or_new_sinks_in_approved_sources(self):
        paths = ['live/sophon_live/' + name + '.py' for name in
                 ('gateway', 'realtime', 'adapters', 'backend', 'mario_bridge', 'mario_live_client', 'mario_vehicle_workflow')]
        paths += ['tag/plugin/sophon_realtime/' + name + '.py' for name in ('duplex', 'bridge')]
        for path in paths:
            tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call): continue
                if isinstance(node.func, ast.Name): self.assertNotEqual(node.func.id, 'print', path)
                if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                    if node.func.value.id in ('log', 'logger'):
                        self.assertNotIn(node.func.attr, ('exception', 'info', 'debug', 'warning', 'error'), path)


    async def test_real_realtime_output_pump_many_chunks_and_stale_control(self):
        traces = []
        for level in (logging.INFO, logging.DEBUG):
            self.reset(level); s = self.session()
            events = []
            for _ in range(500):
                events.extend(({'t': 'text', 'rid': 'native_one', 'delta': SECRET},
                               {'t': 'audio', 'rid': 'native_one', 'pcm': Samples([0.] * 2400), 'sr': 24000}))
            events.append({'t': 'done', 'rid': 'native_one'})
            class Queue:
                async def get(self):
                    if events: return events.pop(0)
                    s.closed = True; return {'t': 'end'}
            s.engine.q = Queue()
            await s._engine_events()
            self.assertFalse(s._open)
            terminals = [r for r in self.records() if r['event'] == 'output_terminal']
            self.assertEqual(len(terminals), 1)
            self.assertEqual(terminals[0]['operation'], 'gateway_send')
            self.assertEqual(terminals[0]['audio_samples'], 1200000)
            self.assertEqual(terminals[0]['text_chars'], len(SECRET) * 500)
            self.assertEqual(terminals[0]['native_request'], 'native_one')
            self.assertLess(len(self.records()), 8)
            self.assert_private(); traces.append(copy.deepcopy(s.ws.events))
            await s.close()
        self.assertEqual(*traces)
        self.reset(logging.DEBUG); s = self.session(); s._speech_enabled = True; s._speech_floor = 2
        events = [{'t': 'text', 'rid': 'stale_native', 'delta': SECRET, 'speech_generation': 1, 'speech_owner': None}] * 500
        s.engine.q = Queue()
        await s._engine_events()
        self.assertFalse(s.ws.events)
        self.assertEqual(sum(r['event'] == 'stale_output' for r in self.records()), 1)
        self.assert_private()

    async def test_gateway_pump_successful_send_not_playback_and_failure(self):
        g = self.G(Wire(), SimpleNamespace(), None, asyncio.Lock())
        class ThreeFrames(Wire):
            async def send(self, data):
                if len(self.events) == 3: raise Disconnected(SECRET)
                await super().send(data)
        g.ws = ThreeFrames()
        g.play.append((Samples([0.] * 4800), 'native_audio'))
        g.resp['native_audio'] = dict(text='', released=0, audio_s=.3, played_s=0., start_ms=None,
                                      done=True, asr=None, _native_rid='native_audio')
        await asyncio.wait_for(g._pump(), 2)
        self.assertTrue(g.closed)
        self.assertEqual(len(g.ws.events), 3)
        terminal = [r for r in self.records() if r['event'] == 'output_terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['audio_samples'], 4800)
        self.assertEqual(terminal[0]['audio_bytes'], 9600)
        self.assertEqual(terminal[0]['playback'], 'unknown')
        self.assertEqual(terminal[0]['operation'], 'gateway_send')
        self.assertIn('send_failure', {r.get('reason') for r in self.records()})
        await g.close('offline')
        self.assertEqual(sum(r['event'] == 'output_terminal' for r in self.records()), 1)
        self.assert_private()


    async def test_response_done_send_failure_reports_disconnected_not_completed(self):
        s = self.session(); r = await s._begin(); s.ws.fail = True
        await s._finish(r)
        terminal = [e for e in self.records() if e['event'] == 'output_terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['outcome'], 'disconnected')
        self.assert_private()

    async def test_tag_real_projection_counts_and_generation_completion_not_playback(self):
        ns, plugin, buf = self.tag()
        ns.update(DuplexDataPlane=object, Mapping=__import__('collections.abc', fromlist=['Mapping']).Mapping,
                  NATIVE_SPEECH_CONTROL_V1=False, LEAD_TRIM=0, REP_GUARD=False, HIST_TURNS=10, HIST_SEC=60,
                  _display=lambda text, _: text,
                  _tools=SimpleNamespace(cut_tool=lambda text: text, parse_tool_calls=lambda _: [], has_tool=lambda _: False))
        plane_ns = original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], ns)
        plane = plane_ns['SophonDataPlane'](plugin, lambda *_: SECRET)
        # The original plugin methods resolve globals in their compiled module.
        plugin._finish_reply.__globals__.update({k: ns[k] for k in ('HIST_TURNS', 'HIST_SEC', '_tools')})
        context = LU.Context(self.log, 'tag_request', planned_request='planned_one', native_session='native_one')
        info = dict(kind='reply', buf=buf, a_text='', raw='', a_audio=[], t_plan=time.monotonic(), released=True,
                    spec=False, held=[], user=Samples([0.]), _diag=context, _log=LU.Output(context))
        plugin._reqs['planned_one'] = info
        events = []
        for _ in range(500):
            text = SimpleNamespace(request_id='planned_one', stage_id=0, outputs=[SimpleNamespace(text=SECRET)],
                                   multimodal_output={}, finished=False)
            audio = SimpleNamespace(request_id='planned_one', stage_id=2, outputs=[],
                                    multimodal_output={'audio': (Samples([0.] * 1600),), 'sr':16000}, finished=False)
            events.extend(plane.project({'data_plane_outputs':[text, audio]}))
        done = SimpleNamespace(request_id='planned_one', stage_id=2, outputs=[], multimodal_output={}, finished=True)
        events.extend(plane.project({'data_plane_outputs':[done]}))
        self.assertEqual(len(events), 1001)
        self.assertNotIn('planned_one', plugin._reqs)
        terminal = [r for r in self.records() if r['event'] == 'output_terminal']
        self.assertEqual(len(terminal), 1)
        self.assertEqual(terminal[0]['audio_samples'], 800000)
        self.assertEqual(terminal[0]['audio_bytes'], 3200000)
        self.assertEqual(terminal[0]['text_chars'], len(SECRET) * 500)
        self.assertEqual(terminal[0]['playback'], 'unknown')
        self.assertLess(len(self.records()), 10)
        self.assert_private()

    async def test_gateway_handshake_mapping_keeps_concurrent_sessions_distinct(self):
        ns = self.G.on_start.__globals__
        counter = itertools.count()
        class Adapter(Engine):
            def __init__(self, *_):
                super().__init__(); self._native_session_id = 'native_' + str(next(counter))
            async def start(self, **kwargs): self.events.append(('start', kwargs))
        ns.update(VllmOmniAdapter=Adapter, CJK=__import__('re').compile('[中]'), INPUT_CONTENT_TYPES={})
        sessions = []
        for _ in range(2):
            s = self.G(Wire(), SimpleNamespace(engine=SECRET, bridge=SECRET), None, asyncio.Lock())
            s._sys = lambda: SECRET
            ok = await s.on_start({'session': {'instructions': SECRET}})
            self.assertTrue(ok); sessions.append(s)
        records = [r for r in self.records() if r['event'] == 'session_open']
        self.assertEqual(len(records), 2)
        self.assertNotEqual(records[0]['gateway_session'], records[1]['gateway_session'])
        self.assertNotEqual(records[0]['native_session'], records[1]['native_session'])
        self.assertTrue(all(r['mapping'] == 'exact' for r in records))
        for s in sessions: await s.close('offline')
        self.assert_private()


    async def test_mixed_response_frame_diagnostic_counts_keep_both_real_owners(self):
        g = self.G(Wire(), SimpleNamespace(), None, asyncio.Lock())
        class ThreeFrames(Wire):
            async def send(self, data):
                if len(self.events) == 3: raise Disconnected(SECRET)
                await super().send(data)
        g.ws = ThreeFrames()
        for rid in ('native_a', 'native_b'):
            g.play.append((Samples([0.] * 2400), rid))
            g.resp[rid] = dict(text='', released=0, audio_s=.15, played_s=0., start_ms=None,
                              done=True, asr=None, _native_rid=rid)
        await asyncio.wait_for(g._pump(), 2)
        terminals = [r for r in self.records() if r['event'] == 'output_terminal']
        self.assertEqual({r['native_request']: r['audio_samples'] for r in terminals},
                         {'native_a': 2400, 'native_b': 2400})
        self.assertTrue(all(r['mapping'] == 'exact' for r in terminals))
        self.assertTrue(all(r['playback'] == 'unknown' for r in terminals))
        await g.close('offline')
        self.assertEqual(sum(r['event'] == 'output_terminal' for r in self.records()), 2)
        self.assert_private()


    async def test_delegate_fallback_and_cancel_have_one_terminal_without_exception_payload(self):
        s = self.session()
        async def fail(*_): raise RuntimeError(SECRET)
        s.bo = SimpleNamespace(run=fail)
        event = {'call_id': 'delegate_one', 'arguments': {'task': SECRET}}
        await s._delegate(event)
        terminal = [r for r in self.records() if r['event'] == 'delegation' and r['phase'] == 'terminal']
        self.assertEqual([r['outcome'] for r in terminal], ['fallback'])
        self.assertEqual(len(s.engine.events), 1)
        async def cancel(*_): raise asyncio.CancelledError
        s.bo.run = cancel
        with self.assertRaises(asyncio.CancelledError): await s._delegate(event)
        terminal = [r for r in self.records() if r['event'] == 'delegation' and r['phase'] == 'terminal']
        self.assertEqual([r['outcome'] for r in terminal], ['fallback', 'cancelled'])
        self.assertEqual(len(s.engine.events), 1)
        self.assert_private()


    async def test_tag_speculative_release_fallback_minimum_pause_and_stale_check(self):
        ns, plugin, buf = self.tag()
        payload = {'format': 'pcm_f32le', 'sample_rate_hz': 16000, 'audio': ''}
        releases = []
        buf.speech_ms = 500; buf.silence_ms = 500; buf.pending_reply = True
        buf.spec_id = 'spec_one'; buf.spec_gen = buf.gen
        buf.owner_release = lambda sid: releases.append(sid) or True
        self.assertIsNone(buf.prepare_append(payload, operation_id='release', chunk_period_ms=100, allow_emit=False))
        self.assertEqual(releases, ['spec_one']); self.assertFalse(buf.pending_reply)
        self.assertIn('released', [r['outcome'] for r in self.records() if r['event'] == 'speculative_reply'])
        buf.speech_ms = 500; buf.silence_ms = 2100; buf.next_check = len(ns['CHECKS'])
        self.assertIsNone(buf.prepare_append(payload, operation_id='fallback', chunk_period_ms=100, allow_emit=False))
        self.assertTrue(buf.pending_reply); self.assertTrue(buf.fallback)
        self.assertIn('fallback', {r.get('reason') for r in self.records()})
        ns['MIN_RELEASE'] = 1.; buf.silence_ms = 500
        self.assertIsNone(buf.prepare_append(payload, operation_id='wait', chunk_period_ms=100, allow_emit=False))
        self.assertIn('minimum_pause', {r.get('reason') for r in self.records()})
        buf.pending_reply = False
        def supersede(*_): buf.gen += 1; return .99, .01
        ns['turn_prob_http'] = supersede
        buf._start_check(.8, 1)
        self.assertFalse(buf.pending_reply)
        self.assertEqual(self.records()[-1]['reason'], 'owner_changed')
        self.assert_private()


    async def test_failing_log_handler_cannot_prevent_disconnect_fence_and_cleanup(self):
        class BrokenHandler(logging.Handler):
            def emit(self, record):
                raise OSError(SECRET)

        session = self.session()
        response = await session._begin(erid='native_one')
        session.ws.fail = True
        original = self.log.handlers
        self.log.handlers = [BrokenHandler()]
        try:
            await session.send({'type': 'error', 'transcript': SECRET})
            self.assertTrue(session.closed)
            self.assertTrue(response['_log'].done)
            await session.close()
            self.assertFalse(session._native_responses)
            self.assertTrue(session._diag._closed)
        finally:
            self.log.handlers = original


    async def test_tag_prefix_projection_keeps_first_and_terminal_mapping_compatible(self):
        for speech in (False, True):
            with self.subTest(speech=speech):
                self.reset(logging.DEBUG)
                ns, plugin, buf = self.tag()
                ns.update(DuplexDataPlane=object, Mapping=__import__('collections.abc', fromlist=['Mapping']).Mapping,
                          NATIVE_SPEECH_CONTROL_V1=speech, LEAD_TRIM=0, REP_GUARD=False, HIST_TURNS=10,
                          _display=lambda text, _: text,
                          _tools=SimpleNamespace(cut_tool=lambda text: text, parse_tool_calls=lambda _: [], has_tool=lambda _: False))
                plane = original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], ns)['SophonDataPlane'](plugin, lambda *_: SECRET)
                context = LU.Context(self.log, 'tag_request', planned_request='req_one', mapping='exact')
                info = dict(kind='reply', buf=buf, a_text='', raw='', a_audio=[], t_plan=time.monotonic(),
                            released=True, spec=False, held=[], user=Samples([0.]), speech_generation=0,
                            _diag=context, _log=LU.Output(context))
                plugin._reqs['req_one'] = info
                if speech:
                    buf.speech_control = dict(owner=None, generation=0)
                text = SimpleNamespace(request_id='req_one_stage_2', stage_id=0,
                                       outputs=[SimpleNamespace(text='fixture')], multimodal_output={}, finished=False)
                done = SimpleNamespace(request_id='req_one_stage_2', stage_id=2,
                                       outputs=[], multimodal_output={}, finished=True)
                list(plane.project({'data_plane_outputs': [text, done]}))
                records = [r for r in self.records() if r['event'] in ('first_text', 'output_terminal')]
                self.assertEqual(len(records), 2)
                for record in records:
                    self.assertEqual(record['mapping'], 'prefix_compat')
                    self.assertEqual(record['planned_request'], 'req_one')
                    self.assertEqual(record['native_request'], 'req_one_stage_2')
                self.assertEqual(records[-1]['outcome'], 'completed')


    async def test_tag_retired_checks_and_pending_replies_have_terminal_records(self):
        ns, plugin, buf = self.tag()
        ns.update(DuplexDataPlane=object, Mapping=__import__('collections.abc', fromlist=['Mapping']).Mapping,
                  NATIVE_SPEECH_CONTROL_V1=False, DuplexAppendPlan=SimpleNamespace, SYS={'zh': 'fixture'})
        plane = original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], ns)['SophonDataPlane'](plugin, lambda *_: SECRET)
        context = LU.Context(self.log, 'tag_request', planned_request='check_one')
        check = dict(kind='check', buf=buf, _diag=context, _log=LU.Output(context))
        plugin._reqs['check_one'] = check
        done = SimpleNamespace(request_id='check_one', stage_id=0, outputs=[], finished=True)
        self.assertEqual(len(list(plane.project({'data_plane_outputs': [done]}))), 1)
        self.assertNotIn('check_one', plugin._reqs)
        self.assertTrue(check['_log'].done)
        self.assertTrue(buf.decision_ready)
        plugin._bufs[id(buf)] = buf
        plugin.tok = SimpleNamespace(apply_chat_template=lambda *_, **__: 'rendered')
        old = []
        for rid in ('muted_reply', 'speculative_reply'):
            context = LU.Context(self.log, 'tag_request', planned_request=rid)
            info = dict(kind='reply', buf=buf, released=False, _diag=context, _log=LU.Output(context))
            plugin._reqs[rid] = info
            old.append(info)
        buf.mute_rid = 'muted_reply'
        payload = dict(sophon_kind='reply', sophon_buf=id(buf), say='fixture',
                       audio=base64.b64encode(Samples([0.]).tobytes()).decode())
        with patch.dict(os.environ, {'SOPHON_DEBUG_DIR': '', 'SOPHON_DEBUG_WAV': ''}):
            plugin.plan_append(request_id='next_reply', fence=None, session_config={}, runtime_config={},
                               seq=0, turn_seq=0, payload=payload, final=False, sampling_params=None)
        self.assertEqual(set(plugin._reqs), {'next_reply'})
        self.assertTrue(all(info['_log'].done for info in old))
        terminals = [r for r in self.records() if r['event'] == 'output_terminal']
        self.assertEqual(len(terminals), 3)
        self.assertEqual(terminals[0]['outcome'], 'completed')
        for record in terminals[1:]:
            self.assertEqual(record['outcome'], 'interrupted')
            self.assertEqual(record['native_stop'], 'unverified')
            self.assertEqual(record['playback'], 'unknown')


    async def test_backoffice_malformed_metadata_never_retries_and_cancellation_propagates(self):
        for level in (logging.INFO, logging.DEBUG):
            for message, error in ((None, AttributeError), ({'tool_calls': 1}, TypeError),
                                   (asyncio.CancelledError(), asyncio.CancelledError)):
                with self.subTest(level=level, error=error.__name__):
                    self.reset(level)
                    wire, business = [], []
                    class Response:
                        status = 200
                        async def __aenter__(self):
                            if isinstance(message, BaseException): raise message
                            return self
                        async def __aexit__(self, *_): pass
                        async def json(self, **_): return {'choices': [{'message': message}]}
                    class HTTP:
                        def __init__(self, **_): pass
                        async def __aenter__(self): return self
                        async def __aexit__(self, *_): pass
                        def post(self, *_args, **_kwargs):
                            wire.append('request'); return Response()
                    ns = dict(self.ns, aiohttp=SimpleNamespace(ClientSession=HTTP, ClientTimeout=lambda **_: None),
                              MODEL='fixture-model', URL=SECRET, _key=lambda: SECRET, MAX_STEPS=2, THINK=False,
                              THINK_BUDGET=0, RELAY=True, BACK_SYS=SECRET, ANSWER_SYS=SECRET, MAX_FAILS=2)
                    ns = original_classes('live/sophon_live/backend.py', ['BackOffice', '_say'], ns)
                    async def call_tool(*args): business.append(args); return SECRET
                    with self.assertRaises(error):
                        await ns['BackOffice']('sess_malformed').run(SECRET, [], SECRET, call_tool)
                    self.assertEqual(len(wire), 1)
                    self.assertEqual(business, [])
                    terminals = [r for r in self.records() if r['event'] == 'model_request' and r['phase'] == 'terminal']
                    self.assertEqual(len(terminals), 1)
                    self.assertEqual(terminals[0]['outcome'], 'cancelled' if error is asyncio.CancelledError else 'completed')
                    if error is not asyncio.CancelledError:
                        failures = [r for r in self.records() if r['event'] == 'model_step' and r['outcome'] == 'failed']
                        self.assertEqual(len(failures), 1)
                        self.assertEqual(failures[0]['reason'], 'malformed')
                    self.assertFalse(any(r['event'] == 'model_retry' for r in self.records()))
                    self.assert_private()


if __name__ == '__main__':
    unittest.main()
