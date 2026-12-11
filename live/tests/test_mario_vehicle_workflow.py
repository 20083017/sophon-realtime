"""Actual Mario planner/state + preserved preprocessor; synthetic MOCK HTTP only."""
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from live.sophon_live.mario_bridge import BusinessContext, DevBindings, MarioFactory
from live.sophon_live.mario_reply import FIXTURE_OPENING
from live.sophon_live.mario_vehicle_workflow import FixtureSelection, FixtureVehicleWorkflow
from live.sophon_live.vehicle_evidence import retrieve
from live.tests.test_vehicle_evidence import context, snapshot


def completion(*, query=None, target=None, response='', finish='stop', skill='skill_query_vehicle'):
    actions = []
    if target is not None:
        actions = [{'skill': 'script_jump', 'params': {'target_script': target}}]
    elif query is not None:
        actions = [{'skill': skill, 'params': {'query': query}}]
    return {'choices': [{'message': {'content': json.dumps({'response': response, 'actions': actions})},
                         'finish_reason': finish}]}


class MarioVehicleWorkflowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        from live.tests.test_mario_vehicle_evidence import MarioVehicleEvidenceTests
        MarioVehicleEvidenceTests.setUpClass()
        cls.processor_code = MarioVehicleEvidenceTests.code

    async def asyncSetUp(self):
        import httpx
        self.httpx = httpx
        self.bindings = DevBindings.from_config(json.loads(os.environ['MARIO_TEST_BINDINGS']))
        self.tmp = tempfile.TemporaryDirectory(dir=self.bindings.fixtures_root)
        self.s, self.ctx = snapshot(), context()
        self.original = '  FICT synthetic customer 后排通风？\t\n'
        self.lookup = 'FICT separate fixture lookup 后排通风'
        self.task = 'FICT native task is not the customer utterance'
        self.responses, self.model_calls, self.vehicle_calls, self.clients, self.events = [], [], [], [], []
        self.vehicle_entered, self.model_entered = asyncio.Event(), asyncio.Event()
        self.vehicle_gate, self.model_gate = None, None
        self.swallow_cancel = False
        self.mutate = lambda body: body
        self.fixture_body = None

        async def vehicle(request):
            self.vehicle_calls.append(json.loads(request.content))
            body = retrieve(self.s, self.lookup, expected=self.ctx, policy=self.selection.policy).to_dict()
            self.vehicle_entered.set()
            if self.vehicle_gate:
                try:
                    await asyncio.wait_for(self.vehicle_gate.wait(), 3)
                except asyncio.CancelledError:
                    if not self.swallow_cancel:
                        raise
            return httpx.Response(200, json=self.mutate(body) if self.fixture_body is None else self.fixture_body)

        self.vehicle_transport = httpx.MockTransport(vehicle)

        def client(*, timeout):
            self.assertEqual(timeout, 10.0)
            c = httpx.AsyncClient(timeout=timeout, transport=self.vehicle_transport, trust_env=False)
            self.clients.append(c)
            return c

        ns = dict(BaseSkillPreProcessor=type('FictBase', (), {}), SkillChannel=SimpleNamespace(CLOUD='FICT'),
                  os=SimpleNamespace(getenv=lambda *_: 'https://fict-vehicle.invalid/query'),
                  httpx=SimpleNamespace(AsyncClient=client))
        exec(self.processor_code, ns)
        processor = ns['QueryVehiclePreProcessor']()
        self.workflow = FixtureVehicleWorkflow.open(self.bindings,
            manifest_sha256=os.environ['MARIO_V24_MANIFEST_SHA256'], snapshot=self.s,
            executor=processor.execute, transport=self.vehicle_transport)

        async def model(request):
            self.model_calls.append(json.loads(request.content))
            self.model_entered.set()
            if self.model_gate:
                await asyncio.wait_for(self.model_gate.wait(), 3)
            return httpx.Response(200, json=self.responses.pop(0))

        self.factory = await MarioFactory.open(self.bindings, transport=httpx.MockTransport(model),
            resource_root=Path(self.tmp.name), reply_version=3, fixture_workflow=self.workflow)

        async def emit(event, *receipt):
            self.events.append((event, receipt))

        self.bridge = await self.factory.create('FICT-v24', emit)
        self.selection = FixtureSelection(self.ctx, 'K1', 'FICT-hold-Script_6', self.lookup)
        self.state = self.factory.library.manager.get_session(self.bridge.uid)
        self.state.jump_to_script('Script_6')

    async def asyncTearDown(self):
        for gate in [self.model_gate, self.vehicle_gate]:
            if gate:
                gate.set()
        await asyncio.wait_for(self.factory.close(), 5)
        self.assertFalse(self.factory.library.active_tasks)
        self.assertFalse(self.bridge.drivers)
        self.assertTrue(self.factory.library.client.client.is_closed)
        self.assertTrue(all(c.is_closed for c in self.clients))
        self.tmp.cleanup()

    def submit(self):
        return self.bridge.submit({'type': 'session.delegation.created', 'delegation': {
            'id': 'FICT-call', 'type': 'delegation', 'target': 'client', 'task': self.task}}, turn_id='FICT-turn',
            business_context=BusinessContext(self.original, self.task), fixture_selection=self.selection)

    async def drain(self):
        await asyncio.wait_for(self.bridge.drain(), 5)

    def comments(self):
        return [e['content'] for e, _ in self.events if e['type'] == 'session.commentary.append']

    def receipts(self):
        return self.workflow.receipts[self.bridge.uid]

    async def test_actual_planner_read_preprocessor_current_evidence_owned_output(self):
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertEqual(self.vehicle_calls, [{'query': self.lookup}])
        self.assertEqual(self.state.global_round_count, 1)
        self.assertEqual([r.user_text for r in self.state.global_history], [self.original])
        self.assertNotIn(self.task, self.model_calls[0]['messages'][0]['content'])
        self.assertIn(self.original, self.model_calls[0]['messages'][0]['content'])
        self.assertEqual(self.model_calls[0]['response_format']['json_schema']['name'], 'mario_reply_v3_fixture')
        receipt = self.receipts()[0]
        self.assertEqual((receipt.execution_status, receipt.result.equipment_status), ('COMPLETED', 'OPTIONAL'))
        self.assertEqual((receipt.original_query, receipt.delegated_task, receipt.lookup_query),
                         (self.original, self.task, self.lookup))
        self.assertIn('OPTIONAL', self.comments()[0])
        self.assertEqual(self.state.global_history[0].mario_text, self.comments()[0])
        self.assertEqual([e['type'] for e in self.state.global_history[0].mario_events],
                         ['skill_call', 'skill_result', 'text'])
        self.assertIn('fixture-approved', self.factory.library.last_outcomes[self.bridge.uid].provenance)
        self.assertEqual(len(json.loads((Path(self.tmp.name) / 'budget.json').read_text(encoding="utf-8"))['attempts']), 1)

    async def test_real_transition_to6_then_read_same_input_once(self):
        self.state.jump_to_script('Script_1')
        self.selection = replace(self.selection, case_id='FICT-1-specific-6')
        self.responses.extend([completion(target='Script_6'), completion(query=self.lookup)])
        self.submit()
        await self.drain()
        self.assertEqual((len(self.model_calls), len(self.vehicle_calls), self.state.global_round_count), (2, 1, 1))
        self.assertEqual([r.user_text for r in self.state.global_history], [self.original])
        result = self.factory.library.last_outcomes[self.bridge.uid]
        self.assertEqual(result.transitions, (('Script_1', 'Script_6', 1),))
        self.assertEqual(result.openings, (('Script_6', 2),))
        self.assertEqual(len(self.comments()), 1)

    async def test_identity_conflict_expired_revision_and_operational_clarify_without_execution(self):
        for ctx in [replace(self.ctx, identity=None), replace(self.ctx, snapshot_revision='FICT-unknown'),
                    replace(self.ctx, feature_id='FICT-conflicting-rear-vent'),
                    replace(self.ctx, feature_id='FICT-expired-rear-vent'), replace(self.ctx, question_kind='OPERATIONAL')]:
            self.selection = replace(self.selection, expected=ctx)
            self.responses.append(completion(query=self.lookup))
            self.submit()
            await self.drain()
            self.assertFalse(self.vehicle_calls)
            self.assertIn('clarify', self.comments()[-1])
        self.assertFalse(self.workflow.receipts.get(self.bridge.uid))

    async def test_model_cannot_self_certify_query_identity_or_extra_args(self):
        bad = completion(query=self.lookup)
        obj = json.loads(bad['choices'][0]['message']['content'])
        obj['actions'][0]['params']['identity'] = 'FICT-trim-B'
        bad['choices'][0]['message']['content'] = json.dumps(obj)
        self.responses.append(bad)
        self.submit()
        await self.drain()
        self.assertFalse(self.vehicle_calls)
        self.assertFalse(self.comments())
        self.assertFalse(self.state.global_history)

    async def test_lookup_must_equal_independently_selected_query(self):
        self.responses.append(completion(query='FICT self certified other vehicle'))
        self.submit()
        await self.drain()
        self.assertFalse(self.vehicle_calls)
        self.assertFalse(self.comments())

    async def test_wrong_binding_forged_current_and_bare_results_no_fact(self):
        mutations = [lambda b: dict(b, binding=dict(b['binding'], generation=99)),
                     lambda b: dict(b, equipment_status='STANDARD'), lambda b: {'answer': 'FICT bare standard'}]
        for mutate in mutations:
            self.mutate = mutate
            self.responses.append(completion(query=self.lookup))
            self.submit()
            await self.drain()
            self.assertIn('clarify', self.comments()[-1])
            self.assertNotIn('OPTIONAL', self.comments()[-1])
        self.assertEqual(len(self.receipts()), 3)
        self.assertTrue(all(r.execution_status == 'COMPLETED' and r.result.status == 'UNRESOLVED'
                            for r in self.receipts()))

    async def test_context_changed_during_read_keeps_receipt_but_no_fact_or_commentary(self):
        self.vehicle_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.vehicle_entered.wait(), 3)
        new = replace(self.selection, expected=replace(self.ctx, generation=2, request_id='FICT-new'))
        self.bridge.update_fixture_context(new)
        self.vehicle_gate.set()
        await self.drain()
        self.assertEqual(self.receipts()[0].execution_status, 'COMPLETED')
        self.assertEqual(self.receipts()[0].result.reason, 'CONTEXT_MISMATCH')
        self.assertFalse(self.comments())
        self.assertEqual(self.state.global_history[0].mario_text, '')
        self.assertEqual(self.state.global_history[0].mario_events[-1]['type'], 'skill_result')

    async def test_current_context_before_dispatch_blocks_executor(self):
        self.model_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.model_entered.wait(), 3)
        self.bridge.update_fixture_context(replace(self.selection, expected=replace(self.ctx, generation=2)))
        self.model_gate.set()
        await self.drain()
        self.assertFalse(self.vehicle_calls)
        self.assertFalse(self.comments())
        self.assertFalse(self.state.global_history)

    async def test_cancel_fences_before_await_and_awaits_preprocessor_cleanup(self):
        self.vehicle_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.vehicle_entered.wait(), 3)
        old = self.bridge.epoch
        self.bridge.invalidate()
        self.assertGreater(self.bridge.epoch, old)
        await self.drain()
        self.assertFalse(self.comments())
        self.assertEqual(self.receipts()[0].execution_status, 'CANCELLED')
        self.assertTrue(all(c.is_closed for c in self.clients))
        self.assertEqual(self.state.global_history[0].mario_events[-1]['type'], 'skill_result')

    async def test_completed_read_retained_when_executor_finishes_during_cancel(self):
        self.swallow_cancel = True
        self.vehicle_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.vehicle_entered.wait(), 3)
        self.bridge.invalidate()
        await self.drain()
        self.assertEqual(self.receipts()[0].execution_status, 'COMPLETED')
        self.assertFalse(self.comments())
        self.assertEqual(len(self.vehicle_calls), 1)

    async def test_finish_length_unknown_skill_and_free_prose_do_not_execute(self):
        for value in [completion(query=self.lookup, finish='length'),
                      completion(query=self.lookup, skill='skill_store_info'),
                      completion(query=self.lookup, response='unvalidated standard')]:
            self.responses.append(value)
            self.submit()
            await self.drain()
            self.assertFalse(self.vehicle_calls)
            self.assertFalse(self.comments())

    async def test_unknown_edge_membership_is_not_authorization(self):
        self.responses.append(completion(target='Script_8'))
        self.submit()
        await self.drain()
        self.assertEqual(self.state.current_script, 'Script_6')
        self.assertFalse(self.comments())
        self.assertFalse(self.vehicle_calls)

    async def test_all_ten_assets_load_but_only_named_conditional_edges(self):
        allowed = {f'Script_{i}' for i in (0, 1, 2, 3, 4, 6, 7, 8, 9, 10)}
        self.assertEqual(set(self.factory.library.loader.get_all_scripts()), allowed)
        self.assertEqual(set(self.factory.library.loader.ALLOWED), allowed)
        for name in sorted(allowed):
            self.state.jump_to_script(name)
            self.selection = replace(self.selection, case_id='FICT-hold-' + name)
            self.responses.append(completion(response=FIXTURE_OPENING))
            self.factory.library.client.budget.path = Path(self.tmp.name) / ('budget-' + name + '.json')
            self.submit()
            await self.drain()
            self.assertEqual(self.comments()[-1], FIXTURE_OPENING)
        self.assertFalse(self.vehicle_calls)

    async def test_declared0_and6_edges_have_destinations_but_no_disabled_skill_execution(self):
        for case in self.workflow.cases.values():
            self.state.jump_to_script(case['source'])
            self.selection = replace(self.selection, case_id=case['id'])
            self.responses.extend([completion(target=case['target']), completion(response=FIXTURE_OPENING)])
            # Separate six-request mock-only budget per independent named fixture.
            self.factory.library.client.budget.path = Path(self.tmp.name) / ('budget-' + case['id'] + '.json')
            self.submit()
            await self.drain()
            self.assertEqual(self.state.current_script, case['target'])
            self.assertEqual(self.comments()[-1], FIXTURE_OPENING)
        self.assertFalse(self.vehicle_calls)

    async def test_v3_requires_closed_mock_and_owned_fixture_root(self):
        for options in [{}, {'resource_root': Path(self.tmp.name)}, {'transport': self.vehicle_transport}]:
            with self.assertRaises(ValueError):
                await MarioFactory.open(self.bindings, reply_version=3, fixture_workflow=self.workflow, **options)

    async def test_manifest_pin_and_original_assets_are_still_required(self):
        with self.assertRaises(ValueError):
            FixtureVehicleWorkflow.open(self.bindings, manifest_sha256='0' * 64, snapshot=self.s,
                                        executor=lambda *_: None, transport=self.vehicle_transport)
        DevBindings.from_config(self.bindings.config)

    async def test_read_dedup_is_per_admitted_run_only(self):
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        run = self.bridge.fixture_run
        outcome = await self.workflow.read(run, 'Script_6', self.lookup, active=lambda: True)
        self.assertEqual(len(self.vehicle_calls), 1)
        self.assertEqual(outcome.receipt, self.receipts()[0])
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertEqual(len(self.vehicle_calls), 2)
        self.assertEqual(len(self.receipts()), 2)

    async def test_k2_guidance_kept_typed_not_unvalidated_generated_speech(self):
        self.ctx = replace(self.ctx, question_kind='GUIDANCE')
        self.lookup = 'FICT rear vent control'  # Literal reviewed English keywords, not a paraphrase.
        self.selection = replace(self.selection, expected=self.ctx, policy='K2', lookup_query=self.lookup)
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        receipt = self.receipts()[0]
        self.assertEqual(receipt.result.status, 'EVIDENCE')
        self.assertTrue(receipt.result.citations)
        self.assertIsNone(receipt.result.equipment_status)
        self.assertIn('typed citations', self.comments()[0])

    async def test_post_result_context_change_before_owned_output_is_suppressed(self):
        persist = self.factory.library.persist
        changed = False

        async def after_receipt(session):
            nonlocal changed
            await persist(session)
            events = session.global_history[-1].mario_events if session.global_history else []
            if not changed and events and events[-1]['type'] == 'skill_result':
                changed = True
                self.bridge.update_fixture_context(replace(self.selection,
                    expected=replace(self.ctx, snapshot_revision='FICT-revision-new')))

        self.factory.library.persist = after_receipt
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertTrue(changed)
        self.assertEqual(self.receipts()[0].execution_status, 'COMPLETED')
        self.assertFalse(self.comments())
        self.assertEqual(self.state.global_history[0].mario_text, '')
        self.assertEqual(self.state.global_history[0].mario_events[-1]['type'], 'skill_result')

    async def test_wrong_trim_with_forged_current_binding_cannot_supply_a_fact(self):
        wrong = replace(self.ctx, identity=replace(self.ctx.identity, trim_id='FICT-trim-B'))
        body = retrieve(self.s, self.lookup, expected=wrong).to_dict()
        body['binding'] = self.ctx.to_dict()
        self.fixture_body = body
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertEqual(self.receipts()[0].result.reason, 'INVALID_EVIDENCE')
        self.assertIn('clarify', self.comments()[0])
        self.assertNotIn('STANDARD', self.comments()[0])

    async def test_changed_identity_and_policy_checked_against_current_not_dispatch_closure(self):
        self.vehicle_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.vehicle_entered.wait(), 3)
        new = replace(self.ctx, identity=replace(self.ctx.identity, trim_id='FICT-trim-B'))
        self.bridge.update_fixture_context(replace(self.selection, expected=new, policy='K2'))
        self.vehicle_gate.set()
        await self.drain()
        receipt = self.receipts()[0]
        self.assertEqual(receipt.current_context, new)
        self.assertEqual(receipt.dispatch_context, self.ctx)
        self.assertEqual(receipt.result.reason, 'CONTEXT_MISMATCH')
        self.assertFalse(self.comments())

    async def test_oversized_and_noncanonical_return_keeps_receipt_not_fact(self):
        for body in ['FICT ' + 'x' * (32 * 1024), {'binding': self.ctx.to_dict(), 'unknown': True}]:
            self.fixture_body = body
            self.responses.append(completion(query=self.lookup))
            self.submit()
            await self.drain()
            self.assertEqual(self.receipts()[-1].execution_status, 'COMPLETED')
            self.assertEqual(self.receipts()[-1].result.status, 'UNRESOLVED')
            self.assertIn('clarify', self.comments()[-1])

    async def test_duplicate_inflight_run_never_starts_a_second_read(self):
        self.vehicle_gate = asyncio.Event()
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await asyncio.wait_for(self.vehicle_entered.wait(), 3)
        with self.assertRaises(ValueError):
            await self.workflow.read(self.bridge.fixture_run, 'Script_6', self.lookup, active=lambda: True)
        self.assertEqual(len(self.vehicle_calls), 1)
        self.vehicle_gate.set()
        await self.drain()
        self.assertEqual(len(self.receipts()), 1)

    async def test_read_in_loaded_but_unselected_script_is_denied(self):
        self.state.jump_to_script('Script_8')
        self.selection = replace(self.selection, case_id='FICT-hold-Script_8')
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertFalse(self.vehicle_calls)
        self.assertFalse(self.comments())
        self.assertFalse(self.state.global_history)

    async def test_owner_script_change_before_dispatch_cannot_execute_old_intent(self):
        persist = self.factory.library.persist
        changed = False

        async def correct_script(session):
            nonlocal changed
            await persist(session)
            events = session.global_history[-1].mario_events if session.global_history else []
            if not changed and events and events[-1]['type'] == 'skill_call':
                changed = True
                session.jump_to_script('Script_8')

        self.factory.library.persist = correct_script
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertTrue(changed)
        self.assertFalse(self.vehicle_calls)
        self.assertFalse(self.comments())
        self.assertFalse(self.workflow.receipts.get(self.bridge.uid))

    async def test_owner_script_change_after_result_retains_receipt_not_commentary(self):
        persist = self.factory.library.persist
        changed = False

        async def correct_script(session):
            nonlocal changed
            await persist(session)
            events = session.global_history[-1].mario_events if session.global_history else []
            if not changed and events and events[-1]['type'] == 'skill_result':
                changed = True
                session.jump_to_script('Script_8')

        self.factory.library.persist = correct_script
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertTrue(changed)
        self.assertEqual(len(self.vehicle_calls), 1)
        self.assertEqual(self.receipts()[0].execution_status, 'COMPLETED')
        self.assertFalse(self.comments())
        self.assertEqual(self.state.global_history[0].mario_text, '')

    async def test_nested_linked_fixture_resource_is_not_an_activation_path(self):
        target = Path(self.tmp.name) / 'target'
        target.mkdir()
        (target / 'child').mkdir()
        link = Path(self.tmp.name) / 'link'
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            await MarioFactory.open(self.bindings, transport=self.vehicle_transport,
                resource_root=link / 'child', reply_version=3, fixture_workflow=self.workflow)

    async def test_transport_failure_has_actual_failed_receipt_and_no_retry(self):
        async def failed_executor(*_):
            raise self.httpx.ReadTimeout('FICT offline failure')

        self.workflow.executor = failed_executor
        self.responses.append(completion(query=self.lookup))
        self.submit()
        await self.drain()
        self.assertEqual(self.receipts()[0].execution_status, 'FAILED')
        self.assertIsNone(self.receipts()[0].result)
        self.assertIn('clarify', self.comments()[0])
        self.assertEqual(len(self.receipts()), 1)
        self.assertEqual(self.state.global_history[0].mario_events[1]['type'], 'skill_result')

    async def test_direct_library_fixture_open_cannot_select_durable_model_budget(self):
        library = self.factory.library
        old = library.client.budget.path
        library.client.budget.path = self.bindings.reports_root / 'mario-qwen-budget.json'
        opened = None
        try:
            with self.assertRaises(ValueError):
                opened = await type(library).open(assets_root=self.bindings.assets_root,
                    store_path=Path(self.tmp.name) / 'rejected.db', log_path=Path(self.tmp.name) / 'rejected.log',
                    client=library.client, validator=library.validator, reply_version=3, fixture_workflow=self.workflow)
        finally:
            library.client.budget.path = old
            if opened is not None:
                await opened.close()
        self.assertFalse((Path(self.tmp.name) / 'rejected.db').exists())
