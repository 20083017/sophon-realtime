"""Actual diagnostic S1/S2 caller paths with explicit synthetic lifecycle hooks."""
import asyncio
from dataclasses import asdict, replace
import json
from pathlib import Path
import tempfile
import unittest

from live import mario_multiturn_process as mt
from live.sophon_live.mario_pending import ClosedSpeechSink, Disposition
from live.tests import test_mario_multiturn_process as h
from live.tests import test_mario_multiturn_observation as witness_tests
from live.tests.test_mario_pending import ManualClock, WorkGate


class PendingSocketTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = h.SocketTests.asyncSetUp
    asyncTearDown = h.SocketTests.asyncTearDown
    serve = h.SocketTests.serve
    recv = h.SocketTests.recv
    send = h.SocketTests.send
    s1_handshake = h.SocketTests.s1_handshake
    input_events = h.SocketTests.input_events
    exercise_s2 = witness_tests.WitnessSocketTests.exercise

    async def peer(self, ws, *, held=False, fault=None, dispatched=None):
        await self.s1_handshake(ws)
        await self.input_events(ws, 1)
        for event in (h.ev('response.created', response={'id':'r1'}),
                      h.ev('response.output_audio_transcript.delta', response_id='r1', delta='synthetic hello'),
                      h.ev('response.done', response={'id':'r1', 'status':'completed'})):
            await self.send(ws, event)
        await self.input_events(ws, 2)
        await self.send(ws, h.ev('response.created', response={'id':'r2'}))
        await self.send(ws, h.call())
        await self.send(ws, h.call())
        if fault:
            await dispatched.wait()
            if fault == 'disconnect':
                await ws.close()
            else:
                event = h.call(arguments='{"task":"conflicting task"}')
                if fault == 'wrong-session': event['session_id'] = 'wrong'
                await self.send(ws, event)
        if held or fault:
            await ws.wait_closed()
            return
        output = await self.recv(ws); create = await self.recv(ws)
        self.assertEqual(output['item']['call_id'], 'call2')
        self.assertEqual(json.loads(output['item']['output'])['actions'], [])
        self.assertEqual(create['type'], 'response.create')
        for event in (h.ev('response.created', response={'id':'r3', 'metadata':create['response']['metadata']}),
                      h.ev('response.output_audio_transcript.delta', response_id='r3', delta='MOCK synthetic answer'),
                      h.ev('response.done', response={'id':'r3', 'status':'completed'})):
            await self.send(ws, event)
        await ws.wait_closed()

    async def run_s1(self, hooks, *, held=False, fault=None, dispatched=None):
        config = await self.serve(lambda ws:self.peer(ws, held=held, fault=fault, dispatched=dispatched))
        return await mt.run(replace(config, pending_mock=True, post_wait_s=2).prepare(), pending_hooks=hooks)

    def hooks(self, stage=None, work=None, sink=None, clock=None):
        return mt.PendingHooks(work=work, speech_sink=sink, clock=clock, on_stage=stage)

    async def test_s1_delayed_filler_speech_backchannel_real_original_slot_and_continuation(self):
        gate = WorkGate(); clock = ManualClock(); sink = ClosedSpeechSink()
        async def stage(kind, owner):
            if kind == 'dispatched':
                await gate.entered.wait(); await clock.armed.wait()
                clock.advance(.6001); await owner._timer
                filler = sink.active
                self.assertIsNotNone(filler)
                speech = await owner.user_speaking(owner.admission)
                self.assertFalse(owner.ack(filler)); self.assertIsNone(sink.active)
                await owner.finalize(speech, Disposition.BACKCHANNEL)
                gate.proceed.set()
        result = await self.run_s1(self.hooks(stage, gate, sink, clock))
        self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
        self.assertEqual(result['producer_version'], 3)
        self.assertEqual(result['pending_operation']['filler_releases'], 1)
        self.assertEqual(result['pending_operation']['progress_slot_writes'], 0)
        self.assertEqual(result['terminal_results_sent'], 1)
        self.assertEqual(result['response_create_sent'], 1)
        slots = [e for e in self.received if e['type'] == 'conversation.item.create']
        self.assertEqual(len(slots), 1)
        self.assertEqual(json.loads(slots[0]['item']['output'])['operation_receipt_id'],
                         result['mock_receipt']['receipt_id'])
        self.assertEqual(result['mock_receipt']['original_input_sha256'], mt.digest('synthetic vehicle query'))
        self.assertEqual(result['mock_receipt']['task_sha256'], mt.digest('synthetic model task'))
        self.assertFalse(result['native_attachment']); self.assertFalse(result['playback_verified'])
        self.assertEqual(result['cleanup_pending'], 0)

    async def test_s1_correction_before_dispatch_zero_execution(self):
        async def stage(kind, owner):
            if kind == 'admitted':
                speech = await owner.user_speaking(owner.admission)
                await owner.finalize(speech, Disposition.CORRECTION)
        result = await self.run_s1(self.hooks(stage), held=True)
        self.assertEqual(result['status'], 'mock-not-started', result['error'])
        self.assertIsNone(result['mock_receipt'])
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertEqual(result['pending_operation']['cleanup_pending'], 0)

    async def test_s1_correction_after_commit_receipt_survives_no_stale_delivery(self):
        async def stage(kind, owner):
            if kind == 'terminal':
                speech = await owner.user_speaking(owner.admission)
                await owner.finalize(speech, Disposition.CORRECTION)
        result = await self.run_s1(self.hooks(stage), held=True)
        self.assertEqual(result['status'], 'held-mock-delivery', result['error'])
        self.assertEqual(result['business_outcome'], 'mock-applied')
        self.assertEqual(result['mock_receipt']['application_count'], 1)
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertEqual(result['response_create_sent'], 0)

    async def test_s1_pending_unknown_and_audio_cancel_never_settle_slot(self):
        for disposition in (Disposition.UNKNOWN, Disposition.AUDIO_CANCEL, Disposition.BUSINESS_CANCEL):
            gate = WorkGate()
            async def stage(kind, owner):
                if kind == 'dispatched':
                    await gate.entered.wait()
                    speech = await owner.user_speaking(owner.admission)
                    await owner.finalize(speech, disposition)
                    self.assertIsNone(owner.receipt)
                    gate.proceed.set()
            result = await self.run_s1(self.hooks(stage, gate), held=True)
            self.assertEqual(result['status'], 'held-mock-delivery', result['error'])
            self.assertEqual(result['terminal_results_sent'], 0)
            self.assertEqual(result['mock_receipt']['application_count'], 1)
            self.assertEqual(result['cleanup_pending'], 0)

    async def test_s1_disconnect_conflict_cross_session_during_pending_fence_and_join(self):
        for fault in ('disconnect', 'conflict', 'wrong-session'):
            dispatched = asyncio.Event(); gate = WorkGate()
            async def stage(kind, owner):
                if kind == 'dispatched':
                    await gate.entered.wait()
                    dispatched.set()
            result = await self.run_s1(self.hooks(stage, gate), fault=fault, dispatched=dispatched)
            self.assertEqual(result['status'], 'failed')
            self.assertIsNone(result['mock_receipt'])
            self.assertEqual(result['terminal_results_sent'], 0)
            self.assertEqual(result['cleanup_pending'], 0)

    async def test_s1_unknown_work_no_terminal_fabrication(self):
        async def unknown(a, commit): return None
        result = await self.run_s1(self.hooks(work=unknown), held=True)
        self.assertEqual(result['status'], 'held-mock-operation', result['error'])
        self.assertEqual(result['pending_operation']['operation'], 'outcome-unknown')
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertIsNone(result['mock_receipt'])

    async def test_optin_required_before_injection_opens_any_connection(self):
        config = await self.serve(self.peer)
        with self.assertRaisesRegex(mt.Error, 'pending-opt-in'):
            await mt.run(config.prepare(), pending_hooks=self.hooks())
        self.assertEqual(self.connections, 0)

    async def test_s2_actual_query_witness_exact_ack_and_independent_filler(self):
        gate = WorkGate(); clock = ManualClock(); sink = ClosedSpeechSink()
        async def stage(kind, owner):
            if kind == 'dispatched':
                await gate.entered.wait(); await clock.armed.wait()
                clock.advance(.6001); await owner._timer
                self.assertIsNotNone(sink.active)
                speech = await owner.user_speaking(owner.admission)
                await owner.finalize(speech, Disposition.BACKCHANNEL)
                gate.proceed.set()
        result, public, engines = await self.exercise_s2(pending_hooks=self.hooks(stage, gate, sink, clock))
        self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
        self.assertEqual(result['pending_operation']['filler_releases'], 1)
        self.assertTrue(result['internal_observation']['exact_ack_joined'])
        self.assertTrue(result['gateway_ack']); self.assertTrue(result['after_result_answer_observed'])
        self.assertEqual(len(engines[0].results), 1)
        self.assertEqual(engines[0].results[0][0], 'native_call')
        self.assertEqual(result['mock_receipt']['original_input_sha256'], mt.digest('synthetic vehicle query'))
        self.assertEqual(result['mock_receipt']['task_sha256'], mt.digest('synthetic delegated task'))
        self.assertEqual(result['terminal_results_sent'], 1)
        slots = [e for e in self.received if e['type'] == 'session.commentary.append']
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]['delegation_id'], next(
            e['delegation']['id'] for e in public if e['type'] == 'session.delegation.created'))
        self.assertNotIn('response.say', {e['type'] for e in self.received})
        self.assertNotIn('synthetic vehicle query', json.dumps(result))

    async def test_s2_correction_after_commit_keeps_receipt_without_commentary(self):
        async def stage(kind, owner):
            if kind == 'terminal':
                speech = await owner.user_speaking(owner.admission)
                await owner.finalize(speech, Disposition.CORRECTION)
        result, public, engines = await self.exercise_s2(pending_hooks=self.hooks(stage))
        self.assertEqual(result['status'], 'held-mock-delivery', result['error'])
        self.assertEqual(result['mock_receipt']['application_count'], 1)
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertEqual(engines[0].results, [])
        self.assertFalse(result['gateway_ack'])
        self.assertEqual(result['cleanup_pending'], 0)


    async def test_s2_duplicate_preserves_one_operation_and_faults_fence_pending(self):
        for fault in ('duplicate', 'conflict', 'wrong-session', 'disconnect'):
            self.tmp = tempfile.TemporaryDirectory(prefix='sophon-pending-s2-fault-')
            self.addCleanup(self.tmp.cleanup)
            gate = WorkGate(); ready = asyncio.Event()
            async def stage(kind, owner):
                if kind == 'dispatched':
                    await gate.entered.wait()
                    ready.set()
                    if fault == 'duplicate': gate.proceed.set()
            result, public, engines = await self.exercise_s2(pending_hooks=self.hooks(stage, gate),
                                                            public_fault=fault, fault_ready=ready)
            if fault == 'duplicate':
                self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
                self.assertEqual(result['duplicate_operations'], 1)
                self.assertEqual(result['mock_receipt']['application_count'], 1)
                self.assertEqual(len(engines[0].results), 1)
            else:
                self.assertEqual(result['status'], 'failed')
                self.assertIsNone(result['mock_receipt'])
                self.assertEqual(result['terminal_results_sent'], 0)
                self.assertEqual(engines[0].results, [])
            self.assertEqual(result['cleanup_pending'], 0)

    async def test_s2_disconnect_after_commit_retains_receipt_without_terminal_slot(self):
        ready = asyncio.Event()
        async def stage(kind, owner):
            if kind == 'terminal': ready.set()
        result, public, engines = await self.exercise_s2(pending_hooks=self.hooks(stage),
                                                        public_fault='disconnect', fault_ready=ready)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['business_outcome'], 'mock-applied')
        self.assertEqual(result['mock_receipt']['application_count'], 1)
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertEqual(engines[0].results, [])
        self.assertEqual(result['cleanup_pending'], 0)


    async def test_optin_without_injection_is_closed_and_default_wire_roundtrip(self):
        result = await self.run_s1(None)
        self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
        self.assertFalse(result['synthetic_injection'])
        self.assertEqual(result['disposition_source'], 'none')
        self.assertEqual(result['pending_operation']['filler_releases'], 0)
        self.assertEqual(result['terminal_results_sent'], 1)

    async def test_optin_cancellation_persists_receipt_after_join_without_terminal(self):
        config = await self.serve(lambda ws:self.peer(ws, held=True))
        config = replace(config, pending_mock=True)
        snapshots = []
        def observe(stage, data):
            if stage == 'mock-applied': asyncio.current_task().cancel()
            if stage == 'closed': snapshots.append(data)
        report = Path(self.tmp.name)/'pending-cancelled.json'
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.to_thread(mt.execute, config, report, event_observer=observe)
        saved = json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(saved['producer_version'], 3)
        self.assertEqual(saved['mock_receipt']['receipt_id'], snapshots[0]['receipt_id'])
        self.assertEqual(saved['terminal_results_sent'], 0)
        self.assertEqual(saved['cleanup_pending'], 0)
        self.assertTrue(saved['pending_operation']['closed'])
        self.assertEqual(saved['pending_operation']['operation'], 'applied')


    async def test_default_report_and_wire_remain_version2_without_owner(self):
        config = await self.serve(self.peer)
        result = await mt.run(config.prepare())
        self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
        self.assertEqual(result['producer_version'], 2)
        self.assertNotIn('pending_operation', result)
        self.assertNotIn('synthetic_injection', result)
        self.assertEqual(result['terminal_results_sent'], 1)

    async def test_unverified_result_after_commit_keeps_receipt_without_terminal(self):
        async def conflict(a, commit): return replace(commit(), after_revision=99)
        result = await self.run_s1(self.hooks(work=conflict), held=True)
        self.assertEqual(result['status'], 'held-mock-operation', result['error'])
        self.assertEqual(result['mock_receipt']['after_revision'], 1)
        self.assertEqual(result['business_outcome'], 'mock-applied')
        self.assertEqual(result['terminal_results_sent'], 0)
        self.assertEqual(result['pending_operation']['error'], 'mock-work-or-terminal-rejected')

    async def test_pending_config_is_strict_optin_no_callback_json(self):
        packet = h.SyntheticPacket(self.tmp.name)
        path = packet.root/'config.json'
        for value in (0, 1, None, 'true', {}, []):
            h.dump(path, dict(asdict(packet.config), pending_mock=value))
            with self.assertRaisesRegex(mt.Error, 'invalid-pending-opt-in'):
                mt.Config.from_file(path)
        h.dump(path, dict(asdict(packet.config), pending_mock=True, disposition='backchannel'))
        with self.assertRaisesRegex(mt.Error, 'unknown-config-field'):
            mt.Config.from_file(path)
        h.dump(path, dict(asdict(packet.config), pending_mock=True))
        self.assertTrue(mt.Config.from_file(path).pending_mock)
        self.assertEqual(self.connections, 0)


if __name__ == '__main__': unittest.main()
