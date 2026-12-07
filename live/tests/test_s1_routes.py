"""S1 routes through the application interface, with synthetic I/O only."""
import asyncio
from dataclasses import FrozenInstanceError
import io
import json
from contextlib import redirect_stdout, redirect_stderr
import unittest

from live.sophon_live.s1_core import S1Error
from live.sophon_live.s1_routes import RouteSession


class ForbiddenPlanner:
    async def __call__(self, request):
        raise AssertionError('s1_b must never invoke a planner')


class RouteBTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.session = RouteSession('s1_b', 'session-1', planner=ForbiddenPlanner())

    async def asyncTearDown(self):
        await self.session.close()

    async def switch(self, call='call-1', **kwargs):
        return await self.session.execute(call, 'switch_script', {'target_script': 'Script_4'},
                                          input_id='input-1', **kwargs)

    async def test_prompt_tools_context_and_nonempty_internal_switch_result(self):
        s = self.session
        self.assertEqual({t['name'] for t in s.tools}, {'switch_script', 'mario_skill'})
        for fragment in ('中文', 'English', 'fictional', 'Script_1'):
            self.assertIn(fragment, s.instructions)
        result = await self.switch(expected_revision=0)
        payload = json.loads(result.output)
        self.assertEqual(payload['status'], 'switched')
        self.assertEqual(payload['context']['current_script'], 'Script_4')
        self.assertIn('Script_4', result.instructions)
        self.assertTrue(result.context_changed)
        self.assertFalse(result.metadata()['voice_eligible'])
        self.assertEqual(result.metadata()['planner_attempts'], 0)
        with self.assertRaises(FrozenInstanceError):
            result.output = ''
        tools = s.tools
        tools[0]['parameters'].clear()
        self.assertTrue(s.tools[0]['parameters'])

    async def test_identical_replay_conflict_and_revision_fences(self):
        r = await self.switch(expected_revision=0)
        duplicate = await self.session.execute('call-1', 'switch_script',
                    '{"target_script":"Script_4"}', input_id='input-1', expected_revision=0)
        self.assertIs(duplicate, r)
        with self.assertRaises(S1Error) as caught:
            await self.switch(expected_revision=1)
        self.assertEqual(caught.exception.code, 'duplicate_conflict')
        with self.assertRaises(S1Error) as caught:
            await self.session.execute('other', 'mario_skill',
                {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}},
                input_id='input-1', expected_revision=0)
        self.assertEqual(caught.exception.code, 'stale_revision')
        self.assertEqual(self.session.snapshot()['revision'], 1)

    async def test_switch_skill_caps_noop_and_new_input_scope(self):
        old = await self.switch()
        r = await self.session.execute('skill', 'mario_skill',
                {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}}, input_id='input-1')
        self.assertEqual(json.loads(r.output)['result']['source'], 'synthetic_fixture')
        self.assertEqual(self.session.snapshot()['revision'], 2)
        self.assertEqual(json.loads(old.output)['context']['revision'], 1)
        with self.assertRaises(S1Error):
            await self.switch(call='another')
        noop = await self.session.execute('noop', 'switch_script', {'target_script': 'Script_4'},
                                          input_id='input-2', expected_revision=2)
        self.assertEqual(json.loads(noop.output)['status'], 'noop')
        self.assertFalse(noop.context_changed)
        with self.assertRaises(S1Error) as caught:
            await self.switch()
        self.assertEqual(caught.exception.code, 'stale_scope')
        self.assertEqual(self.session.snapshot()['actions'], 1)

    async def test_invalid_identity_or_args_never_resets_cap_or_mutates(self):
        await self.switch()
        before = self.session.snapshot()
        for name, args, input_id in (
                ('unknown', {}, 'new'), ('switch_script', {}, 'new'),
                ('switch_script', {'target_script': 'Script_4'}, '../invalid'),
                ('switch_script', '{"target_script":"Script_4","target_script":"Script_4"}', 'new'),
                ('mario_skill', {'skill': 'network', 'params': {}}, 'new'),
                ('mario_request', {'task': 'private'}, 'new')):
            with self.subTest(name=name), self.assertRaises(S1Error):
                await self.session.execute('invalid', name, args, input_id=input_id)
            self.assertEqual(self.session.snapshot(), before)

    async def test_errors_and_metadata_do_not_disclose_raw_input(self):
        private = 'PRIVATE_SYNTHETIC_DO_NOT_LOG'
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            for args in (private, {'target_script': private}, {'password': private}):
                with self.assertRaises(S1Error) as caught:
                    await self.session.execute('bad', 'switch_script', args, input_id='input-1')
                self.assertNotIn(private, str(caught.exception))
                self.assertIsNone(caught.exception.__context__)
        self.assertEqual(out.getvalue() + err.getvalue(), '')
        r = await self.switch()
        self.assertNotIn('session-1', json.dumps(r.metadata()))
        self.assertNotIn('Script_4', json.dumps(r.metadata()))
        self.assertNotIn('Script_4', repr(r))

    async def test_concurrent_duplicate_shares_skill_and_busy_rejects_new_input(self):
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def skill(skill, params):
            calls.append(skill)
            started.set()
            await release.wait()
            return {'source': 'synthetic_fixture', 'synthetic': True, 'vehicle_id': 'DEMO_CAR',
                    'available': True, 'seats': 4}
        s = RouteSession('s1_b', 'concurrent', skill_runner=skill)
        await s.execute('switch', 'switch_script', {'target_script': 'Script_4'}, input_id='one')
        args = {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}}
        a = asyncio.create_task(s.execute('skill', 'mario_skill', args, input_id='one'))
        await asyncio.wait_for(started.wait(), 2)
        b = asyncio.create_task(s.execute('skill', 'mario_skill', args, input_id='one'))
        with self.assertRaises(S1Error) as caught:
            await s.execute('other', 'switch_script', {'target_script': 'Script_4'}, input_id='two')
        self.assertEqual(caught.exception.code, 'busy')
        release.set()
        first, second = await asyncio.gather(a, b)
        self.assertIs(first, second)
        self.assertEqual(calls, ['vehicle_query'])
        await s.close()

    async def test_cancel_retains_unknown_no_retry_and_close_joins(self):
        started, cleaned = asyncio.Event(), asyncio.Event()
        calls = []
        async def skill(name, params):
            calls.append(name)
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
        s = RouteSession('s1_b', 'cancel', skill_runner=skill)
        await s.execute('switch', 'switch_script', {'target_script': 'Script_4'}, input_id='one')
        args = {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}}
        task = asyncio.create_task(s.execute('skill', 'mario_skill', args, input_id='one'))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(cleaned.is_set())
        receipt = await s.execute('skill', 'mario_skill', args, input_id='one')
        self.assertEqual(receipt.metadata()['operation_state'], 'outcome_unknown')
        self.assertEqual(calls, ['vehicle_query'])
        self.assertEqual(s.snapshot()['revision'], 1)
        await s.close()
        await s.close()
        with self.assertRaises(S1Error):
            await s.execute('new', 'switch_script', {'target_script': 'Script_4'}, input_id='two')
        self.assertEqual(s.snapshot()['pending'], 0)

    async def test_generation_and_closed_session_identity_are_fenced(self):
        self.assertEqual(self.session.snapshot()['generation'], 0)
        await self.switch(expected_generation=0)
        with self.assertRaises(S1Error) as caught:
            await self.session.execute('next', 'switch_script', {'target_script': 'Script_4'},
                                       input_id='input-2', expected_generation=0)
        self.assertEqual(caught.exception.code, 'stale_scope')
        with self.assertRaises(AttributeError):
            self.session.session_id = 'changed'


class SequencePlanner:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.requests = []

    async def __call__(self, request):
        self.requests.append(request)
        return json.dumps(next(self.outcomes), ensure_ascii=False)


class RouteATests(unittest.IsolatedAsyncioTestCase):
    async def execute(self, planner, **kwargs):
        s = RouteSession('s1_a', 'a-session', planner=planner, **kwargs)
        self.addAsyncCleanup(s.close)
        result = await s.execute('original-call', 'mario_request', {'task': 'model task summary'},
                                 input_id='original-input', expected_revision=0,
                                 original_input='SYNTHETIC original evidence')
        return s, result

    async def test_separate_planner_final_without_actions(self):
        planner = SequencePlanner([{'type': 'FINAL', 'response': '你好，这是虚构演示。'}])
        s, r = await self.execute(planner)
        self.assertEqual([t['name'] for t in s.tools], ['mario_request'])
        self.assertEqual(json.loads(r.output)['result']['response'], '你好，这是虚构演示。')
        self.assertFalse(r.context_changed)
        self.assertEqual(r.planner_attempts, 1)
        self.assertEqual(r.action_count, 0)
        request = planner.requests[0]
        self.assertEqual(request.task, 'model task summary')
        self.assertEqual(request.original_input, 'SYNTHETIC original evidence')
        self.assertNotIn('SYNTHETIC original', repr(request))
        self.assertFalse(r.metadata()['voice_eligible'])
        self.assertNotIn('model task summary', r.output)

    async def test_switch_skill_final_same_core_and_retained_result(self):
        planner = SequencePlanner([
            {'type': 'SWITCH', 'target_script': 'Script_4'},
            {'type': 'SKILL', 'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}},
            {'type': 'FINAL', 'response': 'Synthetic DEMO_CAR has four seats and is available.'},
        ])
        s, r = await self.execute(planner)
        self.assertEqual(r.operation_state, 'completed')
        self.assertEqual(r.planner_attempts, 3)
        self.assertEqual(r.action_count, 2)
        self.assertEqual(s.snapshot()['current_script'], 'Script_4')
        self.assertEqual(s.snapshot()['revision'], 2)
        self.assertEqual(json.loads(planner.requests[1].context_json)['current_script'], 'Script_4')
        self.assertIn('synthetic_fixture', planner.requests[2].evidence_json[-1])
        again = await s.execute('original-call', 'mario_request', {'task': 'model task summary'},
                input_id='original-input', expected_revision=0,
                original_input='SYNTHETIC original evidence')
        self.assertIs(again, r)
        self.assertEqual(len(planner.requests), 3)
        with self.assertRaises(S1Error):
            await s.execute('original-call', 'mario_request', {'task': 'changed'},
                            input_id='original-input', expected_revision=0)

    async def test_invalid_or_no_final_never_fabricates_success(self):
        cases = [
            ([{'type': 'SWITCH', 'target_script': '../private'}], 'invalid_script', 1, 0),
            ([{'type': 'SWITCH', 'target_script': 'Script_4'},
              {'type': 'SWITCH', 'target_script': 'Script_4'}], 'action_limit', 2, 1),
            ([{'type': 'SWITCH', 'target_script': 'Script_4'},
              {'type': 'SKILL', 'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}},
              {'type': 'SWITCH', 'target_script': 'Script_4'}], 'planner_step_limit', 3, 2),
            ([{'type': 'FINAL', 'response': ''}], 'invalid_text', 1, 0),
            ([{'type': 'SKILL', 'skill': 'network', 'params': {}}], 'invalid_skill', 1, 0),
        ]
        for outcomes, code, attempts, revision in cases:
            with self.subTest(code=code):
                planner = SequencePlanner(outcomes)
                s, r = await self.execute(planner)
                self.assertEqual(r.operation_state, 'rejected')
                self.assertEqual(r.error, code)
                self.assertEqual(r.planner_attempts, attempts)
                self.assertEqual(s.snapshot()['revision'], revision)
                self.assertIsNone(json.loads(r.output)['result'])

    async def test_planner_timeout_retains_unknown_and_prior_switch(self):
        started, cleaned = asyncio.Event(), asyncio.Event()
        calls = []
        async def planner(request):
            calls.append(request.step)
            if request.step == 1:
                return '{"type":"SWITCH","target_script":"Script_4"}'
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
        s, r = await self.execute(planner, planner_timeout_s=.02)
        self.assertTrue(started.is_set() and cleaned.is_set())
        self.assertEqual(r.operation_state, 'outcome_unknown')
        self.assertEqual(r.error, 'deadline')
        self.assertEqual(s.snapshot()['revision'], 1)
        self.assertTrue(r.context_changed)
        replay = await s.execute('original-call', 'mario_request', {'task': 'model task summary'},
                input_id='original-input', expected_revision=0,
                original_input='SYNTHETIC original evidence')
        self.assertIs(replay, r)
        self.assertEqual(calls, [1, 2])

    async def test_close_cancels_and_joins_planner_without_closing_borrowed_resource(self):
        started, cleaned = asyncio.Event(), asyncio.Event()
        class Planner:
            async def complete(self, request):
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cleaned.set()
            async def close(self):
                raise AssertionError('borrowed planner resource must stay with owner')
        s = RouteSession('s1_a', 'closing', planner=Planner())
        task = asyncio.create_task(s.execute('one', 'mario_request', {'task': 'fictional task'}, input_id='one'))
        await asyncio.wait_for(started.wait(), 2)
        await s.close()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(cleaned.is_set())
        self.assertEqual(s.snapshot()['pending'], 0)
        self.assertTrue(s.snapshot()['closed'])

    async def test_raw_planner_failure_is_private_unknown_not_success(self):
        private = 'PRIVATE_SYNTHETIC_RAW_EXCEPTION'
        async def planner(request):
            raise RuntimeError(private)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            s, r = await self.execute(planner)
        self.assertEqual(r.operation_state, 'outcome_unknown')
        self.assertEqual(r.error, 'integration_failure')
        self.assertNotIn(private, r.output + repr(r) + json.dumps(r.metadata()))
        self.assertEqual(out.getvalue() + err.getvalue(), '')

    async def test_configuration_rejects_without_starting_a_planner(self):
        for route, planner in (('s1_a', None), ('unknown', ForbiddenPlanner())):
            with self.assertRaises(S1Error):
                RouteSession(route, 'configured', planner=planner)

    async def test_unknown_latches_input_and_overall_deadline_joins_callback(self):
        cleaned = asyncio.Event()
        async def planner(request):
            try:
                await asyncio.Event().wait()
            finally:
                cleaned.set()
        s, r = await self.execute(planner, operation_timeout_s=1, planner_timeout_s=2)
        self.assertEqual(r.operation_state, 'outcome_unknown')
        self.assertEqual(r.error, 'deadline')
        self.assertTrue(cleaned.is_set())
        with self.assertRaises(S1Error) as caught:
            await s.execute('attempted-retry', 'mario_request', {'task': 'fictional retry'},
                            input_id='original-input')
        self.assertEqual(caught.exception.code, 'input_outcome_unknown')
        self.assertEqual(s.snapshot()['operations'], 1)

    async def test_planner_role_never_inherits_native_router_tool_contract(self):
        planner = SequencePlanner([{'type': 'FINAL', 'response': 'Synthetic clarification.'}])
        s, r = await self.execute(planner)
        instructions = planner.requests[0].instructions
        self.assertNotIn('mario_request', instructions)
        self.assertNotIn('Do not plan/execute scripts yourself', instructions)
        self.assertIn('Script_1', instructions)
        self.assertIn('Script_4', instructions)
        self.assertEqual(r.operation_state, 'completed')


class RouteBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_b_does_not_import_any_planner_and_starts_without_actions(self):
        import builtins
        from unittest.mock import patch
        original = builtins.__import__
        def guarded(name, *args, **kwargs):
            if 'planner' in name or 'mario' in name:
                raise AssertionError('B imported a planner/model module')
            return original(name, *args, **kwargs)
        with patch('builtins.__import__', guarded):
            s = RouteSession('s1_b', 'no-planner', planner=ForbiddenPlanner())
            self.assertEqual(s.snapshot()['operations'], 0)
            self.assertEqual(s.snapshot()['actions'], 0)
            r = await s.execute('one', 'switch_script', {'target_script': 'Script_4'}, input_id='one')
            self.assertEqual(r.planner_attempts, 0)
            await s.close()

    async def test_invalid_fields_revisions_and_json_leave_scope_unchanged(self):
        s = RouteSession('s1_b', 'invalid-fields')
        self.addAsyncCleanup(s.close)
        before = s.snapshot()
        for revision in (False, -1, '0', .5):
            with self.assertRaises(S1Error):
                await s.execute('one', 'switch_script', {'target_script': 'Script_4'},
                                input_id='one', expected_revision=revision)
            self.assertEqual(s.snapshot(), before)
        for arguments in (None, [], 0, True, '{"target_script":NaN}',
                          {'target_script': 'Script_4', 'fields': {'vehicle_id': 'private'}}):
            with self.assertRaises(S1Error) as caught:
                await s.execute('one', 'switch_script', arguments, input_id='one')
            self.assertIsNone(caught.exception.__context__)
            self.assertEqual(s.snapshot(), before)

    async def test_ledger_capacity_retains_dedup_without_eviction(self):
        s = RouteSession('s1_b', 'capacity', max_operations=1)
        self.addAsyncCleanup(s.close)
        args = {'target_script': 'Script_4'}
        r = await s.execute('one', 'switch_script', args, input_id='one')
        before = s.snapshot()
        with self.assertRaises(S1Error) as caught:
            await s.execute('two', 'switch_script', args, input_id='two')
        self.assertEqual(caught.exception.code, 'operation_limit')
        self.assertEqual(s.snapshot(), before)
        self.assertIs(await s.execute('one', 'switch_script', args, input_id='one'), r)

    async def test_untrusted_skill_payload_never_enters_receipts_or_fields(self):
        private = 'PRIVATE_SYNTHETIC_RAW_SKILL'
        async def runner(name, params):
            return {'private': private}
        s = RouteSession('s1_b', 'skill-validation', skill_runner=runner)
        self.addAsyncCleanup(s.close)
        await s.execute('switch', 'switch_script', {'target_script': 'Script_4'}, input_id='one')
        r = await s.execute('skill', 'mario_skill',
                {'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}}, input_id='one')
        self.assertEqual(r.operation_state, 'rejected')
        self.assertEqual(r.error, 'invalid_skill_result')
        self.assertEqual(s.snapshot()['revision'], 1)
        self.assertIsNone(s.snapshot()['fields']['vehicle_id'])
        self.assertNotIn(private, r.output + repr(r) + json.dumps(r.metadata()))
        self.assertEqual(r.action_count, 1)


class ImmutablePolicyTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_routes_keep_initial_policy_and_deliver_executor_context(self):
        for mode in ('s1_b', 's1_a'):
            planner = SequencePlanner([
                {'type':'SWITCH','target_script':'Script_4'},
                {'type':'SKILL','skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}},
                {'type':'FINAL','response':'Synthetic DEMO_CAR is available with four seats.'},
            ])
            s = RouteSession(mode, 'immutable', planner=planner if mode == 's1_a' else None)
            self.addAsyncCleanup(s.close)
            instructions, tools = s.instructions, s.tools
            self.assertIn('Initial context snapshot (not current after tool results)', instructions)
            self.assertIn('latest validated function_call_output', instructions)
            detached = s.tools
            detached[0]['parameters']['properties'].clear()
            if mode == 's1_b':
                first = await s.execute('switch','switch_script',{'target_script':'Script_4'},input_id='one')
                result = await s.execute('skill','mario_skill',{'skill':'vehicle_query',
                    'params':{'vehicle_id':'DEMO_CAR'}},input_id='one')
                self.assertEqual(json.loads(first.output)['context']['revision'],1)
                facts = json.loads(result.output)['result']
            else:
                result = await s.execute('mario','mario_request',{'task':'Synthetic query'},input_id='one')
                facts = json.loads(result.output)['result']['skill_result']
            context = json.loads(result.output)['context']
            self.assertEqual(context['revision'],2)
            self.assertEqual(context['current_script'],'Script_4')
            self.assertEqual(context['fields'],{'vehicle_id':'DEMO_CAR'})
            self.assertEqual(context['script']['fields'],['vehicle_id'])
            self.assertIn('read-only vehicle_query',context['script']['logic'])
            self.assertEqual((facts['available'],facts['seats']),(True,4))
            self.assertEqual((s.instructions,result.instructions),(instructions,instructions))
            self.assertEqual(s.tools,tools)
