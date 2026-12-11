"""S1 application relay with synthetic memory/native boundaries only."""
import asyncio
import json
from pathlib import Path
import tempfile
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
        from live.sophon_live.s1_routes import RouteSession
        self.real=RouteSession('s1_b','sess_test')
        self.calls=[]; self.started=asyncio.Event(); self.release=asyncio.Event(); self.closed=False
    async def execute(self,*args,**kwargs):
        self.calls.append((args,kwargs)); self.started.set(); await self.release.wait()
        return await self.real.execute(*args,**kwargs)
    async def close(self):
        self.closed=True; await self.real.close()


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
            self.assertEqual(len(json.loads((root/'allowance.json').read_text(encoding="utf-8"))['attempts']),1)


class SessionTests(unittest.IsolatedAsyncioTestCase):
    ui_mode = 'debug'

    async def asyncSetUp(self):
        self.browser,self.upstream,self.route=Peer(),Peer(),FakeRoute()
        self.s=S1ApplicationSession(self.browser,self.upstream,'s1_b',lambda *a:self.route, ui_mode=self.ui_mode)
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

    async def test_result_then_standard_continuation_without_context_update(self):
        await self.call(); self.route.release.set(); await self.wait_sent(2)
        output=self.upstream.sent[0]
        self.assertEqual((output['type'],output['item']['call_id']),('conversation.item.create','call_one'))
        self.assertEqual(json.loads(output['item']['output'])['context']['revision'],1)
        self.assertEqual(self.upstream.sent[1],dict(type='response.create'))
        await self.s.on_upstream(dict(type='conversation.item.created',item=output['item']))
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

    async def test_native_result_rejection_never_reposts(self):
        await self.call(); self.route.release.set(); await self.wait_sent(2)
        await self.s.on_upstream(dict(type='error',error=dict(code='refused',message='SYNTHETIC private')))
        await self.wait_error('application-operation-failed-or-unknown')
        self.assertEqual(len(self.upstream.sent),2)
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

    async def test_invalid_route_result_is_withheld_even_without_diagnostics(self):
        from dataclasses import replace
        from unittest.mock import patch
        original=self.route.execute
        async def invalid(*args,**kwargs):
            result=await original(*args,**kwargs)
            return replace(result,revision=True)
        with patch.object(self.route,'execute',side_effect=invalid):
            await self.call(); self.route.release.set()
            await self.wait_error('application-operation-failed-or-unknown')
        self.assertEqual(self.upstream.sent,[])
        self.assertIn('call_one',self.s.submitted)


class LoopbackApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self,route,diagnostics=False,ui_mode='debug'):
        from unittest.mock import patch
        import websockets
        from live.sophon_live import s1_application as module
        from live.sophon_live.s1_routes import RouteSession
        native_inputs=[]; planner_steps=[]; state_results=[]; sessions=[]; policies=[]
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
            greeted=False; rounds=0; pending=None
            async for raw in ws:
                ev=json.loads(raw); native_inputs.append(ev)
                if ev['type']=='session.update':
                    policy={k:ev['session'][k] for k in ('instructions','tools','tool_choice')}
                    if policies and policy != policies[0]:
                        await ws.send(json.dumps(dict(type='error',error={'code':'context_locked'})))
                        continue
                    policies.append(policy)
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
                    state_results.append(json.loads(ev['item']['output'])); pending=ev['item']
                elif ev['type']=='response.create':
                    await ws.send(json.dumps(dict(type='conversation.item.created',item=pending)))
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
                    settings=dict(upstream_url=f'ws://127.0.0.1:{port}/v1/realtime',allowed_origins=('http://localhost:18781',), ui_mode=ui_mode)
                    if route=='s1_a':
                        settings.update(mario_request_limit=3,mario_grant_id='synthetic-loopback-only',
                            planner_binding_file=str(root/'unused.json'),mario_ledger_file=str(root/'ledger.json'),artifact_root=str(root))
                    if diagnostics:
                        settings.update(artifact_root=str(root),diagnostics_file=str(root/'observations.jsonl'))
                    app=ApplicationServer(ApplicationConfig(**settings),session_factory=factory)
                    if diagnostics:
                        from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
                        app.diagnostics=await ApplicationDiagnostics.open(str(root),str(root/'observations.jsonl'))
                        if route=='s1_a': app.allowance=PlannerAllowance(app.config)
                    try:
                        async with websockets.serve(app.handler,'127.0.0.1',0,process_request=app.process_request) as relay:
                            relay_port=relay.sockets[0].getsockname()[1]
                            async with websockets.connect(f'ws://127.0.0.1:{relay_port}/v1/realtime?route={route}',origin='http://localhost:18781',proxy=None) as browser:
                                await browser.send(json.dumps(dict(type='session.update',session=dict(audio={}))))
                                async with asyncio.timeout(5):
                                    async for raw in browser:
                                        ev=json.loads(raw)
                                        self.assertNotEqual(ev['type'],'error',ev)
                                        if ev['type'] in ('session.created','session.updated'):
                                            self.assertEqual(ev['session']['ui_mode'],ui_mode)
                                            self.assertIs(ev['session']['ui_asr_enabled'],ui_mode=='debug')
                                        if ev['type']=='response.done': break
                    finally:
                        if app.diagnostics is not None: await app.diagnostics.close()
                        if app.allowance is not None: app.allowance.close()
                    if diagnostics:
                        records=[json.loads(line) for line in (root/'observations.jsonl').read_text(encoding="utf-8").splitlines()]
                        self.assertTrue(records[-1]['diagnostics_complete'])
                        self.assertEqual(records[-1]['event'],'application_session_closed')
                        self.assertEqual(sum(r['event']=='tool_execution_completed' for r in records),1 if route=='s1_a' else 2)
                        self.assertEqual(sum(r['event']=='response_create_submitted' for r in records),1 if route=='s1_a' else 2)
                        self.assertEqual(sum(r['event']=='tool_result_accepted' for r in records),1 if route=='s1_a' else 2)
                        if route=='s1_a':
                            for record in records:
                                if record['event'] in ('tool_execution_completed','tool_result_submitted',
                                        'response_create_submitted','tool_result_accepted'):
                                    self.assertEqual(record['context_revision'],2)
                                    self.assertEqual(record['result_status'],'final')
                                    self.assertEqual(record['skill_result']['seats'],4)
                                    self.assertIs(record['skill_result']['available'],True)
                        self.assertTrue(app.diagnostics.stream.closed)
        self.assertEqual(len(policies),1)
        self.assertTrue(sessions[0].snapshot()['closed'])
        self.assertEqual(len(planner_steps),3 if route=='s1_a' else 0)
        self.assertEqual(len(state_results),1 if route=='s1_a' else 2)
        self.assertEqual(sessions[0].snapshot()['current_script'],'Script_4')
        self.assertEqual(sessions[0].snapshot()['revision'],2)
        self.assertEqual(sum(e['type']=='response.create' for e in native_inputs),1 if route=='s1_a' else 2)

    async def test_release_route_b_preserves_tools_results_and_diagnostics(self):
        await self.exercise('s1_b',diagnostics=True,ui_mode='release')

    async def test_release_route_a_preserves_tools_results_and_diagnostics(self):
        await self.exercise('s1_a',diagnostics=True,ui_mode='release')

    async def test_actual_route_b_through_real_loopback_relay(self):
        await self.exercise('s1_b')

    async def test_opt_in_actual_route_b_evidence_through_real_loopback_relay(self):
        await self.exercise('s1_b',diagnostics=True)

    async def test_actual_route_a_with_fake_planner_through_real_loopback_relay(self):
        await self.exercise('s1_a',diagnostics=True)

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
                binding.write_text(json.dumps(dict(role='mario-planner',base_url=f'http://127.0.0.1:{port}/v1',model_id='synthetic-model')), encoding="utf-8")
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
                allowed_origins=['http://localhost:18781'], artifact_root=str(root))), encoding="utf-8")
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
        self.settled=asyncio.Event()
        submit=self.s.submit_result
        async def tracked(*args,**kwargs):
            await submit(*args,**kwargs)
            self.settled.set()
        self.s.submit_result=tracked
        self.worker=asyncio.create_task(self.s.execute_tools()); self.s.tasks.append(self.worker)

    async def asyncTearDown(self):
        await self.s.close(); await self.sink.close()
        self.assertTrue(self.worker.done()); self.assertTrue(self.sink.task.done())
        self.directory.cleanup()

    async def records(self):
        await asyncio.wait_for(self.sink.queue.join(), 3)
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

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

    async def receipt(self, *, call=None, output=None, kind='conversation.item.created'):
        item=next(e['item'] for e in reversed(self.upstream.sent) if e['type']=='conversation.item.create').copy()
        if call is not None: item['call_id']=call
        if output is not None: item['output']=output
        await self.s.on_upstream(dict(type=kind,item=item))

    async def settle(self):
        async with asyncio.timeout(2): await self.settled.wait()

    async def test_script_guard_wire_recovery_then_real_switch_and_skill(self):
        before = self.route.snapshot()
        policy, tools = self.route.instructions, self.route.tools
        await self.proposal('bad_skill', 'mario_skill', {'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_sent(2)
        rejected = json.loads(self.upstream.sent[0]['item']['output'])
        self.assertEqual(rejected, {'schema':'sophon.s1.result.v1', 'status':'rejected',
            'error':'unauthorized_skill', 'recovery':{'current_script':'Script_1','required_script':'Script_4',
                'next_action':{'name':'switch_script','arguments':{'target_script':'Script_4'}}}})
        self.assertEqual(self.route.snapshot(), before)
        immediate = [r for r in await self.records() if r['event']=='session_failure']
        self.assertEqual([r['failure_category'] for r in immediate], ['script_guard_rejected'])
        await self.receipt(); await self.settle(); self.settled.clear()
        next_action = rejected['recovery']['next_action']
        await self.proposal('switch', next_action['name'], next_action['arguments'])
        await self.wait_sent(4); await self.receipt(); await self.settle(); self.settled.clear()
        await self.proposal('skill','mario_skill',{'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_sent(6); await self.receipt(); await self.settle()
        self.assertEqual(self.route.snapshot()['skills'], 1)
        self.assertEqual(self.route.snapshot()['operations'], 2)
        self.assertEqual(self.route.instructions, policy); self.assertEqual(self.route.tools, tools)
        self.assertEqual([e['type'] for e in self.upstream.sent], ['conversation.item.create','response.create']*3)
        records = await self.finish()
        self.assertEqual(records[-1]['failure_category'], 'script_guard_rejected')
        self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_gateway_readiness_failure_is_immediate_and_redacted(self):
        for code in ('asr_readiness_timeout','input_endpoint_timeout'):
            await self.s.on_upstream({'type':'error','error':{'code':code,'message':'PRIVATE transcript url'}})
        records = await self.records()
        self.assertEqual([r['failure_category'] for r in records if r['event']=='session_failure'], ['asr_readiness_timeout'])
        self.assertNotIn('PRIVATE', self.path.read_text(encoding="utf-8"))
        records = await self.finish()
        self.assertEqual(records[-1]['failure_category'], 'asr_readiness_timeout')

    async def test_normal_browser_eof_remains_complete(self):
        self.worker.cancel(); await asyncio.gather(self.worker, return_exceptions=True)
        self.browser.q.put_nowait(None)
        await asyncio.wait_for(self.s.run(), 2)
        records = await self.records()
        self.assertTrue(records[-1]['diagnostics_complete'])
        self.assertIsNone(records[-1]['failure_category'])

    async def test_upstream_clean_eof_is_immediate_failure_not_normal_browser_stop(self):
        self.worker.cancel(); await asyncio.gather(self.worker, return_exceptions=True)
        self.upstream.q.put_nowait(None)
        await asyncio.wait_for(self.s.run(), 2)
        records = await self.records()
        self.assertEqual([r['failure_category'] for r in records if r['event']=='session_failure'], ['upstream_closed'])
        self.assertEqual(records[-1]['failure_category'], 'upstream_closed')
        self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_session_deadline_has_specific_failure_category(self):
        self.worker.cancel(); await asyncio.gather(self.worker, return_exceptions=True)
        self.s.timeout_s = .02
        with self.assertRaises(TimeoutError): await self.s.run()
        records = await self.records()
        self.assertEqual(records[-1]['failure_category'], 'session_timeout')

    async def test_client_abnormal_receive_is_not_upstream_failure(self):
        import websockets
        async def broken():
            raise websockets.ConnectionClosed(None, None)
            yield
        class BrokenPeer(Peer):
            def __aiter__(self): return broken()
        self.s.browser = BrokenPeer()
        self.worker.cancel(); await asyncio.gather(self.worker, return_exceptions=True)
        with self.assertRaises(websockets.ConnectionClosed): await self.s.run()
        records = await self.records()
        self.assertEqual(records[-1]['failure_category'], 'client_disconnected')
        self.assertEqual(sum(r['event']=='session_failure' for r in records), 1)

    async def test_upstream_abnormal_receive_preserves_error_and_upstream_owner(self):
        import websockets
        async def broken():
            raise websockets.ConnectionClosed(None, None)
            yield
        class BrokenPeer(Peer):
            def __aiter__(self): return broken()
        self.s.upstream = BrokenPeer()
        self.worker.cancel(); await asyncio.gather(self.worker, return_exceptions=True)
        with self.assertRaises(websockets.ConnectionClosed): await self.s.run()
        records = await self.records()
        self.assertEqual(records[-1]['failure_category'], 'upstream_closed')
        self.assertEqual(sum(r['event']=='session_failure' for r in records), 1)

    async def test_browser_send_disconnect_is_not_mislabelled_upstream_eof(self):
        import websockets
        from unittest.mock import patch
        with patch.object(self.browser, 'send', side_effect=websockets.ConnectionClosed(None, None)):
            with self.assertRaises(websockets.ConnectionClosed):
                await self.s.on_upstream({'type':'response.done'})
        records = await self.finish()
        self.assertEqual(records[-1]['failure_category'], 'client_disconnected')

    async def test_upstream_send_disconnect_is_owned_by_upstream(self):
        import websockets
        from unittest.mock import patch
        with patch.object(self.upstream, 'send', side_effect=websockets.ConnectionClosed(None, None)):
            with self.assertRaises(websockets.ConnectionClosed): await self.s.update({})
        records = await self.finish()
        self.assertEqual(records[-1]['failure_category'], 'upstream_closed')
        self.assertEqual(sum(r['event']=='session_failure' for r in records), 1)

    async def test_unknown_upstream_error_maps_to_fixed_rejection_category(self):
        self.browser.sent.clear()  # prior transcript forwarding is not error disclosure
        await self.s.on_upstream({'type':'error', 'error':{'code':{'PRIVATE':'url'},'message':'PRIVATE'}})
        records = await self.finish()
        self.assertEqual(records[-1]['failure_category'], 'upstream_rejected')
        self.assertNotIn('PRIVATE', self.path.read_text(encoding="utf-8"))
        self.assertNotIn('PRIVATE', json.dumps(self.browser.sent))

    async def test_endpoint_timeout_is_distinct_from_post_endpoint_readiness(self):
        await self.s.on_upstream({'type':'error','error':{'code':'input_endpoint_timeout'}})
        records = await self.finish()
        self.assertEqual(records[0]['failure_category'], 'input_endpoint_timeout')
        self.assertEqual(records[-1]['failure_category'], 'input_endpoint_timeout')

    async def test_missing_receipt_times_out_unsettled_no_repost(self):
        self.s.result_receipt_timeout_s=.02
        await self.proposal(); await self.wait_sent(2)
        await self.wait_error('application-operation-failed-or-unknown')
        await self.proposal()
        records=await self.finish()
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(records[-1]['unsettled_calls'],1)
        self.assertNotIn('tool_result_accepted',[r['event'] for r in records])
        self.assertEqual([e['type'] for e in self.upstream.sent],['conversation.item.create','response.create'])

    async def test_result_receipt_and_awaited_boundaries_exact_v3_privacy(self):
        config=asyncio.create_task(self.s.update({'audio':{}})); self.s.tasks.append(config)
        await self.wait_sent(1); self.assertEqual(await self.records(),[])
        await self.ack(); await config
        self.upstream.gate('conversation.item.create'); self.upstream.gate('response.create')
        await self.proposal()
        await asyncio.wait_for(self.upstream.entered['conversation.item.create'].wait(),2)
        self.assertEqual([r['event'] for r in await self.records()][-2:],
                         ['tool_call_proposed','tool_execution_completed'])
        self.upstream.gates['conversation.item.create'].set()
        await asyncio.wait_for(self.upstream.entered['response.create'].wait(),2)
        self.assertEqual((await self.records())[-1]['event'],'tool_result_submitted')
        self.assertIn('call_switch',self.observation.unsettled)
        await self.receipt()
        self.assertEqual((await self.records())[-1]['event'],'tool_result_accepted')
        self.assertIn('call_switch',self.observation.unsettled)
        self.upstream.gates['response.create'].set(); await self.settle()
        self.settled.clear()
        await self.proposal('call_skill','mario_skill',{'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_sent(5); await self.receipt(); await self.settle()
        records=await self.finish()
        self.assertEqual([r['event'] for r in records],['session_configuration_completed',
            'tool_call_proposed','tool_execution_completed','tool_result_submitted','tool_result_accepted',
            'response_create_submitted','tool_call_proposed','tool_execution_completed','tool_result_submitted',
            'response_create_submitted','tool_result_accepted','application_session_closed'])
        self.assertTrue(records[-1]['diagnostics_complete'])
        allowed={'schema','event','event_seq','ts_utc','mono_ms','clock_domain','clock_origin',
            'identity_scope','session_id','input_id','call_id','tool_name','operation_state','script_after',
            'result_status','skill_result','update_kind','turn_id','generation_id','delivery_id',
            'speculative_release','trace_complete','context_delivery','context_revision','failure_category'}
        for record in records[:-1]: self.assertEqual(set(record),allowed)
        self.assertEqual(set(records[-1]),allowed|{'diagnostics_complete','diagnostics_dropped',
            'diagnostics_errors','diagnostics_error_codes','unsettled_calls'})
        for record in records:
            self.assertEqual(record['schema'],'sophon.s1.application-observation.v3')
            if record['event'] in ('session_configuration_completed','application_session_closed','tool_call_proposed'):
                self.assertIsNone(record['context_delivery']); self.assertIsNone(record['context_revision'])
            else:
                self.assertEqual(record['context_delivery'],'function_call_output')
                self.assertEqual(record['context_revision'],1 if record['call_id']=='call_switch' else 2)
        skill=next(r for r in records if r['event']=='tool_result_accepted' and r['call_id']=='call_skill')
        self.assertEqual(skill['skill_result'],dict(source='synthetic_fixture',synthetic=True,
            vehicle_id='DEMO_CAR',available=True,seats=4))
        self.assertEqual([r['event_seq'] for r in records],list(range(1,len(records)+1)))
        self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))
        self.assertNotIn('instructions',self.path.read_text(encoding="utf-8")); self.assertNotIn('arguments',self.path.read_text(encoding="utf-8"))

    async def test_wrong_output_unknown_and_duplicate_receipts_cannot_complete(self):
        await self.proposal(); await self.wait_sent(2)
        await self.receipt(output='PRIVATE wrong output'); await self.receipt(call='unknown')
        await self.wait_error('application-operation-failed-or-unknown'); await self.receipt()
        records=await self.finish()
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertNotIn('tool_result_accepted',[r['event'] for r in records])
        self.assertEqual(len(self.upstream.sent),2); self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_duplicate_accepted_receipt_marks_incomplete_without_second_acceptance(self):
        await self.proposal(); await self.wait_sent(2); await self.receipt(); await self.settle()
        await self.receipt()
        records=await self.finish()
        self.assertEqual(sum(r['event']=='tool_result_accepted' for r in records),1)
        self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_added_and_done_are_not_the_created_acceptance(self):
        await self.proposal(); await self.wait_sent(2)
        await self.receipt(kind='conversation.item.added'); await self.receipt(kind='conversation.item.done')
        self.assertIn('call_switch',self.observation.unsettled)
        self.assertNotIn('tool_result_accepted',[r['event'] for r in await self.records()])
        await self.receipt(); await self.settle()
        self.assertTrue((await self.finish())[-1]['diagnostics_complete'])

    async def test_receipt_during_response_send_samples_at_receipt(self):
        from unittest.mock import patch
        self.upstream.gate('response.create')
        await self.proposal(); await asyncio.wait_for(self.upstream.entered['response.create'].wait(),2)
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=123_456_789):
            await self.receipt()
        accepted=next(r for r in await self.records() if r['event']=='tool_result_accepted')
        self.assertEqual(accepted['mono_ms'],123.457)
        self.assertIn('call_switch',self.observation.unsettled)
        self.upstream.gates['response.create'].set(); await self.settle()
        self.assertTrue((await self.finish())[-1]['diagnostics_complete'])

    async def test_receipt_inside_output_write_is_reserved_and_deferred_not_lost(self):
        from unittest.mock import patch
        original=self.upstream.send
        async def receipt_inside(raw):
            await original(raw)
            event=json.loads(raw)
            if event['type']=='conversation.item.create':
                self.assertIn('call_switch',self.s.pending_results)
                await self.s.on_upstream(dict(type='conversation.item.created',item=event['item']))
                self.assertNotIn('tool_result_accepted',[r['event'] for r in await self.records()])
        with patch.object(self.upstream,'send',side_effect=receipt_inside):
            await self.proposal(); await self.settle()
        names=[r['event'] for r in await self.finish()]
        self.assertLess(names.index('tool_result_submitted'),names.index('tool_result_accepted'))
        self.assertTrue(self.observation.complete)

    async def test_initial_config_refusal_is_not_faked(self):
        task=asyncio.create_task(self.s.update({'audio':{}})); self.s.tasks.append(task)
        await self.wait_sent(1)
        await self.s.on_upstream(dict(type='error',error={'message':'PRIVATE refusal'}))
        with self.assertRaises(ApplicationError): await task
        records=await self.finish()
        self.assertIn('session_configuration_failed',[r['event'] for r in records])
        self.assertNotIn('session_configuration_completed',[r['event'] for r in records])
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertFalse(self.s.configured)

    async def test_repeated_browser_config_uses_detached_frozen_policy(self):
        instructions,tools=self.route.instructions,self.route.tools
        await self.proposal(); await self.wait_sent(2); await self.receipt(); await self.settle()
        self.s.session._instructions='PRIVATE mutated owner value'
        self.s.session._tools_json=json.dumps([{'name':'PRIVATE changed tool'}])
        self.browser.q.put_nowait(dict(type='session.update',session=dict(instructions='PRIVATE browser',
            tools=[{'name':'PRIVATE'}],tool_choice='none',audio={},output_modalities=['audio'])))
        self.browser.q.put_nowait(None)
        task=asyncio.create_task(self.s.from_browser()); self.s.tasks.append(task)
        await self.wait_sent(3)
        config=self.upstream.sent[-1]['session']
        self.assertEqual(config['instructions'],instructions); self.assertEqual(config['tools'],tools)
        self.assertEqual(config['tool_choice'],'auto')
        await self.ack(); await task
        self.assertNotIn('Active context:',config['instructions'])
        self.assertTrue((await self.finish())[-1]['diagnostics_complete'])

    async def test_stale_during_output_send_withholds_continuation(self):
        self.upstream.gate('conversation.item.create')
        await self.proposal(); await asyncio.wait_for(self.upstream.entered['conversation.item.create'].wait(),2)
        await self.s.on_upstream(dict(type='input_audio_buffer.speech_started'))
        self.upstream.gates['conversation.item.create'].set()
        await self.wait_error('application-operation-failed-or-unknown')
        self.assertEqual([e['type'] for e in self.upstream.sent],['conversation.item.create'])
        self.assertFalse((await self.finish())[-1]['diagnostics_complete'])

    async def test_cancel_fences_late_receipt(self):
        await self.proposal(); await self.wait_sent(2)
        self.browser.q.put_nowait(dict(type='response.cancel')); self.browser.q.put_nowait(None)
        await self.s.from_browser(); await self.receipt()
        await self.wait_error('application-operation-failed-or-unknown')
        records=await self.finish()
        self.assertNotIn('tool_result_accepted',[r['event'] for r in records])
        self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_duplicate_proposal_and_conflict_do_not_reexecute(self):
        await self.proposal(); await self.wait_sent(2); await self.receipt(); await self.settle()
        await self.proposal()
        with self.assertRaises(ApplicationError): await self.proposal(arguments={'target_script':'PRIVATE conflict'})
        records=await self.finish()
        self.assertEqual(sum(r['event']=='tool_execution_completed' for r in records),1)
        self.assertEqual(len(self.upstream.sent),2); self.assertFalse(records[-1]['diagnostics_complete'])

    async def test_guard_rejection_has_no_validated_status_result_or_context(self):
        await self.proposal('bad','switch_script',{'target_script':'PRIVATE not allowed'})
        await self.wait_sent(2); await self.receipt(); await self.settle()
        records=await self.finish()
        self.assertNotIn('tool_execution_completed',[r['event'] for r in records])
        for record in records:
            self.assertIsNone(record['result_status']); self.assertIsNone(record['skill_result'])
            self.assertIsNone(record['context_revision']); self.assertIsNone(record['context_delivery'])
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_unknown_returned_outcome_not_submitted_or_complete(self):
        async def broken(*args): raise OSError('PRIVATE integration details')
        self.route._skill_runner=broken
        await self.proposal(); await self.wait_sent(2); await self.receipt(); await self.settle()
        await self.proposal('call_skill','mario_skill',{'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.wait_error('business-outcome-unknown-no-automatic-retry')
        records=await self.finish()
        returned=next(r for r in records if r['event']=='tool_execution_completed' and r['call_id']=='call_skill')
        self.assertEqual(returned['operation_state'],'outcome_unknown')
        self.assertEqual(returned['context_revision'],1)
        self.assertFalse(any(r['event']=='tool_result_submitted' and r['call_id']=='call_skill' for r in records))
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_send_failure_no_unawaited_success_and_no_retry(self):
        from unittest.mock import patch
        original=self.upstream.send
        async def fail_output(raw):
            if json.loads(raw)['type']=='conversation.item.create': raise OSError('PRIVATE send failure')
            await original(raw)
        with patch.object(self.upstream,'send',side_effect=fail_output):
            await self.proposal(); await self.wait_error('application-operation-failed-or-unknown')
            await self.proposal()
        records=await self.finish()
        self.assertFalse(any(r['event'] in ('tool_result_submitted','response_create_submitted','tool_result_accepted') for r in records))
        self.assertEqual(self.upstream.sent,[]); self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(self.s.pending_results,{})

    async def test_continuation_failure_after_acceptance_stays_unsettled(self):
        from unittest.mock import patch
        original=self.upstream.send
        async def fail_continuation(raw):
            if json.loads(raw)['type']=='response.create':
                await self.receipt(); raise OSError('PRIVATE ambiguous continuation')
            await original(raw)
        with patch.object(self.upstream,'send',side_effect=fail_continuation):
            await self.proposal(); await self.wait_error('application-operation-failed-or-unknown')
        records=await self.finish(); names=[r['event'] for r in records]
        self.assertIn('tool_result_accepted',names); self.assertNotIn('response_create_submitted',names)
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertEqual(records[-1]['unsettled_calls'],1)

    async def test_diagnostic_write_failure_does_not_break_result_delivery(self):
        from unittest.mock import patch
        with patch.object(self.sink,'_write_line',side_effect=OSError('PRIVATE file failure')):
            await self.proposal(); await self.wait_sent(2); await self.receipt(); await self.settle()
            await self.s.close()
        self.assertEqual([e['type'] for e in self.upstream.sent],['conversation.item.create','response.create'])
        self.assertFalse(self.observation.complete); self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_execution_timestamp_sample_precedes_result_parsing(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        original=module.result_fields
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=200_000_000) as clock:
            def parsed(result):
                clock.return_value=999_000_000
                return original(result)
            with patch.object(module,'result_fields',side_effect=parsed):
                await self.proposal(); await self.wait_sent(2)
                completed=next(r for r in await self.records() if r['event']=='tool_execution_completed')
                self.assertEqual(completed['mono_ms'],200.0)

    async def test_run_cancellation_joins_receipt_wait_and_resources_once(self):
        self.worker.cancel(); await asyncio.gather(self.worker,return_exceptions=True)
        running=asyncio.create_task(self.s.run())
        await self.proposal(); await self.wait_sent(2)
        running.cancel()
        with self.assertRaises(asyncio.CancelledError): await running
        records=await self.records()
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(records[-1]['failure_category'], 'cancelled')
        self.assertEqual(sum(r['event']=='session_failure' for r in records),1)
        self.assertEqual(sum(r['event']=='application_session_closed' for r in records),1)
        self.assertTrue(all(t.done() for t in self.s.tasks)); self.assertTrue(self.upstream.closed)
        self.assertEqual(self.s.pending_results,{})

    async def test_ambiguous_output_write_with_early_receipt_never_claims_acceptance(self):
        from unittest.mock import patch
        original=self.upstream.send
        async def ambiguous(raw):
            await original(raw)
            event=json.loads(raw)
            if event['type']=='conversation.item.create':
                await self.s.on_upstream(dict(type='conversation.item.created',item=event['item']))
                raise OSError('PRIVATE uncertain write')
        with patch.object(self.upstream,'send',side_effect=ambiguous):
            await self.proposal(); await self.wait_error('application-operation-failed-or-unknown')
            await self.proposal()
        records=await self.finish(); names=[r['event'] for r in records]
        self.assertNotIn('tool_result_submitted',names); self.assertNotIn('tool_result_accepted',names)
        self.assertNotIn('response_create_submitted',names)
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertEqual(len(self.upstream.sent),1)

    async def test_new_input_fences_pending_receipt_without_continuation_repost(self):
        await self.proposal(); await self.wait_sent(2)
        await self.s.on_upstream(dict(type='input_audio_buffer.committed',item_id='input_new'))
        await self.receipt(); await self.wait_error('application-operation-failed-or-unknown')
        records=await self.finish()
        self.assertNotIn('tool_result_accepted',[r['event'] for r in records])
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertEqual(len(self.upstream.sent),2)

    async def test_truncate_fences_output_pending_at_write(self):
        self.upstream.gate('conversation.item.create')
        await self.proposal(); await asyncio.wait_for(self.upstream.entered['conversation.item.create'].wait(),2)
        self.browser.q.put_nowait(dict(type='conversation.item.truncate',item_id='synthetic_item',audio_end_ms=0))
        self.browser.q.put_nowait(None); await self.s.from_browser()
        self.upstream.gates['conversation.item.create'].set()
        await self.wait_error('application-operation-failed-or-unknown')
        self.assertNotIn('response.create',[e['type'] for e in self.upstream.sent])
        self.assertFalse((await self.finish())[-1]['diagnostics_complete'])

    async def test_continuation_write_timeout_after_receipt_stays_unsettled(self):
        self.s.result_receipt_timeout_s=.1
        self.upstream.gate('response.create')
        await self.proposal(); await asyncio.wait_for(self.upstream.entered['response.create'].wait(),2)
        await self.receipt(); await self.wait_error('application-operation-failed-or-unknown')
        records=await self.finish(); names=[r['event'] for r in records]
        self.assertIn('tool_result_accepted',names); self.assertNotIn('response_create_submitted',names)
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertEqual(records[-1]['unsettled_calls'],1)
        self.assertEqual(self.s.pending_results,{})

    async def test_disconnect_joins_pending_receipt_without_success(self):
        self.worker.cancel(); await asyncio.gather(self.worker,return_exceptions=True)
        running=asyncio.create_task(self.s.run()); await self.proposal(); await self.wait_sent(2)
        self.upstream.q.put_nowait(None)
        await asyncio.wait_for(running,2)
        records=await self.records()
        self.assertFalse(records[-1]['diagnostics_complete']); self.assertTrue(self.upstream.closed)
        self.assertEqual(self.s.pending_results,{})
        self.assertTrue(all(task.done() for task in self.s.tasks))

    async def test_next_proposal_can_arrive_but_execution_waits_for_prior_acceptance(self):
        await self.proposal(); await self.wait_sent(2)
        await self.proposal('call_skill','mario_skill',{'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
        await self.records()
        self.assertEqual(self.route.snapshot()['operations'],1)
        await self.receipt(); await self.wait_sent(4)
        self.settled.clear()
        await self.receipt(); await self.settle()
        results=[json.loads(e['item']['output']) for e in self.upstream.sent if e['type']=='conversation.item.create']
        self.assertEqual([value['context']['revision'] for value in results],[1,2])
        self.assertTrue((await self.finish())[-1]['diagnostics_complete'])


class DiagnosticServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_exhausted_reservation_keeps_closed_budget_category_without_post(self):
        from live.sophon_live.s1_application import _BudgetedPlanner
        from live.sophon_live.s1_core import S1Error
        class Allowance:
            remaining=1
            async def reserve(self): raise ApplicationError('mario-interactive-allowance-exhausted')
        class Client:
            opened=False
            async def open(self): self.opened=True
            async def complete(self, *args): raise AssertionError('exhausted allowance cannot POST')
        client=Client(); planner=_BudgetedPlanner(client, Allowance())
        with self.assertRaises(S1Error) as caught: await planner('SYNTHETIC')
        self.assertEqual(caught.exception.code, 'planner_budget')
        self.assertIsNone(caught.exception.__context__)
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(client.opened); self.assertEqual(planner.used, 0)
        self.assertEqual(S1ApplicationSession.result_failure(caught.exception.code).value, 'allowance_exhausted')

    async def test_admission_denials_have_fixed_metadata_without_observer_quota(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
        class Connection:
            def respond(self, status, message):
                return SimpleNamespace(status_code=status, body=message, headers={})
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); path=root/'evidence.jsonl'
            app=ApplicationServer(ApplicationConfig(upstream_url='ws://127.0.0.1:8780/v1/realtime',
                allowed_origins=('http://localhost:18781',)), session_factory=lambda *a:None)
            app.diagnostics=await ApplicationDiagnostics.open(str(root),str(path))
            try:
                with patch.object(module, 'API_KEYS', set()):
                    for route in ('s1_a','s1_b'):
                        if route=='s1_b': app.accepted_sessions=app.config.session_limit
                        request=SimpleNamespace(path='/v1/realtime?route='+route, headers={'Upgrade':'websocket'})
                        response=app.process_request(Connection(), request)
                        self.assertEqual(response.status_code, 403)
                        self.assertEqual(response.headers['X-Sophon-Failure-Category'], 'allowance_exhausted')
                self.assertEqual(app.diagnostics.sessions, 0)
                self.assertEqual(path.read_bytes(), b'')
            finally: await app.diagnostics.close()

    async def test_upstream_handshake_denial_never_fabricates_session_or_consumes_observer(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from websockets.datastructures import Headers
        from websockets.exceptions import InvalidStatus
        from websockets.http11 import Response
        from live.sophon_live import s1_application as module
        from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
        class Denied:
            async def __aenter__(self):
                raise InvalidStatus(Response(403, 'Forbidden', Headers(), b'PRIVATE upstream denial'))
            async def __aexit__(self, *args): pass
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); path=root/'evidence.jsonl'
            app=ApplicationServer(ApplicationConfig(upstream_url='ws://127.0.0.1:8780/v1/realtime',
                allowed_origins=('http://localhost:18781',)))
            app.diagnostics=await ApplicationDiagnostics.open(str(root),str(path))
            browser=Peer(); browser.request=SimpleNamespace(path='/v1/realtime?route=s1_b', headers={})
            try:
                with patch.object(module.websockets, 'connect', return_value=Denied()):
                    await app.handler(browser)
                self.assertEqual(app.diagnostics.sessions, 0)
                self.assertEqual(path.read_bytes(), b'')
                self.assertEqual(browser.sent[-1]['error']['failure_category'], 'upstream_rejected')
                self.assertNotIn('PRIVATE', json.dumps(browser.sent))
                self.assertTrue(browser.closed)
                self.assertEqual(app.active, 0)
                self.assertEqual(app.accepted_sessions, 1)  # existing admission counter unchanged
            finally: await app.diagnostics.close()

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


class PresentationConfigTests(unittest.TestCase):
    config = ConfigTests.config

    def test_ui_mode_config_defaults_and_strict_rejection_before_ledger(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        self.assertEqual(self.config().ui_mode, 'debug')
        for mode in ('debug', 'release'):
            self.assertEqual(self.config(ui_mode=mode).ui_mode, mode)
        for mode in (None, '', 'Release', 0, False, [], {}):
            with self.subTest(mode=mode), patch.object(module, 'PlannerAllowance') as ledger:
                with self.assertRaisesRegex(ApplicationError, '^ui-mode-rejected$'):
                    ApplicationServer(self.config(ui_mode=mode))
                ledger.assert_not_called()

    def test_config_file_and_cli_mode_override(self):
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve()/'application.json'
            path.write_text(json.dumps(dict(upstream_url='ws://127.0.0.1:8780/v1/realtime',
                allowed_origins=['http://localhost:18781'], ui_mode='release')), encoding="utf-8")
            self.assertEqual(ApplicationConfig.from_file(path).ui_mode, 'release')
            for flags, expected in (([], 'release'), (['--mode', 'debug'], 'debug'), (['--mode', 'release'], 'release')):
                with patch.object(module, 'ApplicationServer') as server:
                    server.return_value.run.return_value = asyncio.sleep(0)
                    module.main(['--config', str(path), *flags])
                    self.assertEqual(server.call_args.args[0].ui_mode, expected)
            import contextlib
            import io
            for value in ('', 'Release', 'invalid'):
                with patch.object(module, 'ApplicationServer') as server, \
                        contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                    module.main(['--config', str(path), '--mode', value])
                self.assertEqual(error.exception.code, 2)
                server.assert_not_called()


class PresentationSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_override_copy_strip_and_mid_session_rejection(self):
        for default, requested, expected in (('debug', {}, 'debug'), ('release', {}, 'release'),
                ('release', {'ui_mode': 'debug'}, 'debug'), ('debug', {'ui_mode': 'release'}, 'release')):
            browser, upstream, route = Peer(), Peer(), FakeRoute()
            s = S1ApplicationSession(browser, upstream, 's1_b', lambda *a: route, ui_mode=default)
            original = dict(type='session.created', session=dict(id='sess_mode', ui_mode='debug', ui_asr_enabled=True))
            try:
                await s.on_upstream(original)
                self.assertEqual(original['session']['ui_mode'], 'debug')
                self.assertEqual(browser.sent[-1]['session']['ui_mode'], default)
                async def update(config):
                    browser.q.put_nowait(dict(type='session.update', session=config)); browser.q.put_nowait(None)
                    task = asyncio.create_task(s.from_browser()); s.tasks.append(task)
                    async with asyncio.timeout(1):
                        await upstream.changed.wait()
                    upstream.changed.clear()
                    ack = dict(type='session.updated', session=dict(id='sess_mode', ui_mode='debug', ui_asr_enabled=True))
                    await s.on_upstream(ack)
                    self.assertEqual(ack['session']['ui_mode'], 'debug')
                    await asyncio.wait_for(task, 1)
                await update(dict(audio={'input': {'transcription': {'enabled': True}}},
                    ui_asr_enabled=False, **requested))
                public = browser.sent[-1]['session']
                self.assertEqual(public['ui_mode'], expected)
                self.assertIs(public['ui_asr_enabled'], expected == 'debug')
                native = upstream.sent[-1]['session']
                self.assertNotIn('ui_mode', native); self.assertNotIn('ui_asr_enabled', native)
                self.assertEqual(native['audio']['input']['transcription'], {'enabled': True})
                self.assertEqual(native['instructions'], route.instructions)
                self.assertEqual(native['tools'], route.tools)
                await update({'ui_mode': expected})
                count = len(upstream.sent)
                for value in ('release' if expected == 'debug' else 'debug', None, '', False):
                    browser.q.put_nowait(dict(type='session.update', session={'ui_mode': value, 'audio': {}}))
                    with self.assertRaises(ApplicationError): await s.from_browser()
                    self.assertEqual(len(upstream.sent), count)
                    self.assertEqual(s.ui_mode, expected)
                self.assertEqual(public['ui_mode'], expected)
            finally: await asyncio.wait_for(s.close(), 2)

    async def test_invalid_initial_mode_precedes_readiness_wait_or_native_update(self):
        browser, upstream = Peer(), Peer()
        s = S1ApplicationSession(browser, upstream, 's1_b', lambda *a: self.fail('unexpected session creation'))
        try:
            for mode in (None, '', 'Release', 0, False, [], {}):
                browser.q.put_nowait(dict(type='session.update', session={'ui_mode': mode, 'audio': {}}))
                with self.assertRaisesRegex(ApplicationError, '^ui-mode-rejected$'):
                    await asyncio.wait_for(s.from_browser(), .5)
                self.assertEqual(upstream.sent, [])
                self.assertFalse(s.ready.is_set())
        finally: await s.close()


class ReleaseSessionTests(SessionTests):
    ui_mode = 'release'


class PresentationLiveProxyTests(unittest.IsolatedAsyncioTestCase):
    def application(self, default):
        return ApplicationServer(ApplicationConfig(upstream_url='ws://127.0.0.1:8780/v1/realtime',
            allowed_origins=('http://localhost:18781',), ui_mode=default))

    async def test_initial_start_injects_default_or_preserves_explicit_valid_choice(self):
        for default, supplied, expected in (('debug', {}, 'debug'), ('release', {}, 'release'),
                ('release', {'ui_mode': 'debug'}, 'debug'), ('debug', {'ui_mode': 'release'}, 'release')):
            app = self.application(default)
            browser, upstream = Peer(), Peer()
            config = dict(audio={'format': {'type': 'audio/pcm', 'rate': 24000}},
                query_evidence='query_evidence_v1', **supplied)
            browser.q.put_nowait(dict(type='session.start', session=config))
            browser.q.put_nowait(dict(type='session.input_audio.append', audio='ACAAIA=='))
            browser.q.put_nowait(None)
            await app._from_live_browser(browser, upstream)
            native = upstream.sent[0]['session']
            self.assertEqual(native['ui_mode'], expected)
            self.assertEqual({k:v for k,v in native.items() if k != 'ui_mode'},
                             {k:v for k,v in config.items() if k != 'ui_mode'})
            self.assertEqual(upstream.sent[1], dict(type='session.input_audio.append', audio='ACAAIA=='))
            self.assertEqual(app.config.ui_mode, default)

    async def test_invalid_initial_and_conflicting_repeat_have_no_forward_effect(self):
        app = self.application('release')
        for value in (None, '', 'Release', 0, False, [], {}):
            browser, upstream = Peer(), Peer()
            browser.q.put_nowait(dict(type='session.start', session={'ui_mode': value}))
            with self.assertRaisesRegex(ApplicationError, '^ui-mode-rejected$'):
                await app._from_live_browser(browser, upstream)
            self.assertEqual(upstream.sent, [])
        browser, upstream = Peer(), Peer()
        for kind in ('session.start','session.update'):
            browser.q.put_nowait(dict(type=kind, session={'ui_mode': 'debug'}))
        browser.q.put_nowait(dict(type='session.start', session={'ui_mode': 'release'}))
        with self.assertRaisesRegex(ApplicationError, '^ui-mode-change-rejected$'):
            await app._from_live_browser(browser, upstream)
        self.assertEqual(len(upstream.sent), 2)
        self.assertTrue(all(e['session']['ui_mode'] == 'debug' for e in upstream.sent))

    async def test_actual_s2_loopback_injects_and_passes_gateway_ack_and_asr_unchanged(self):
        import websockets
        from unittest.mock import patch
        from live.sophon_live import s1_application as module
        for override in (None, 'debug'):
            received = []; sent = []
            async def native(ws):
                start = json.loads(await ws.recv()); received.append(start)
                mode = start['session']['ui_mode']
                events = [dict(type='session.started', session=dict(id='sess_s2_mode',
                    ui_mode=mode, ui_asr_enabled=mode == 'debug', query_evidence='query_evidence_v1')),
                    dict(type='session.input_transcript.delta', delta='SYNTHETIC original query',
                         query_evidence={'fixture': 'unchanged-evidence'})]
                for event in events:
                    sent.append(event); await ws.send(json.dumps(event))
                await ws.wait_closed()
            app = self.application('release')
            with patch.object(module, 'API_KEYS', set()):
                async with websockets.serve(native, '127.0.0.1', 0) as endpoint:
                    port = endpoint.sockets[0].getsockname()[1]
                    from dataclasses import replace
                    app.config = replace(app.config, upstream_url=f'ws://127.0.0.1:{port}/v1/realtime')
                    async with websockets.serve(app.handler, '127.0.0.1', 0, process_request=app.process_request) as relay:
                        relay_port = relay.sockets[0].getsockname()[1]
                        async with websockets.connect(f'ws://127.0.0.1:{relay_port}/v1/live/sessions',
                                origin='http://localhost:18781', proxy=None) as browser:
                            session = {'query_evidence': 'query_evidence_v1'}
                            if override is not None: session['ui_mode'] = override
                            await browser.send(json.dumps(dict(type='session.start', session=session)))
                            async with asyncio.timeout(3):
                                actual = [json.loads(await browser.recv()) for _ in range(2)]
                            self.assertEqual(actual, sent)
            self.assertEqual(received[0]['session']['ui_mode'], override or 'release')
            self.assertEqual(app.active, 0)
