"""Closed S1B direct contract, with synthetic memory/CPU boundaries only."""
import asyncio
from dataclasses import replace
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
from live.sophon_live import realtime
from live.sophon_live.s1_application import ApplicationConfig, ApplicationError, ApplicationServer, S1ApplicationSession
from live.sophon_live.s1_core import S1Error
from live.sophon_live.s1_diagnostics import result_fields
from live.sophon_live.s1_routes import RouteSession
from live.tests.test_mario_integration import MemoryEngine, MemoryWS
from live.tests.test_s1_application import Peer

POLICY = 's1b_direct_readonly_v1'
ARGS = {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}}
FACTS = {'source': 'synthetic_fixture', 'synthetic': True, 'vehicle_id': 'DEMO_CAR', 'available': True, 'seats': 4}

class DirectRouteTests(unittest.IsolatedAsyncioTestCase):
    def route(self, **kwargs):
        route = RouteSession('s1_b', 'sess_direct', s1b_direct_readonly=True, **kwargs)
        self.addAsyncCleanup(route.close)
        return route

    async def test_direct_skill_has_one_real_result_without_switch(self):
        route = self.route()
        result = await route.execute('one', 'mario_skill', ARGS, input_id='input_one')
        body = json.loads(result.output)
        self.assertEqual(body['schema'], 'sophon.s1.result.v2')
        self.assertEqual(body['tool_execution_policy'], POLICY)
        self.assertEqual(body['result'], FACTS)
        self.assertEqual(body['context']['current_script'], 'Script_1')
        self.assertEqual(body['context']['revision'], 1)
        self.assertEqual((result.action_count, result.planner_attempts), (1, 0))
        self.assertIsNotNone(result_fields(result))
        self.assertNotIn('silently switch to Script_4', route.instructions)
        self.assertIn('acknowledgment', route.instructions)
        self.assertIsNone(route.rejection_recovery('unauthorized_skill'))

    async def test_optional_scripts_have_no_transition_or_per_kind_choreography(self):
        route = self.route()
        for index, script in enumerate(('Script_4', 'Script_1', 'Script_4', 'Script_1')):
            result = await route.execute('switch_' + str(index), 'switch_script',
                {'target_script': script}, input_id='input_one')
            self.assertEqual(result.operation_state, 'completed')
        result = await route.execute('skill', 'mario_skill', ARGS, input_id='input_one')
        self.assertEqual(json.loads(result.output)['result'], FACTS)
        self.assertEqual(route.snapshot()['revision'], 5)
        before = route.snapshot()
        with self.assertRaises(S1Error):
            await route.execute('bad', 'switch_script', {'target_script':'Script_2'}, input_id='input_two')
        self.assertEqual(route.snapshot(), before)

    async def test_duplicate_stale_conflict_and_operation_bound(self):
        calls = []
        async def skill(*args): calls.append(args); return dict(FACTS)
        route = self.route(skill_runner=skill, max_operations=2)
        result = await route.execute('one', 'mario_skill', ARGS, input_id='first')
        self.assertIs(await route.execute('one', 'mario_skill', ARGS, input_id='first'), result)
        with self.assertRaises(S1Error):
            await route.execute('one', 'switch_script', {'target_script':'Script_4'}, input_id='first')
        await route.execute('two', 'switch_script', {'target_script':'Script_4'}, input_id='second')
        with self.assertRaises(S1Error) as caught:
            await route.execute('one', 'mario_skill', ARGS, input_id='first')
        self.assertEqual(caught.exception.code, 'stale_scope')
        with self.assertRaises(S1Error) as caught:
            await route.execute('three', 'mario_skill', ARGS, input_id='second')
        self.assertEqual(caught.exception.code, 'operation_limit')
        self.assertEqual(len(calls), 1)

    async def test_invalid_facts_and_arguments_never_become_success(self):
        async def skill(*args): return dict(FACTS, seats=True)
        route = self.route(skill_runner=skill)
        before = route.snapshot()
        for args in (dict(ARGS, extra=True), {'skill':'real_lookup','params':{}},
                     {'skill':'vehicle_query','params':{'vehicle_id':'REAL_CAR'}}):
            with self.assertRaises(S1Error):
                await route.execute('bad', 'mario_skill', args, input_id='input_one')
            self.assertEqual(route.snapshot(), before)
        result = await route.execute('one', 'mario_skill', ARGS, input_id='input_one')
        self.assertEqual(result.error, 'invalid_skill_result')
        self.assertEqual(route.snapshot()['revision'], 0)
        self.assertIsNotNone(result_fields(result))
        body = json.loads(result.output); body['tool_execution_policy'] = 'other'
        self.assertIsNone(result_fields(replace(result, output=json.dumps(body))))

# Scoped memory-engine proposals below supply a producer token. The installed
# native bridge does not yet provide it; these tests are NOT native qualification.
class DirectGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def make(self, mode='debug', *, enabled=True):
        with patch.object(realtime.backend, 'MODEL', ''):
            session = realtime.RealtimeSession(MemoryWS(), SimpleNamespace(s1b_direct_readonly=enabled, mode=mode),
                None, asyncio.Lock(), lambda pcm, source, target: pcm, 'synthetic')
        self.addAsyncCleanup(session.close)
        route = RouteSession('s1_b', 'sess_direct', s1b_direct_readonly=True)
        self.addAsyncCleanup(route.close)
        session.engine = MemoryEngine()
        session.engine.cfg = {'extra_body': {'tools': route.tools}}
        session.engine.set_instructions = self.set_instructions
        await session.on_update({'session': {'tool_execution_policy':POLICY, 'tools':route.tools}})
        return session

    async def set_instructions(self, instructions): return True, None

    async def test_real_worker_and_audio_pump_never_await_endpoint_or_asr_both_modes(self):
        for mode in ('debug', 'release'):
            session = await self.make(mode)
            item = session._user(); record = session._inputs[item]
            self.assertFalse(record['endpoint'].is_set()); self.assertFalse(record['ready'].is_set())
            pump = asyncio.create_task(session._engine_events()); session.tasks.append(pump)
            session.engine.q.put_nowait(dict(t='tool_call', name='mario_skill', call_id='one', arguments=ARGS, input_item_id=item))
            session.engine.q.put_nowait(dict(t='audio', rid='ack', pcm=np.ones(2400, np.float32)*.1, sr=24000))
            async with asyncio.timeout(1):
                while session._tool_worker_task is None: await asyncio.sleep(0)
                await session._tool_queue.join()
                while not any(e['type']=='response.output_audio.delta' for e in session.ws.events):
                    await asyncio.sleep(0)
            proposed = [e for e in session.ws.events if e['type']=='response.function_call_arguments.done']
            self.assertEqual(len(proposed), 1)
            self.assertEqual(proposed[0]['input_item_id'], item)
            self.assertFalse(record['endpoint'].is_set()); self.assertFalse(record['ready'].is_set())
            self.assertEqual(session.engine.results, [])
            await session.close()

    async def test_policy_disabled_or_loaded_contract_extended_fails_closed(self):
        session = await self.make(enabled=False)
        self.assertEqual(session.ws.events[-1]['type'], 'error')
        self.assertNotIn('tool_execution_policy', session.cfg)
        session = await self.make()
        self.assertEqual(session.ws.events[-1]['session']['tool_execution_policy'], POLICY)
        session.engine.cfg['extra_body']['tools'] = session.cfg['tools'] + [{'type':'function','name':'mutate'}]
        session._user()
        rejected = await asyncio.wait_for(session._guard(dict(name='mario_skill',call_id='one',arguments=ARGS)), 1)
        self.assertTrue(rejected); self.assertFalse(session.calls)
        self.assertNotIn('tool_execution_policy', session.engine.cfg)

class DirectApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def make(self, mode='debug', skill=None):
        browser, upstream = Peer(), Peer()
        route = RouteSession('s1_b', 'sess_direct', s1b_direct_readonly=True, skill_runner=skill)
        session = S1ApplicationSession(browser, upstream, 's1_b', lambda *args:route,
            ui_mode=mode, result_receipt_timeout_s=.1)
        self.addAsyncCleanup(session.close)
        await session.on_upstream(dict(type='session.created',session={'id':'sess_direct'}))
        await session.on_upstream(dict(type='session.updated',session={'tool_execution_policy':POLICY}))
        await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_one'))
        worker = asyncio.create_task(session.execute_tools()); session.tasks.append(worker)
        return session, route

    async def proposed(self, session, *, item='input_one', call='one'):
        await session.on_upstream(dict(type='response.function_call_arguments.done',call_id=call,
            name='mario_skill',arguments=json.dumps(ARGS),input_item_id=item))

    async def wait_sent(self, peer, count):
        async with asyncio.timeout(1):
            while len(peer.sent)<count:
                peer.changed.clear(); await peer.changed.wait()

    async def test_result_before_commit_asr_and_exact_receipt_both_modes(self):
        for mode in ('debug','release'):
            session, route = await self.make(mode)
            self.assertEqual(session.current_input,'input_one')
            self.assertEqual(json.loads(session._policy_json)['tool_execution_policy'],POLICY)
            await self.proposed(session); await self.wait_sent(session.upstream,2)
            output = session.upstream.sent[0]['item']
            self.assertEqual(json.loads(output['output'])['result'],FACTS)
            self.assertEqual(session.transcripts,{})
            await session.on_upstream(dict(type='conversation.item.created',item=output))
            await self.proposed(session)
            await session.on_upstream(dict(type='conversation.item.input_audio_transcription.completed',
                item_id='input_one',transcript='SYNTHETIC observation'))
            self.assertEqual(route.snapshot()['operations'],1)
            self.assertEqual(len(session.upstream.sent),2)
            await session.close()

    async def test_missing_mismatched_and_late_commit_owners_never_execute(self):
        session, route = await self.make()
        for item in (None,'unknown','old_input'):
            with self.assertRaises(ApplicationError): await self.proposed(session,item=item)
        await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_two'))
        with self.assertRaises(ApplicationError):
            await session.on_upstream(dict(type='input_audio_buffer.committed',item_id='input_one'))
        self.assertEqual(session.current_input,'input_two')
        self.assertEqual(route.snapshot()['operations'],0)
        self.assertEqual(session.upstream.sent,[])

    async def test_actual_ack_forwarded_while_skill_pending_then_one_result(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def skill(*args): entered.set(); await release.wait(); return dict(FACTS)
        session, route = await self.make(skill=skill)
        await self.proposed(session); await asyncio.wait_for(entered.wait(),1)
        await session.on_upstream(dict(type='response.output_audio.delta',response_id='ack',delta='synthetic_pcm'))
        self.assertEqual(session.browser.sent[-1]['response_id'],'ack')
        self.assertEqual(session.upstream.sent,[])
        release.set(); await self.wait_sent(session.upstream,2)
        await session.on_upstream(dict(type='conversation.item.created',item=session.upstream.sent[0]['item']))
        self.assertEqual([e['type'] for e in session.upstream.sent],['conversation.item.create','response.create'])
        self.assertEqual(route.snapshot()['operations'],1)

    async def test_new_speech_cancels_owned_skill_and_fences_old_result(self):
        entered, cleaned = asyncio.Event(), asyncio.Event()
        async def skill(*args):
            entered.set()
            try: await asyncio.Event().wait()
            finally: cleaned.set()
        session, route = await self.make(skill=skill)
        await self.proposed(session); await asyncio.wait_for(entered.wait(),1)
        await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_two'))
        await asyncio.wait_for(cleaned.wait(),1)
        self.assertEqual(session.upstream.sent,[])
        self.assertEqual(session.current_input,'input_two')
        async with asyncio.timeout(1):
            while route.snapshot()['pending']: await asyncio.sleep(0)

class DirectServerTests(unittest.TestCase):
    def test_default_direct_and_explicit_historical_false(self):
        default = ApplicationConfig('ws://127.0.0.1:8780/v1/realtime',('http://localhost:18781',))
        self.assertTrue(default.s1b_direct_readonly)
        for enabled in (True,False):
            config = replace(default,s1b_direct_readonly=enabled)
            route = ApplicationServer(config).make_session('s1_b','sess_direct')
            self.assertEqual(route.tool_execution_policy,POLICY if enabled else None)
        with self.assertRaises(ApplicationError): replace(default,s1b_direct_readonly=1)

class DirectRuntimeLaneTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_gateway_app_audio_result_before_actual_asr_worker_release(self):
        import threading
        for mode in ('debug','release'):
            entered, release = threading.Event(), threading.Event()
            skill_entered, skill_release = asyncio.Event(), asyncio.Event()
            skill_calls = []
            def asr(pcm):
                entered.set()
                if not release.wait(5): raise RuntimeError('bounded synthetic ASR fixture expired')
                return 'SYNTHETIC observer only'
            async def skill(*args):
                skill_calls.append(args); skill_entered.set()
                await skill_release.wait(); return dict(FACTS)
            route = RouteSession('s1_b','sess_lanes',s1b_direct_readonly=True,skill_runner=skill)
            browser = Peer()
            with patch.object(realtime.backend,'MODEL',''):
                gateway = realtime.RealtimeSession(MemoryWS(),SimpleNamespace(s1b_direct_readonly=True,mode=mode),
                    asr,asyncio.Lock(),lambda pcm,source,target:pcm,'synthetic')
            gateway.engine = MemoryEngine()
            gateway.engine.cfg = {'extra_body':{'tools':route.tools}}
            async def configured(instructions): return True,None
            gateway.engine.set_instructions = configured
            upstream = Peer()
            app = S1ApplicationSession(browser,upstream,'s1_b',lambda *args:route,ui_mode=mode)
            async def public(raw): await app.on_upstream(json.loads(raw))
            async def inbound(raw):
                upstream.sent.append(json.loads(raw)); upstream.changed.set()
                await gateway.on_event(json.loads(raw))
            gateway.ws.send = public; upstream.send = inbound
            try:
                await gateway.open()
                await app.update({})
                app.tasks.append(asyncio.create_task(app.execute_tools()))
                gateway.tasks.append(asyncio.create_task(gateway._engine_events()))
                item = gateway._user('input_one')
                await gateway.send(dict(type='input_audio_buffer.speech_started',item_id=item))
                task = gateway._cut_user(np.ones(3200,np.float32))
                self.assertTrue(await asyncio.to_thread(entered.wait,2))
                gateway.engine.q.put_nowait(dict(t='tool_call',call_id='one',name='mario_skill',arguments=ARGS,input_item_id=item))
                await asyncio.wait_for(skill_entered.wait(),2)
                gateway.engine.q.put_nowait(dict(t='audio',rid='ack',pcm=np.ones(2400,np.float32)*.1,sr=24000))
                async with asyncio.timeout(2):
                    while not any(e['type']=='response.output_audio.delta' for e in browser.sent):
                        browser.changed.clear(); await browser.changed.wait()
                self.assertFalse(any(e['type']=='conversation.item.create' for e in upstream.sent))
                self.assertFalse(task.done()); self.assertTrue(gateway.asr_lock.locked())
                skill_release.set()
                async with asyncio.timeout(2):
                    while 'one' not in app.submitted or app.pending_results:
                        await asyncio.sleep(0)
                self.assertEqual(len(skill_calls),1)
                self.assertEqual(len(gateway.engine.results),1)
                self.assertEqual(json.loads(gateway.engine.results[0][1])['result'],FACTS)
                self.assertEqual(sum(e['type']=='response.create' for e in upstream.sent),1)
                self.assertEqual(app.transcripts,{})
                self.assertFalse(task.done())
                release.set(); await asyncio.wait_for(task,2)
                self.assertEqual(app.transcripts,{'input_one':'SYNTHETIC observer only'})
                self.assertFalse(gateway.asr_lock.locked())
            finally:
                release.set(); skill_release.set()
                await app.close(); await gateway.close()

class DirectFailureTests(unittest.IsolatedAsyncioTestCase):
    make = DirectApplicationTests.make
    proposed = DirectApplicationTests.proposed
    wait_sent = DirectApplicationTests.wait_sent

    async def test_failed_late_or_conflicting_asr_does_not_block_or_rewrite_result(self):
        session, route = await self.make()
        await session.on_upstream(dict(type='conversation.item.input_audio_transcription.failed',item_id='input_one'))
        await self.proposed(session); await self.wait_sent(session.upstream,2)
        output = session.upstream.sent[0]['item']
        await session.on_upstream(dict(type='conversation.item.created',item=output))
        await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_two'))
        for value in ('SYNTHETIC late','SYNTHETIC conflict'):
            await session.on_upstream(dict(type='conversation.item.input_audio_transcription.completed',
                item_id='input_one',transcript=value))
        self.assertEqual(session.current_input,'input_two')
        self.assertNotIn('input_two',session.transcripts)
        self.assertEqual(route.snapshot()['operations'],1)
        self.assertEqual(len(session.upstream.sent),2)
        self.assertEqual(json.loads(output['output'])['result'],FACTS)

    async def test_wrong_or_missing_receipt_cannot_accept_or_retry(self):
        for wrong in (True,False):
            session, route = await self.make()
            await self.proposed(session); await self.wait_sent(session.upstream,2)
            if wrong:
                item = dict(session.upstream.sent[0]['item'],output='not the real output')
                await session.on_upstream(dict(type='conversation.item.created',item=item))
            async with asyncio.timeout(2):
                while session.pending_results: await asyncio.sleep(0)
            await self.proposed(session)
            self.assertEqual(route.snapshot()['operations'],1)
            self.assertEqual(len(session.upstream.sent),2)
            self.assertEqual(session.pending_results,{})
            await session.close()

    async def test_direct_cancel_retains_unknown_without_retry(self):
        entered, cleaned = asyncio.Event(),asyncio.Event()
        calls=[]
        async def skill(*args):
            calls.append(args); entered.set()
            try: await asyncio.Event().wait()
            finally: cleaned.set()
        route=RouteSession('s1_b','sess_cancel',s1b_direct_readonly=True,skill_runner=skill)
        self.addAsyncCleanup(route.close)
        task=asyncio.create_task(route.execute('one','mario_skill',ARGS,input_id='input_one'))
        await asyncio.wait_for(entered.wait(),1); task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(cleaned.is_set())
        duplicate=await route.execute('one','mario_skill',ARGS,input_id='input_one')
        self.assertEqual(duplicate.operation_state,'outcome_unknown')
        with self.assertRaises(S1Error) as caught:
            await route.execute('retry','mario_skill',ARGS,input_id='input_one')
        self.assertEqual(caught.exception.code,'input_outcome_unknown')
        self.assertEqual(len(calls),1)

class DirectAuthorityTests(unittest.IsolatedAsyncioTestCase):
    make = DirectApplicationTests.make
    proposed = DirectApplicationTests.proposed

    async def test_unacknowledged_or_refused_policy_never_executes(self):
        for policy in (None,'other'):
            session,route=await self.make()
            await session.on_upstream(dict(type='session.updated',session={'tool_execution_policy':policy}))
            with self.assertRaises(ApplicationError): await self.proposed(session)
            self.assertEqual(route.snapshot()['operations'],0)
            self.assertFalse(session.upstream.sent)
            await session.close()

    async def test_browser_policy_cannot_override_server_or_turn_off_async_asr(self):
        session,_=await self.make('release')
        original=session.upstream.send
        async def acknowledged(raw):
            await original(raw)
            await session.on_upstream(dict(type='session.updated',session={'tool_execution_policy':POLICY}))
        session.upstream.send=acknowledged
        await session.update({'tool_execution_policy':'bypass','tools':[],
            'audio':{'input':{'transcription':None,'format':{'type':'audio/pcm','rate':16000}}}})
        owned=session.upstream.sent[0]['session']
        self.assertEqual(owned['tool_execution_policy'],POLICY)
        self.assertTrue(owned['audio']['input']['transcription'])
        self.assertEqual(owned['audio']['input']['format']['rate'],16000)
        self.assertEqual({t['name'] for t in owned['tools']},{'switch_script','mario_skill'})

    async def test_browser_cancel_or_truncate_invalidates_owner_before_next_proposal(self):
        for kind in ('response.cancel','conversation.item.truncate'):
            session,route=await self.make()
            session.browser.q.put_nowait(dict(type=kind)); session.browser.q.put_nowait(None)
            await session.from_browser()
            self.assertIsNone(session.current_input)
            with self.assertRaises(ApplicationError): await self.proposed(session)
            self.assertEqual(route.snapshot()['operations'],0)
            await session.close()

class DirectGatewayFenceTests(unittest.IsolatedAsyncioTestCase):
    make = DirectGatewayTests.make
    set_instructions = DirectGatewayTests.set_instructions

    async def test_known_old_native_response_cannot_be_rebound_to_new_input(self):
        session=await self.make(); session._user('input_one')
        await session._begin(erid='old_native')
        session._user('input_two')
        session._queue_tool(dict(name='mario_skill',arguments=ARGS,call_id='old_call',rid='old_native'))
        await asyncio.wait_for(session._tool_queue.join(),1)
        self.assertEqual(session.calls,{})
        self.assertFalse(any(e['type']=='response.function_call_arguments.done' for e in session.ws.events))

    async def test_stale_direct_output_rejected_without_native_submission_or_receipt(self):
        session=await self.make(); session._user('input_one')
        event=dict(name='mario_skill',arguments=ARGS,call_id='one')
        self.assertFalse(await session._guard(event)); await session._call(event)
        session._user('input_two')
        await session.on_event(dict(type='conversation.item.create',item={
            'type':'function_call_output','call_id':'one','output':'synthetic stale'}))
        self.assertEqual(session.engine.results,[])
        self.assertFalse(session.pending_outputs)
        self.assertFalse(any(e['type']=='conversation.item.created' and e.get('item',{}).get('type')=='function_call_output'
            for e in session.ws.events))

class DirectClosedContractTests(unittest.TestCase):
    def test_only_exact_closed_schema_can_select_policy(self):
        import copy
        from live.sophon_live.s1_policy import direct_tools,is_direct_contract
        self.assertTrue(is_direct_contract(direct_tools()))
        variants=[]
        tools=direct_tools(); tools[1]['parameters']['additionalProperties']=True; variants.append(tools)
        tools=direct_tools(); tools[1]['parameters']['properties']['skill']['enum']=['real_lookup']; variants.append(tools)
        tools=direct_tools(); tools[0]['parameters']['properties']['target_script']['enum'].append('Script_2'); variants.append(tools)
        tools=direct_tools(); tools.append(copy.deepcopy(tools[0])); variants.append(tools)
        tools=direct_tools(); tools[1]['parameters']['properties']['params']['additionalProperties']=0; variants.append(tools)
        for tools in variants:
            with self.subTest(tools=tools): self.assertFalse(is_direct_contract(tools))

    def test_s1a_flag_cannot_enable_direct_execution(self):
        async def planner(request): return '{"type":"FINAL","response":"Synthetic clarification."}'
        route=RouteSession('s1_a','sess_strict',s1b_direct_readonly=True,planner=planner)
        self.assertIsNone(route.tool_execution_policy)
        self.assertIn('Only Script_1 -> Script_4',route.instructions)
        self.assertEqual({tool['name'] for tool in route.tools},{'mario_request'})

class DirectFailedASRTests(unittest.IsolatedAsyncioTestCase):
    make = DirectGatewayTests.make
    set_instructions = DirectGatewayTests.set_instructions

    async def test_actual_failed_asr_does_not_block_direct_worker_or_audio(self):
        for mode in ('debug','release'):
            session=await self.make(mode)
            def failed_asr(pcm): raise RuntimeError('PRIVATE synthetic ASR failure')
            session.asr=failed_asr
            item=session._user('input_one')
            task=session._cut_user(np.ones(3200,np.float32))
            await asyncio.wait_for(task,2)
            self.assertEqual(session._inputs[item]['status'],'unavailable')
            session.tasks.append(asyncio.create_task(session._engine_events()))
            session.engine.q.put_nowait(dict(t='tool_call',call_id='one',name='mario_skill',arguments=ARGS,input_item_id=item))
            session.engine.q.put_nowait(dict(t='audio',rid='answer',pcm=np.ones(2400,np.float32)*.1,sr=24000))
            async with asyncio.timeout(2):
                while session._tool_worker_task is None: await asyncio.sleep(0)
                await session._tool_queue.join()
                while not any(e['type']=='response.output_audio.delta' for e in session.ws.events): await asyncio.sleep(0)
            self.assertTrue(session.calls['one']['published'])
            self.assertEqual(session.engine.results,[])
            self.assertNotIn('PRIVATE',json.dumps(session.ws.events))
            await session.close()


class DirectUnscopedProposalTests(unittest.IsolatedAsyncioTestCase):
    make = DirectGatewayTests.make
    set_instructions = DirectGatewayTests.set_instructions

    async def test_delayed_adapter_shaped_call_cannot_borrow_new_input(self):
        session=await self.make();session._user('input_old');session._user('input_new')
        # Exact event shape emitted by the currently installed adapter/bridge.
        session._queue_tool(dict(t='tool_call',call_id='delayed',name='mario_skill',arguments=ARGS))
        await asyncio.wait_for(session._tool_queue.join(),1)
        self.assertEqual(session.calls,{})
        self.assertFalse(any(e['type']=='response.function_call_arguments.done' for e in session.ws.events))

    async def test_explicit_old_input_token_cannot_rebind_or_execute(self):
        session=await self.make();session._user('input_old');session._user('input_new')
        session._queue_tool(dict(t='tool_call',call_id='delayed',name='mario_skill',
            arguments=ARGS,input_item_id='input_old'))
        await asyncio.wait_for(session._tool_queue.join(),1)
        self.assertEqual(session.calls,{})

    async def test_unaccepted_old_delivery_does_not_poison_new_turn(self):
        session=await self.make();session._user('input_old')
        old=dict(name='mario_skill',arguments=ARGS,call_id='old')
        self.assertFalse(await session._guard(old));await session._call(old)
        await session._receive_output(dict(call_id='old',output='old fixture result'),None,None)
        async def rejected(*args,**kwargs):return False
        session.engine.tool_result=rejected
        await session._flush_outputs(None,None)
        self.assertEqual(len(session.pending_outputs),1)
        session._user('input_new')
        self.assertEqual(session.pending_outputs,[])
        self.assertIn('old',session.calls);self.assertFalse(session.calls['old']['accepted'])
        delivered=[]
        async def accepted(call_id,output,speak=True):delivered.append(call_id);return True
        session.engine.tool_result=accepted
        new=dict(name='mario_skill',arguments=ARGS,call_id='new')
        self.assertFalse(await session._guard(new));await session._call(new)
        await session._receive_output(dict(call_id='new',output='new fixture result'),None,None)
        await session._flush_outputs(None,None)
        self.assertEqual(delivered,['new'])
        self.assertTrue(session.calls['new']['accepted']);self.assertFalse(session.calls['old']['accepted'])


class AdapterInputProjectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_poll_preserves_supplied_owner_and_never_invents_missing_owner(self):
        from live.sophon_live.adapters import VllmOmniAdapter
        adapter=VllmOmniAdapter('unused','unused')
        events=[dict(type='tool_call',call_id='unscoped',name='mario_skill',arguments=ARGS),
            dict(type='tool_call',call_id='scoped',name='mario_skill',arguments=ARGS,input_item_id='input_one')]
        class Response:
            async def __aenter__(self):return self
            async def __aexit__(self,*args):pass
            async def json(self):
                nonlocal events
                batch,events=events,[]
                # Stop the fake poll only AFTER the open adapter receives its
                # first batch; real close intentionally fences queued events.
                if not batch:adapter._closed=True
                return dict(events=batch)
        adapter._http=SimpleNamespace(get=lambda *args,**kwargs:Response())
        await asyncio.wait_for(adapter._poll(),1)
        unscoped=adapter.q.get_nowait();scoped=adapter.q.get_nowait()
        self.assertNotIn('input_item_id',unscoped)
        self.assertEqual(scoped['input_item_id'],'input_one')
        self.assertEqual(scoped['call_id'],'scoped')
