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
