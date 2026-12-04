"""Deterministic CLOSED mock lifecycle/speech races; no native audio evidence."""
import asyncio
from dataclasses import replace
import unittest

from live.sophon_live.mario_mock import MockMario, MockError
from live.sophon_live.mario_pending import (
    ClosedSpeechSink, Disposition, PendingError, PendingMockOperation,
)
from live.tests.test_mario_mock import admission


class ManualClock:
    def __init__(self):
        self.value = 10.0
        self.waiters = []
        self.armed = asyncio.Event()

    def now(self):
        return self.value

    async def wait_until(self, deadline):
        future = asyncio.get_running_loop().create_future()
        self.waiters.append((deadline, future))
        self.armed.set()
        if self.value >= deadline:
            future.set_result(None)
        await future

    def advance(self, seconds):
        assert seconds >= 0
        self.value += seconds
        for deadline, future in self.waiters:
            if self.value >= deadline and not future.done():
                future.set_result(None)


class WorkGate:
    def __init__(self):
        self.entered = asyncio.Event()
        self.proceed = asyncio.Event()

    async def __call__(self, request, commit):
        self.request = request
        self.commit = commit
        self.entered.set()
        await self.proceed.wait()
        return commit()


class PendingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = ManualClock()
        self.sink = ClosedSpeechSink()
        self.mock = MockMario('session1')
        self.current = True
        self.owner = PendingMockOperation(self.mock, clock=self.clock, speech_sink=self.sink,
                                          is_current=lambda _: self.current)
        self.a = admission()
        self.owner.admit(self.a, deadline=30.0)
        self.sent = []

    async def asyncTearDown(self):
        await self.owner.close()
        self.assertEqual(self.owner.metadata()['cleanup_pending'], 0)
        self.assertIsNone(self.sink.active)

    async def terminal(self, receipt, delivery, eligible):
        self.assertTrue(eligible())
        self.assertIsNone(self.sink.active)
        self.sent.append((receipt, delivery))

    async def pending(self, work=None):
        gate = work or WorkGate()
        self.assertTrue(self.owner.dispatch(gate))
        await gate.entered.wait()
        await self.clock.armed.wait()
        return gate

    async def expiry(self):
        self.clock.advance(self.clock.waiters[0][0] - self.clock.now())
        await self.owner._timer

    async def test_backchannel_preserves_pending_and_original_input_task(self):
        gate = await self.pending()
        speech = await self.owner.user_speaking(self.a)
        self.assertEqual(self.owner.metadata()['speech'], 'held')
        self.assertIsNone(self.mock.receipt)
        self.assertTrue(await self.owner.finalize(speech, Disposition.BACKCHANNEL))
        gate.proceed.set()
        receipt = await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))
        self.assertEqual(gate.request.original_input, self.a.original_input)
        self.assertNotEqual(receipt.original_input_sha256, receipt.task_sha256)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.mock.application_count, 1)

    async def test_unknown_finalized_intent_holds_terminal_without_keyword_inference(self):
        gate = await self.pending()
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.UNKNOWN)
        gate.proceed.set()
        self.assertIsNotNone(await self.owner.wait())
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertEqual(self.sent, [])
        with self.assertRaises(PendingError):
            await self.owner.finalize(speech, '嗯')

    async def test_correction_before_dispatch_zero_execution_and_no_word_deduplication(self):
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.CORRECTION)
        self.assertFalse(self.owner.dispatch())
        self.assertEqual(self.mock.application_count, 0)
        self.assertFalse(await self.owner.release(self.terminal))
        with self.assertRaisesRegex(PendingError, 'one-admission'):
            self.owner.admit(replace(self.a, operation_id='new'), deadline=30)
        self.assertFalse(self.owner.admit(self.a, deadline=30))

    async def test_commit_then_correction_retains_exact_immutable_receipt(self):
        self.owner.dispatch()
        receipt = await self.owner.wait()
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.CORRECTION)
        self.assertIs(self.owner.receipt, receipt)
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertEqual(self.mock.revision, 1)
        self.assertFalse(self.owner.record_terminal(self.a, receipt))

    async def test_audio_cancel_does_not_cancel_business_or_invent_terminal(self):
        gate = await self.pending()
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.AUDIO_CANCEL)
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertIsNone(self.owner.receipt)
        gate.proceed.set()
        self.assertIsNotNone(await self.owner.wait())
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertFalse(self.owner.metadata()['business_cancel_intent'])

    async def test_business_cancel_after_dispatch_preserves_pending_then_receipt(self):
        gate = await self.pending()
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.BUSINESS_CANCEL)
        self.assertTrue(self.owner.metadata()['business_cancel_intent'])
        self.assertEqual(self.owner.metadata()['operation'], 'pending')
        self.assertFalse(await self.owner.release(self.terminal))
        gate.proceed.set()
        self.assertIsNotNone(await self.owner.wait())
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_unstarted_business_cancel_does_not_dispatch(self):
        speech = await self.owner.user_speaking(self.a)
        await self.owner.finalize(speech, Disposition.BUSINESS_CANCEL)
        self.assertFalse(self.owner.dispatch())
        self.assertEqual(self.mock.application_count, 0)

    async def test_wrong_session_identity_revision_and_conflicting_admission_reject(self):
        for changes in ({'session_id':'session2'}, {'generation':3}, {'expected_revision':1},
                        {'input_sha256':'2'*64}, {'original_input':'changed'}, {'model_task':'changed'},
                        {'public_owner_id':'wrong'}, {'source_ids':('wrong',)}):
            with self.subTest(changes=changes):
                with self.assertRaises(PendingError):
                    await self.owner.user_speaking(replace(self.a, **changes))
                with self.assertRaises((PendingError, MockError)):
                    self.owner.admit(replace(self.a, **changes), deadline=30)
        self.assertEqual(self.mock.application_count, 0)

    async def test_late_conflicting_cross_session_and_duplicate_terminal(self):
        self.owner.dispatch()
        receipt = await self.owner.wait()
        for a, r in ((replace(self.a, session_id='session2'), receipt),
                     (replace(self.a, expected_revision=1), receipt),
                     (self.a, replace(receipt, after_revision=99))):
            with self.assertRaises(PendingError):
                self.owner.record_terminal(a, r)
        self.assertIs(self.owner.receipt, receipt)
        self.assertFalse(self.owner.record_terminal(self.a, receipt))
        self.assertTrue(await self.owner.release(self.terminal))
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertEqual(len(self.sent), 1)

    async def test_context_rechecked_at_dispatch(self):
        self.current = False
        self.assertFalse(self.owner.dispatch())
        self.assertEqual(self.mock.application_count, 0)

    async def test_revision_change_before_commit_prevents_application(self):
        gate = await self.pending()
        self.mock.revision = 1
        gate.proceed.set()
        self.assertIsNone(await self.owner.wait())
        self.assertEqual(self.mock.application_count, 0)
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_deadline_after_terminal_keeps_receipt_without_handoff(self):
        self.owner.dispatch()
        receipt = await self.owner.wait()
        self.clock.advance(21)
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertIs(self.owner.receipt, receipt)

    async def test_unknown_result_does_not_settle_slot(self):
        async def unknown(a, commit):
            return None
        self.owner.dispatch(unknown)
        self.assertIsNone(await self.owner.wait())
        self.assertEqual(self.owner.metadata()['operation'], 'outcome-unknown')
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_600ms_once_independent_filler_then_flush_before_terminal(self):
        gate = await self.pending()
        self.clock.advance(.599)
        self.assertIsNone(self.sink.active)
        self.clock.advance(.0011)
        await self.owner._timer
        filler = self.sink.active
        self.assertEqual(filler.kind, 'interim_filler')
        self.assertTrue(self.owner.ack(filler))
        gate.proceed.set()
        await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))
        final = self.sent[0][1]
        self.assertNotEqual(filler.delivery_id, final.delivery_id)
        self.assertNotEqual(filler.audio_generation, final.audio_generation)
        self.assertFalse(self.owner.ack(filler))
        self.assertEqual(self.sink.max_active, 1)
        self.assertEqual(self.owner.metadata()['filler_releases'], 1)
        self.assertEqual(self.owner.metadata()['progress_slot_writes'], 0)
        self.assertEqual(len(self.clock.waiters), 1)

    async def test_terminal_first_at_exact_deadline_cancels_filler(self):
        gate = await self.pending()
        self.clock.value = self.clock.waiters[0][0]  # Same deadline, work scheduled first.
        gate.proceed.set()
        await self.owner.wait()
        self.clock.advance(0)
        self.assertTrue(await self.owner.release(self.terminal))
        self.assertEqual(self.owner.metadata()['filler_releases'], 0)
        self.assertIsNone(self.sink.active)

    async def test_expiry_first_at_deadline_then_terminal_flushes(self):
        gate = await self.pending()
        await self.expiry()
        self.assertIsNotNone(self.sink.active)
        gate.proceed.set()
        await self.owner.wait()
        await self.owner.release(self.terminal)
        self.assertIsNone(self.sink.active)
        self.assertEqual(len(self.sent), 1)

    async def test_speech_flush_and_late_ack_cannot_restore_filler(self):
        gate = await self.pending()
        await self.expiry()
        filler = self.sink.active
        speech = await self.owner.user_speaking(self.a)
        self.assertIsNone(self.sink.active)
        self.assertFalse(self.owner.ack(filler))
        await self.owner.finalize(speech, Disposition.BACKCHANNEL)
        self.assertIsNone(self.sink.active)
        gate.proceed.set()
        await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))

    async def test_missing_independent_capability_no_result_slot_fallback(self):
        self.owner.speech_sink = None
        gate = await self.pending()
        await self.expiry()
        self.assertEqual(self.owner.metadata()['filler'], 'unavailable')
        self.assertEqual(self.sent, [])
        self.assertEqual(self.owner.metadata()['progress_slot_writes'], 0)
        gate.proceed.set()
        await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))

    async def test_unknown_speech_at_expiry_holds_filler_without_rearm(self):
        gate = await self.pending()
        await self.owner.user_speaking(self.a)
        self.clock.advance(.6)
        self.assertEqual(self.owner.metadata()['filler_releases'], 0)
        gate.proceed.set()
        await self.owner.wait()
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_stale_finalized_token_cannot_restore_rights(self):
        gate = await self.pending()
        first = await self.owner.user_speaking(self.a)
        second = await self.owner.user_speaking(self.a)
        with self.assertRaises(PendingError):
            await self.owner.finalize(first, Disposition.BACKCHANNEL)
        await self.owner.finalize(second, Disposition.CORRECTION)
        third = await self.owner.user_speaking(self.a)
        await self.owner.finalize(third, Disposition.BACKCHANNEL)
        gate.proceed.set()
        await self.owner.wait()
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_close_joins_cancellation_suppressing_work_and_fences_late_commit(self):
        entered = asyncio.Event(); cancelled = asyncio.Event(); finish = asyncio.Event()
        async def work(a, commit):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                await finish.wait()
                with self.assertRaises(PendingError): commit()
                return None
        self.owner.dispatch(work)
        await entered.wait()
        closer = asyncio.create_task(self.owner.close())
        await cancelled.wait()
        self.assertFalse(closer.done())
        finish.set()
        await closer
        self.assertEqual(self.mock.application_count, 0)

    async def test_cancel_suppressing_filler_cannot_become_audible_after_correction(self):
        entered = asyncio.Event(); cancelled = asyncio.Event(); finish = asyncio.Event()
        class LateSink(ClosedSpeechSink):
            async def start(sink, delivery, eligible):
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    await finish.wait()
                    return await super().start(delivery, eligible)
        self.sink = LateSink(); self.owner.speech_sink = self.sink
        gate = await self.pending()
        self.clock.advance(.6)
        await entered.wait()
        speaker = asyncio.create_task(self.owner.user_speaking(self.a))
        await cancelled.wait()
        self.assertIsNone(self.sink.active)
        finish.set(); speech = await speaker
        await self.owner.finalize(speech, Disposition.CORRECTION)
        gate.proceed.set(); await self.owner.wait()
        self.assertEqual(self.sink.max_active, 0)
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_close_joins_cancel_suppressing_terminal_and_retires_token(self):
        entered = asyncio.Event(); cancelled = asyncio.Event(); finish = asyncio.Event()
        deliveries = []
        async def callback(receipt, delivery, eligible):
            deliveries.append(delivery); entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set(); await finish.wait()
                self.assertFalse(eligible())
        self.owner.dispatch(); receipt = await self.owner.wait()
        releasing = asyncio.create_task(self.owner.release(callback))
        await entered.wait()
        closer = asyncio.create_task(self.owner.close())
        await cancelled.wait()
        self.assertFalse(closer.done()); self.assertFalse(self.owner.ack(deliveries[0]))
        finish.set(); await closer
        await asyncio.gather(releasing, return_exceptions=True)
        self.assertIs(self.owner.receipt, receipt)
        self.assertFalse(await self.owner.release(self.terminal))


    async def test_backchannel_before_deadline_retains_original_single_timer(self):
        gate = await self.pending()
        speech = await self.owner.user_speaking(self.a)
        self.clock.advance(.2)
        await self.owner.finalize(speech, Disposition.BACKCHANNEL)
        self.clock.advance(.4001)
        await self.owner._timer
        self.assertEqual(self.owner.metadata()['filler_releases'], 1)
        self.assertEqual(len(self.clock.waiters), 1)
        gate.proceed.set(); await self.owner.wait()

    async def test_terminal_flushes_filler_even_before_release(self):
        gate = await self.pending()
        await self.expiry()
        gate.proceed.set(); await self.owner.wait()
        self.assertIsNone(self.sink.active)

    async def test_speech_cancels_and_joins_inflight_terminal_callback(self):
        entered = asyncio.Event(); cancelled = asyncio.Event(); finish = asyncio.Event()
        async def callback(receipt, delivery, eligible):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set(); await finish.wait()
                self.assertFalse(eligible())
        self.owner.dispatch(); await self.owner.wait()
        releasing = asyncio.create_task(self.owner.release(callback))
        await entered.wait()
        speaking = asyncio.create_task(self.owner.user_speaking(self.a))
        try:
            await asyncio.wait_for(cancelled.wait(), 1)
        finally:
            finish.set()
        speech = await speaking
        await self.owner.finalize(speech, Disposition.BACKCHANNEL)
        await asyncio.gather(releasing, return_exceptions=True)
        self.assertFalse(await self.owner.release(self.terminal))

    async def test_context_and_revision_rechecked_at_expiry_and_release(self):
        gate = await self.pending()
        self.current = False
        await self.expiry()
        self.assertEqual(self.owner.metadata()['filler_releases'], 0)
        self.current = True
        gate.proceed.set(); receipt = await self.owner.wait()
        self.mock.revision = 2
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertIs(self.owner.receipt, receipt)

    async def test_dispatch_deadline_expiry_has_zero_execution_and_zero_timer(self):
        self.clock.advance(20)
        self.assertFalse(self.owner.dispatch())
        self.assertIsNone(self.owner._timer)
        self.assertEqual(self.mock.application_count, 0)


    async def test_double_commit_is_same_receipt_one_application(self):
        async def work(a, commit):
            first = commit()
            self.assertIs(commit(), first)
            return first
        self.owner.dispatch(work)
        await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))
        self.assertEqual(self.mock.application_count, 1)
        self.assertEqual(len(self.sent), 1)

    async def test_terminal_callback_failure_not_retried_or_reported_as_handoff(self):
        async def fail(receipt, delivery, eligible):
            raise ValueError('synthetic failure')
        self.owner.dispatch(); receipt = await self.owner.wait()
        with self.assertRaises(ValueError): await self.owner.release(fail)
        self.assertFalse(await self.owner.release(self.terminal))
        self.assertEqual(self.owner.metadata()['terminal_decision'], 'callback-failed-or-cancelled')
        self.assertIs(self.owner.receipt, receipt)

    async def test_repeated_close_cancellation_waits_for_owned_cleanup_then_propagates(self):
        entered = asyncio.Event(); cancelled = asyncio.Event(); finish = asyncio.Event()
        async def work(a, commit):
            entered.set()
            try: await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set(); await finish.wait()
                return None
        self.owner.dispatch(work); await entered.wait()
        closer = asyncio.create_task(self.owner.close())
        await cancelled.wait()
        closer.cancel(); closer.cancel()
        self.assertFalse(closer.done())
        finish.set()
        with self.assertRaises(asyncio.CancelledError): await closer
        self.assertEqual(self.owner.metadata()['cleanup_pending'], 0)

    async def test_unknown_capability_is_not_qualified_by_its_name(self):
        class Unqualified:
            capability = ClosedSpeechSink.capability
            async def start(sink, *_): self.fail('unqualified sink called')
        self.owner.speech_sink = Unqualified()
        gate = await self.pending(); await self.expiry()
        self.assertEqual(self.owner.metadata()['filler'], 'unavailable')
        gate.proceed.set(); await self.owner.wait()


    async def test_failed_filler_callback_flushes_and_retires_its_lease(self):
        deliveries = []
        class BrokenSink(ClosedSpeechSink):
            async def start(sink, delivery, eligible):
                deliveries.append(delivery)
                await super().start(delivery, eligible)
                raise ValueError('synthetic callback failure')
        self.sink = BrokenSink(); self.owner.speech_sink = self.sink
        gate = await self.pending(); await self.expiry()
        self.assertFalse(self.owner.ack(deliveries[0]))
        self.assertIsNone(self.sink.active)
        self.assertEqual(self.owner.metadata()['filler'], 'sink-failed')
        gate.proceed.set(); await self.owner.wait()
        self.assertTrue(await self.owner.release(self.terminal))


if __name__ == '__main__': unittest.main()
