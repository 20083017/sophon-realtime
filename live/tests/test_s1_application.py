"""S1 application relay with synthetic memory/native boundaries only."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from live.sophon_live.s1_application import (
    ApplicationConfig, ApplicationError, PlannerAllowance, S1ApplicationSession, ApplicationServer,
)


class Peer:
    def __init__(self):
        self.q=asyncio.Queue(); self.sent=[]; self.changed=asyncio.Event(); self.closed=False
    async def send(self, raw):
        self.sent.append(json.loads(raw)); self.changed.set()
    def __aiter__(self): return self
    async def __anext__(self):
        value=await self.q.get()
        if value is None: raise StopAsyncIteration
        return json.dumps(value)
    async def close(self): self.closed=True


class FakeRoute:
    instructions='SYNTHETIC current script'
    tools=[dict(type='function',name='switch_script')]
    def __init__(self):
        self.calls=[]; self.started=asyncio.Event(); self.release=asyncio.Event(); self.closed=False
    async def execute(self,*args,**kwargs):
        self.calls.append((args,kwargs)); self.started.set(); await self.release.wait()
        return SimpleNamespace(output='SYNTHETIC state result',instructions='SYNTHETIC new script',context_changed=True,operation_state='completed')
    async def close(self): self.closed=True


class ConfigTests(unittest.TestCase):
    def config(self,**changes):
        values=dict(upstream_url='ws://127.0.0.1:8780/v1/realtime',allowed_origins=('http://localhost:18781',))
        values.update(changes)
        return ApplicationConfig(**values)

    def test_loopback_explicit_origin_and_budget_validation(self):
        self.assertEqual(self.config().mario_request_limit,0)
        for changes in [dict(host='0.0.0.0'),dict(port=True),dict(upstream_url='ws://example.invalid/v1/realtime'),
                        dict(upstream_url='ws://127.0.0.1/v1/realtime?route=anything'),
                        dict(allowed_origins=('http://example.invalid',)),dict(mario_request_limit=1),
                        dict(session_timeout_s=True),dict(service_lifetime_s=0)]:
            with self.subTest(changes=changes),self.assertRaises((ApplicationError,TypeError)):
                self.config(**changes)

    def test_new_interactive_ledger_never_resets_and_rejects_simultaneous_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            cfg=self.config(mario_request_limit=1,mario_grant_id='synthetic-grant',
                planner_binding_file=str(root/'planner.json'),mario_ledger_file=str(root/'allowance.json'),artifact_root=str(root))
            ledger=PlannerAllowance(cfg)
            with self.assertRaises(FileExistsError): PlannerAllowance(cfg)
            asyncio.run(ledger.reserve()); self.assertEqual(ledger.remaining,0); ledger.close()
            reopened=PlannerAllowance(cfg)
            with self.assertRaises(ApplicationError): asyncio.run(reopened.reserve())
            reopened.close()
            self.assertEqual(len(json.loads((root/'allowance.json').read_text())['attempts']),1)


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.browser,self.upstream,self.route=Peer(),Peer(),FakeRoute()
        self.s=S1ApplicationSession(self.browser,self.upstream,'s1_b',lambda *a:self.route)
        await self.s.on_upstream(dict(type='session.created',session=dict(id='sess_test')))
        await self.s.on_upstream(dict(type='input_audio_buffer.committed',item_id='input_one'))
        await self.s.on_upstream(dict(type='conversation.item.input_audio_transcription.completed',
                                     item_id='input_one',transcript='SYNTHETIC user original'))
        self.worker=asyncio.create_task(self.s.execute_tools()); self.s.tasks.append(self.worker)

    async def asyncTearDown(self):
        await asyncio.wait_for(self.s.close(),2)
        self.assertTrue(self.route.closed); self.assertTrue(self.upstream.closed)
        self.assertTrue(self.worker.done())

    async def call(self,identity='call_one'):
        await self.s.on_upstream(dict(type='response.function_call_arguments.done',call_id=identity,
                                     name='switch_script',arguments='{"target_script":"Script_4"}'))
        await asyncio.wait_for(self.route.started.wait(),1)

    async def wait_sent(self,count):
        while len(self.upstream.sent)<count:
            self.upstream.changed.clear()
            async with asyncio.timeout(1): await self.upstream.changed.wait()

    async def test_context_ack_precedes_original_call_result_and_one_continuation(self):
        await self.call(); self.route.release.set(); await self.wait_sent(1)
        self.assertEqual(self.upstream.sent[0]['type'],'session.update')
        self.assertEqual(len(self.upstream.sent),1)
        await self.s.on_upstream(dict(type='session.updated',session=dict(id='sess_test')))
        await self.wait_sent(3)
        output=self.upstream.sent[1]
        self.assertEqual((output['type'],output['item']['call_id']),('conversation.item.create','call_one'))
        self.assertEqual(self.upstream.sent[2],dict(type='response.create'))
        self.assertEqual(self.route.calls[0][1]['original_input'],'SYNTHETIC user original')
        await self.s.on_upstream(dict(type='response.function_call_arguments.done',call_id='call_one',
                                     name='switch_script',arguments='{"target_script":"Script_4"}'))
        self.assertEqual(len(self.route.calls),1)

    async def wait_error(self,code):
        while not any(e.get('error',{}).get('code')==code for e in self.browser.sent):
            self.browser.changed.clear()
            async with asyncio.timeout(1): await self.browser.changed.wait()

    async def test_vad_revokes_speech_not_known_business_result(self):
        await self.call()
        await self.s.on_upstream(dict(type='input_audio_buffer.speech_started'))
        self.route.release.set()
        await self.wait_error('stale-speech-withheld-business-not-rolled-back')
        self.assertEqual(len(self.route.calls),1)
        self.assertEqual(self.upstream.sent,[])

    async def assert_queued_call_is_rejected_before_execution(self, superseding_event):
        await self.call()
        queued=dict(type='response.function_call_arguments.done',call_id='call_queued',
                    name='switch_script',arguments='{"target_script":"Script_4"}')
        await self.s.on_upstream(queued)
        await self.s.on_upstream(superseding_event)
        self.route.release.set()
        await self.wait_error('stale-call-not-executed')
        self.assertEqual(len(self.route.calls),1)
        self.assertIn('call_queued',self.s.submitted)
        self.assertEqual(self.upstream.sent,[])
        await self.s.on_upstream(queued)
        self.assertTrue(self.s.tool_queue.empty())
        self.assertEqual(len(self.route.calls),1)

    async def test_vad_rejects_queued_old_epoch_before_core_execution(self):
        await self.assert_queued_call_is_rejected_before_execution(
            dict(type='input_audio_buffer.speech_started'))

    async def test_new_input_rejects_queued_old_item_before_core_execution(self):
        await self.assert_queued_call_is_rejected_before_execution(
            dict(type='input_audio_buffer.committed',item_id='input_two'))

    async def test_native_error_payload_never_reaches_browser(self):
        self.browser.sent.clear()
        await self.s.on_upstream(dict(type='error',event_id='SYNTHETIC private identifier',
            error=dict(code='SYNTHETIC private code',message='SYNTHETIC private payload'),
            details={'input':'SYNTHETIC private history'}))
        self.assertEqual(self.browser.sent,[dict(type='error',error=dict(
            type='application_error',code='native-request-rejected',message='native-request-rejected'))])

    async def test_native_context_rejection_never_posts_a_success_result(self):
        await self.call(); self.route.release.set(); await self.wait_sent(1)
        await self.s.on_upstream(dict(type='error',error=dict(code='refused',message='SYNTHETIC private')))
        await self.wait_error('application-operation-failed-or-unknown')
        self.assertEqual(len(self.upstream.sent),1)
        self.assertIn('call_one',self.s.submitted)

    async def test_conflicting_public_call_is_rejected_not_reexecuted(self):
        await self.call()
        with self.assertRaises(ApplicationError):
            await self.s.on_upstream(dict(type='response.function_call_arguments.done',call_id='call_one',
                name='switch_script',arguments='{"target_script":"Script_1"}'))
        self.assertEqual(len(self.route.calls),1)

    async def test_browser_cannot_submit_function_outputs_or_replace_owned_policy(self):
        self.browser.q.put_nowait(dict(type='conversation.item.create',item=dict(type='function_call_output',call_id='fake',output='fake')))
        self.browser.q.put_nowait(None)
        await self.s.from_browser()
        self.assertEqual(self.upstream.sent,[])
        await self.wait_error('browser-event-not-owned-by-this-route')
        self.browser.q.put_nowait(dict(type='session.update',session=dict(
            instructions='untrusted override',tools=[{'name':'unknown'}],audio={})))
        self.browser.q.put_nowait(None)
        task=asyncio.create_task(self.s.from_browser()); self.s.tasks.append(task)
        await self.wait_sent(1)
        config=self.upstream.sent[0]['session']
        self.assertEqual(config['instructions'],self.route.instructions)
        self.assertEqual(config['tools'],self.route.tools)
        await self.s.on_upstream(dict(type='session.updated',session=dict(id='sess_test')))
        await asyncio.wait_for(task,1)

    async def test_call_without_current_transcription_does_not_execute(self):
        await self.s.on_upstream(dict(type='input_audio_buffer.committed',item_id='input_two'))
        await self.s.on_upstream(dict(type='response.function_call_arguments.done',call_id='call_two',
            name='switch_script',arguments='{}'))
        await self.wait_error('current-input-transcription-unavailable')
        self.assertEqual(self.route.calls,[])
        self.assertEqual(self.upstream.sent,[])


class LoopbackApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self,route):
        from unittest.mock import patch
        import websockets
        from live.sophon_live import s1_application as module
        from live.sophon_live.s1_routes import RouteSession
        native_inputs=[]; planner_steps=[]; state_results=[]; sessions=[]
        async def planner(request):
            planner_steps.append(request)
            return json.dumps((dict(type='SWITCH',target_script='Script_4'),
                dict(type='SKILL',skill='vehicle_query',params=dict(vehicle_id='DEMO_CAR')),
                dict(type='FINAL',response='这是虚构演示车辆，有四个座位。'))[len(planner_steps)-1])
        def factory(mode,sid):
            session=RouteSession(mode,sid,planner=planner if mode=='s1_a' else None)
            sessions.append(session); return session
        async def upstream(ws):
            await ws.send(json.dumps(dict(type='session.created',session=dict(id='sess_loopback'))))
            greeted=False; rounds=0
            async for raw in ws:
                ev=json.loads(raw); native_inputs.append(ev)
                if ev['type']=='session.update':
                    await ws.send(json.dumps(dict(type='session.updated',session=dict(id='sess_loopback'))))
                    if not greeted:
                        greeted=True
                        for event in (dict(type='input_audio_buffer.committed',item_id='input_one'),
                            dict(type='conversation.item.input_audio_transcription.completed',item_id='input_one',transcript='SYNTHETIC demo car request'),
                            dict(type='response.function_call_arguments.done',call_id='call_switch' if route=='s1_b' else 'call_mario',
                                 name='switch_script' if route=='s1_b' else 'mario_request',
                                 arguments=json.dumps(dict(target_script='Script_4') if route=='s1_b' else dict(task='SYNTHETIC demo request')))):
                            await ws.send(json.dumps(event))
                elif ev['type']=='conversation.item.create':
                    state_results.append(json.loads(ev['item']['output']))
                elif ev['type']=='response.create':
                    rounds+=1
                    if route=='s1_b' and rounds==1:
                        await ws.send(json.dumps(dict(type='response.function_call_arguments.done',call_id='call_skill',name='mario_skill',
                            arguments=json.dumps(dict(skill='vehicle_query',params=dict(vehicle_id='DEMO_CAR'))))))
                    else:
                        await ws.send(json.dumps(dict(type='response.output_audio.delta',response_id='resp_answer',item_id='item_answer',delta='ACAAIA==')))
                        await ws.send(json.dumps(dict(type='response.done',response=dict(id='resp_answer',status='completed'))))
        with patch.object(module,'API_KEYS',set()):
            async with websockets.serve(upstream,'127.0.0.1',0) as native:
                port=native.sockets[0].getsockname()[1]
                with tempfile.TemporaryDirectory() as directory:
                    root=Path(directory).resolve()
                    settings=dict(upstream_url=f'ws://127.0.0.1:{port}/v1/realtime',allowed_origins=('http://localhost:18781',))
                    if route=='s1_a':
                        settings.update(mario_request_limit=3,mario_grant_id='synthetic-loopback-only',
                            planner_binding_file=str(root/'unused.json'),mario_ledger_file=str(root/'ledger.json'),artifact_root=str(root))
                    app=ApplicationServer(ApplicationConfig(**settings),session_factory=factory)
                    try:
                        async with websockets.serve(app.handler,'127.0.0.1',0,process_request=app.process_request) as relay:
                            relay_port=relay.sockets[0].getsockname()[1]
                            async with websockets.connect(f'ws://127.0.0.1:{relay_port}/v1/realtime?route={route}',origin='http://localhost:18781',proxy=None) as browser:
                                await browser.send(json.dumps(dict(type='session.update',session=dict(audio={}))))
                                async with asyncio.timeout(5):
                                    async for raw in browser:
                                        ev=json.loads(raw)
                                        self.assertNotEqual(ev['type'],'error',ev)
                                        if ev['type']=='response.done': break
                    finally:
                        if app.allowance is not None: app.allowance.close()
        self.assertTrue(sessions[0].snapshot()['closed'])
        self.assertEqual(len(planner_steps),3 if route=='s1_a' else 0)
        self.assertEqual(len(state_results),1 if route=='s1_a' else 2)
        self.assertEqual(sessions[0].snapshot()['current_script'],'Script_4')
        self.assertEqual(sessions[0].snapshot()['revision'],2)
        self.assertEqual(sum(e['type']=='response.create' for e in native_inputs),1 if route=='s1_a' else 2)

    async def test_actual_route_b_through_real_loopback_relay(self):
        await self.exercise('s1_b')

    async def test_actual_route_a_with_fake_planner_through_real_loopback_relay(self):
        await self.exercise('s1_a')

    async def test_actual_http_planner_binding_and_new_grant_consumption(self):
        from aiohttp import web
        from live.sophon_live.s1_routes import RouteSession
        posts=[]
        outcomes=[dict(type='SWITCH',target_script='Script_4'),
                  dict(type='SKILL',skill='vehicle_query',params=dict(vehicle_id='DEMO_CAR')),
                  dict(type='FINAL',response='SYNTHETIC fictional result: four seats.')]
        async def complete(request):
            posts.append(await request.json())
            return web.json_response(dict(model='synthetic-model',choices=[dict(index=0,finish_reason='stop',
                message=dict(role='assistant',content=json.dumps(outcomes[len(posts)-1])))]))
        http=web.Application(); http.router.add_post('/v1/chat/completions',complete)
        runner=web.AppRunner(http,access_log=None); await runner.setup()
        await web.TCPSite(runner,'127.0.0.1',0).start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory).resolve(); binding=root/'planner.json'
                port=runner.addresses[0][1]
                binding.write_text(json.dumps(dict(role='mario-planner',base_url=f'http://127.0.0.1:{port}/v1',model_id='synthetic-model')))
                config=ApplicationConfig(upstream_url='ws://127.0.0.1:8780/v1/realtime',allowed_origins=('http://localhost:18781',),
                    mario_request_limit=3,mario_grant_id='synthetic-http-only',planner_binding_file=str(binding),
                    mario_ledger_file=str(root/'ledger.json'),artifact_root=str(root))
                server=ApplicationServer(config)
                session=server.make_session('s1_a','sess_http')
                try:
                    self.assertIsInstance(session,RouteSession)
                    result=await session.execute('call_http','mario_request',dict(task='SYNTHETIC inspect demo'),
                        input_id='input_http',original_input='SYNTHETIC user original')
                    self.assertEqual(result.operation_state,'completed')
                    self.assertEqual(result.planner_attempts,3)
                    self.assertEqual(len(posts),3)
                    self.assertEqual(server.allowance.remaining,0)
                    self.assertFalse(server.capability()['routes']['s1_a'])
                finally:
                    await session.close()
                    for planner in server.owned_planners: await planner.close()
                    server.allowance.close()
                self.assertTrue(all(planner.client.stats()['closed'] for planner in server.owned_planners))
        finally:
            await runner.cleanup()
