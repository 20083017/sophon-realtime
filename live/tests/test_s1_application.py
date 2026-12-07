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
    async def exercise(self,route,diagnostics=False):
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
                    if diagnostics:
                        settings.update(artifact_root=str(root),diagnostics_file=str(root/'observations.jsonl'))
                    app=ApplicationServer(ApplicationConfig(**settings),session_factory=factory)
                    if diagnostics:
                        from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
                        app.diagnostics=await ApplicationDiagnostics.open(str(root),str(root/'observations.jsonl'))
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
                        if app.diagnostics is not None: await app.diagnostics.close()
                        if app.allowance is not None: app.allowance.close()
                    if diagnostics:
                        records=[json.loads(line) for line in (root/'observations.jsonl').read_text().splitlines()]
                        self.assertTrue(records[-1]['diagnostics_complete'])
                        self.assertEqual(records[-1]['event'],'application_session_closed')
                        self.assertEqual(sum(r['event']=='tool_execution_completed' for r in records),2)
                        self.assertEqual(sum(r['event']=='response_create_submitted' for r in records),2)
                        self.assertTrue(app.diagnostics.stream.closed)
        self.assertTrue(sessions[0].snapshot()['closed'])
        self.assertEqual(len(planner_steps),3 if route=='s1_a' else 0)
        self.assertEqual(len(state_results),1 if route=='s1_a' else 2)
        self.assertEqual(sessions[0].snapshot()['current_script'],'Script_4')
        self.assertEqual(sessions[0].snapshot()['revision'],2)
        self.assertEqual(sum(e['type']=='response.create' for e in native_inputs),1 if route=='s1_a' else 2)

    async def test_actual_route_b_through_real_loopback_relay(self):
        await self.exercise('s1_b')

    async def test_opt_in_actual_route_b_evidence_through_real_loopback_relay(self):
        await self.exercise('s1_b',diagnostics=True)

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


class DiagnosticConfigTests(unittest.TestCase):
    def config(self,**changes):
        values=dict(upstream_url='ws://127.0.0.1:8780/v1/realtime',allowed_origins=('http://localhost:18781',))
        values.update(changes); return ApplicationConfig(**values)

    def test_disabled_default_and_bad_target_before_any_ledger_write(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        self.assertEqual(self.config().diagnostics_file, '')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            with patch.object(module, 'PlannerAllowance') as ledger:
                with self.assertRaises(ApplicationError):
                    ApplicationServer(self.config(artifact_root=str(root), diagnostics_file=str(root.parent/'escape.jsonl'),
                        mario_request_limit=1, mario_grant_id='fixture', planner_binding_file='unused',
                        mario_ledger_file=str(root/'ledger.json')))
                ledger.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])
            for value in (None, 1, True):
                with self.assertRaises(ApplicationError): self.config(diagnostics_file=value)

    def test_cli_override_reaches_validated_config_without_starting_service(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); target=root/'diagnostics.jsonl'
            config=root/'config.json'
            config.write_text(json.dumps(dict(upstream_url='ws://127.0.0.1:8780/v1/realtime',
                allowed_origins=['http://localhost:18781'], artifact_root=str(root))))
            with patch.object(module, 'ApplicationServer') as server, patch.object(module.asyncio, 'run') as run:
                server.return_value.run.return_value=None
                module.main(['--config', str(config), '--diagnostics-file', str(target)])
                run.assert_called_once_with(None)
                self.assertEqual(server.call_args.args[0].diagnostics_file, str(target))
            self.assertFalse(target.exists())


class GatedPeer(Peer):
    def __init__(self):
        super().__init__(); self.gates={}; self.entered={}
    def gate(self, kind):
        self.gates[kind]=asyncio.Event(); self.entered[kind]=asyncio.Event()
    async def send(self, raw):
        kind=json.loads(raw)['type']
        if kind in self.gates:
            self.entered[kind].set(); await self.gates[kind].wait()
        await super().send(raw)


class DiagnosticSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
        from live.sophon_live.s1_routes import RouteSession
        self.directory=tempfile.TemporaryDirectory(); self.root=Path(self.directory.name).resolve()
        self.path=self.root/'application.jsonl'
        self.sink=await ApplicationDiagnostics.open(str(self.root),str(self.path))
        self.observation=self.sink.session()
        self.browser,self.upstream=Peer(),GatedPeer()
        self.route=RouteSession('s1_b','sess_fixture')
        self.s=S1ApplicationSession(self.browser,self.upstream,'s1_b',lambda *a:self.route, diagnostics=self.observation)
        await self.s.on_upstream(dict(type='session.created',session=dict(id='sess_fixture')))
        await self.s.on_upstream(dict(type='input_audio_buffer.committed',item_id='input_one'))
        await self.s.on_upstream(dict(type='conversation.item.input_audio_transcription.completed',
            item_id='input_one',transcript='PRIVATE history audio credentials transcript'))
        self.worker=asyncio.create_task(self.s.execute_tools()); self.s.tasks.append(self.worker)

    async def asyncTearDown(self):
        await self.s.close(); await self.sink.close()
        self.assertTrue(self.worker.done()); self.assertTrue(self.sink.task.done())
        self.directory.cleanup()

    async def records(self):
        await asyncio.wait_for(self.sink.queue.join(), 3)
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    async def wait_sent(self, count):
        async with asyncio.timeout(3):
            while len(self.upstream.sent)<count:
                self.upstream.changed.clear(); await self.upstream.changed.wait()

    async def wait_error(self, code):
        async with asyncio.timeout(3):
            while not any(e.get('error',{}).get('code')==code for e in self.browser.sent):
                self.browser.changed.clear(); await self.browser.changed.wait()

    async def proposal(self, call='call_switch', name='switch_script', arguments=None):
        await self.s.on_upstream(dict(type='response.function_call_arguments.done', call_id=call, name=name,
            arguments=json.dumps(arguments if arguments is not None else {'target_script':'Script_4'})))

    async def ack(self):
        await self.s.on_upstream(dict(type='session.updated',session=dict(id='sess_fixture')))

    async def finish(self):
        await self.s.close(); return await self.records()

    async def test_actual_result_ack_and_awaited_send_boundaries_and_exact_privacy(self):
        config=asyncio.create_task(self.s.update({'audio':{}})); self.s.tasks.append(config)
        await self.wait_sent(1)
        self.assertEqual(await self.records(), [])
        await self.ack(); await config
        first=(await self.records())[0]
        self.assertEqual(first['event'],'session_configuration_completed')
        self.assertEqual(first['update_kind'],'initial_session_config'); self.assertIsNone(first['call_id'])
        self.upstream.gate('conversation.item.create'); self.upstream.gate('response.create')
        await self.proposal(); await self.wait_sent(2)
        records=await self.records()
        self.assertEqual([r['event'] for r in records][-2:], ['tool_call_proposed','tool_execution_completed'])
        await self.ack()
        await asyncio.wait_for(self.upstream.entered['conversation.item.create'].wait(),2)
        self.assertEqual((await self.records())[-1]['event'], 'context_update_completed')
        self.upstream.gates['conversation.item.create'].set()
        await asyncio.wait_for(self.upstream.entered['response.create'].wait(),2)
        self.assertEqual((await self.records())[-1]['event'], 'tool_result_submitted')
        self.upstream.gates['response.create'].set(); await self.wait_sent(4)
        await self.proposal('call_skill','mario_skill', {'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_sent(5); await self.ack(); await self.wait_sent(7)
        records=await self.finish()
        events=[r['event'] for r in records]
        self.assertEqual(events, ['session_configuration_completed'] + [
            'tool_call_proposed','tool_execution_completed','context_update_completed',
            'tool_result_submitted','response_create_submitted']*2 + ['application_session_closed'])
        self.assertTrue(records[-1]['diagnostics_complete'])
        self.assertEqual([r['event_seq'] for r in records],list(range(1,len(records)+1)))
        self.assertEqual([r['mono_ms'] for r in records], sorted(r['mono_ms'] for r in records))
        allowed={'schema','event','event_seq','ts_utc','mono_ms','clock_domain','clock_origin',
            'identity_scope','session_id','input_id','call_id','tool_name','operation_state','script_after',
            'result_status','skill_result','update_kind','turn_id','generation_id','delivery_id',
            'speculative_release','trace_complete'}
        for record in records[:-1]: self.assertEqual(set(record),allowed)
        self.assertEqual(set(records[-1]),allowed | {'diagnostics_complete','diagnostics_dropped',
            'diagnostics_errors','diagnostics_error_codes','unsettled_calls'})
        for record in records[1:-1]:
            self.assertEqual(record['session_id'],'sess_fixture'); self.assertEqual(record['input_id'],'input_one')
            self.assertIn(record['call_id'],('call_switch','call_skill'))
        skill=[r for r in records if r['event']=='tool_execution_completed' and r['call_id']=='call_skill'][0]
        self.assertEqual(skill['result_status'],'skill')
        self.assertEqual(skill['skill_result'],dict(source='synthetic_fixture',synthetic=True,vehicle_id='DEMO_CAR',available=True,seats=4))
        self.assertNotIn('PRIVATE',self.path.read_text())
        self.assertNotIn('instructions',self.path.read_text()); self.assertNotIn('arguments',self.path.read_text())

    async def test_context_refusal_has_no_ack_or_success_submission(self):
        await self.proposal(); await self.wait_sent(1)
        await self.s.on_upstream(dict(type='error',error={'message':'PRIVATE refusal'}))
        await self.wait_error('application-operation-failed-or-unknown')
        records=await self.finish(); events=[r['event'] for r in records]
        self.assertIn('context_update_failed',events)
        self.assertNotIn('context_update_completed',events)
        self.assertNotIn('tool_result_submitted',events); self.assertNotIn('response_create_submitted',events)
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('PRIVATE', self.path.read_text())

    async def test_duplicate_does_not_reexecute_or_claim_complete(self):
        await self.proposal(); await self.wait_sent(1); await self.ack(); await self.wait_sent(3)
        await self.proposal()
        records=await self.finish()
        self.assertEqual(sum(r['event']=='tool_execution_completed' for r in records),1)
        self.assertEqual(len(self.upstream.sent),3)
        self.assertIn('tool_call_duplicate',[r['event'] for r in records])
        self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_guard_rejection_has_no_validated_status_or_result(self):
        await self.proposal('bad','switch_script',{'target_script':'PRIVATE not allowed'})
        await self.wait_sent(2)
        records=await self.finish()
        self.assertNotIn('tool_execution_completed',[r['event'] for r in records])
        self.assertIn('tool_execution_failed',[r['event'] for r in records])
        for record in records:
            self.assertIsNone(record['result_status']); self.assertIsNone(record['skill_result'])
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('PRIVATE', self.path.read_text())

    async def test_stale_after_execution_withholds_result_and_marks_incomplete(self):
        await self.proposal(); await self.wait_sent(1)
        await self.s.on_upstream(dict(type='input_audio_buffer.speech_started'))
        await self.ack(); await self.wait_error('stale-speech-withheld-business-not-rolled-back')
        records=await self.finish()
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('tool_result_submitted',[r['event'] for r in records])

    async def test_cancel_during_context_wait_flushes_once_and_joins_resources(self):
        await self.proposal(); await self.wait_sent(1)
        records=await self.finish(); await self.s.close()
        self.assertEqual(sum(r['event']=='application_session_closed' for r in records),1)
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertTrue(self.route.snapshot()['closed']); self.assertTrue(self.upstream.closed)

    async def test_unknown_returned_outcome_is_not_submitted_or_complete(self):
        async def broken(*args): raise OSError('PRIVATE integration details')
        self.route._skill_runner=broken
        await self.proposal(); await self.wait_sent(1); await self.ack(); await self.wait_sent(3)
        await self.proposal('call_skill','mario_skill',{'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_error('business-outcome-unknown-no-automatic-retry')
        records=await self.finish()
        returned=[r for r in records if r['call_id']=='call_skill' and r['event']=='tool_execution_completed'][0]
        self.assertEqual(returned['operation_state'],'outcome_unknown')
        self.assertEqual(returned['result_status'],'outcome_unknown')
        self.assertIsNone(returned['skill_result'])
        self.assertFalse(any(r['event']=='tool_result_submitted' and r['call_id']=='call_skill' for r in records))
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('PRIVATE',self.path.read_text())

    async def test_diagnostic_write_failure_does_not_break_game_session(self):
        from unittest.mock import patch
        with patch.object(self.sink,'_write_line',side_effect=OSError('PRIVATE file failure')):
            await self.proposal(); await self.wait_sent(1); await self.ack(); await self.wait_sent(3)
            await self.s.close()
        self.assertEqual([e['type'] for e in self.upstream.sent],
            ['session.update','conversation.item.create','response.create'])
        self.assertEqual(self.browser.sent[-1]['type'],'session.updated')
        self.assertFalse(self.observation.complete)
        self.assertEqual(self.route.snapshot()['current_script'],'Script_4')
        self.assertNotIn('PRIVATE',self.path.read_text())

    async def test_send_failure_records_no_unawaited_success_and_never_retries(self):
        from unittest.mock import patch
        original=self.upstream.send
        async def fail_output(raw):
            if json.loads(raw)['type']=='conversation.item.create': raise OSError('PRIVATE send failure')
            await original(raw)
        with patch.object(self.upstream,'send',side_effect=fail_output):
            await self.proposal(); await self.wait_sent(1); await self.ack()
            await self.wait_error('application-operation-failed-or-unknown')
            await self.proposal()
            records=await self.finish()
        self.assertFalse(any(r['event'] in ('tool_result_submitted','response_create_submitted') for r in records))
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(len(self.upstream.sent),1)

    async def test_conflicting_duplicate_marks_incomplete_without_payload(self):
        await self.proposal(); await self.wait_sent(1)
        with self.assertRaises(ApplicationError):
            await self.proposal(arguments={'target_script':'PRIVATE_CONFLICT'})
        records=await self.finish()
        self.assertIn('tool_call_conflict',[r['event'] for r in records])
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('PRIVATE',self.path.read_text())

    async def test_execution_timestamp_sample_precedes_result_parsing(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        original=module.result_fields
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=200_000_000) as clock:
            def parsed(result):
                clock.return_value=999_000_000
                return original(result)
            with patch.object(module,'result_fields',side_effect=parsed):
                await self.proposal(); await self.wait_sent(1)
                records=await self.records()
                completed=[r for r in records if r['event']=='tool_execution_completed'][0]
                self.assertEqual(completed['mono_ms'],200.0)


    async def test_run_cancellation_owns_and_joins_all_session_tasks(self):
        self.worker.cancel()
        await asyncio.gather(self.worker,return_exceptions=True)
        running=asyncio.create_task(self.s.run())
        await self.proposal(); await self.wait_sent(1)
        running.cancel()
        with self.assertRaises(asyncio.CancelledError): await running
        records=await self.records()
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(sum(r['event']=='application_session_closed' for r in records),1)
        self.assertTrue(all(t.done() for t in self.s.tasks))
        self.assertTrue(self.upstream.closed)


class DiagnosticServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_denied_exclusive_open_precedes_ledger_or_listener_side_effects(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            cfg=ApplicationConfig(upstream_url='ws://127.0.0.1:8780/v1/realtime',allowed_origins=('http://localhost:18781',),
                artifact_root=str(root),diagnostics_file=str(root/'diagnostics.jsonl'),mario_request_limit=1,
                mario_grant_id='fixture',mario_ledger_file=str(root/'ledger.json'),planner_binding_file='unused')
            with patch.object(module,'PlannerAllowance') as ledger, patch.object(module.websockets,'serve') as serve:
                app=ApplicationServer(cfg,session_factory=lambda *a:None)
                with patch('live.sophon_live.s1_diagnostics._open_private',side_effect=PermissionError('PRIVATE')):
                    with self.assertRaises(PermissionError): await app.run()
                ledger.assert_not_called(); serve.assert_not_called()
            self.assertEqual(list(root.iterdir()),[])

    async def test_disabled_default_never_acquires_writer_and_service_close_flushes_enabled(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        class Listener:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): pass
        async def expire(coro,*args):
            coro.close(); raise TimeoutError()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            base=dict(upstream_url='ws://127.0.0.1:8780/v1/realtime',allowed_origins=('http://localhost:18781',))
            with patch.object(module.websockets,'serve',return_value=Listener()), patch.object(module.asyncio,'wait_for',side_effect=expire):
                with patch.object(module.ApplicationDiagnostics,'open') as acquire:
                    await ApplicationServer(ApplicationConfig(**base)).run()
                    acquire.assert_not_called()
                cfg=ApplicationConfig(**base,artifact_root=str(root),diagnostics_file=str(root/'diagnostics.jsonl'))
                app=ApplicationServer(cfg); await app.run()
                self.assertTrue(app.diagnostics.task.done()); self.assertTrue(app.diagnostics.stream.closed)
                self.assertEqual((root/'diagnostics.jsonl').read_bytes(),b'')
