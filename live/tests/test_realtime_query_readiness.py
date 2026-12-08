"""Actual Realtime input/guard ordering with controlled ASR and memory transport."""
import asyncio
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from live.sophon_live import realtime
from live.tests.test_mario_integration import MemoryEngine, MemoryWS


QUERY = 'My fictional vehicle is a blue comet.'
CORRECTION = 'My fictional vehicle is a green kite.'
TOOL = {'type': 'function', 'name': 'lookup', 'parameters': {
    'type': 'object', 'properties': {'vehicle': {'type': 'string'}},
    'required': ['vehicle'], 'additionalProperties': False}}


def proposal(cid='call_synthetic', vehicle='comet'):
    return {'t': 'tool_call', 'name': 'lookup', 'call_id': cid,
            'arguments': {'vehicle': vehicle}}


class TranscriptWS(MemoryWS):
    def __init__(self):
        super().__init__()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.failure = None

    async def send(self, raw):
        if json.loads(raw)['type'] == 'conversation.item.input_audio_transcription.completed':
            self.entered.set()
            await self.release.wait()
            if self.failure is not None:
                raise self.failure
        await super().send(raw)


class RealtimeQueryReadinessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        with patch.object(realtime.backend, 'MODEL', ''), patch.dict(
                os.environ, {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': '0'}):
            self.s = realtime.RealtimeSession(MemoryWS(), SimpleNamespace(),
                lambda pcm: QUERY, asyncio.Lock(), lambda pcm, source, target: pcm, 'synthetic')
        self.s.engine = MemoryEngine()
        self.s.engine.cfg = {'extra_body': {'tools': [TOOL]}}
        self.s.cfg['tools'] = [TOOL]
        self.s.cfg['audio']['input']['transcription'] = {'model': 'synthetic'}
        self.entered = asyncio.Queue()
        self.workers = []
        self.wait_entered = asyncio.Event()
        self.expire_wait = False
        self.expire_release = asyncio.Event()
        self.wait_bounds = []
        loop = asyncio.get_running_loop()

        def submit(executor, fn, samples):
            self.assertIsNone(executor)
            self.assertIs(fn, self.s.asr)
            future = loop.create_future()
            self.workers.append(future)
            self.entered.put_nowait(future)
            return future

        # Observe the actual query wait. Only explicit timeout tests shorten its
        # scheduling; neither resource futures nor guard logic are replaced.
        self.real_wait, self.real_wait_for = asyncio.wait, asyncio.wait_for

        async def wait_for(awaitable, timeout):
            if timeout == 15:
                self.wait_entered.set()
            if timeout == 2.5:
                self.wait_bounds.append(timeout)
                self.wait_entered.set()
                if self.expire_wait:
                    await self.expire_release.wait()
                    timeout = 0
            return await self.real_wait_for(awaitable, timeout)

        async def wait(futures, *, timeout=None, return_when=asyncio.ALL_COMPLETED):
            if timeout == 2.5 and not self.s.closed:
                self.wait_bounds.append(timeout)
                self.wait_entered.set()
                if self.expire_wait:
                    await self.expire_release.wait()
                    timeout = 0
            return await self.real_wait(futures, timeout=timeout, return_when=return_when)

        for target, name, value in ((loop, 'run_in_executor', submit),
                                    (asyncio, 'wait_for', wait_for), (asyncio, 'wait', wait),
                                    (realtime, 'GROUND', True)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def asyncTearDown(self):
        for future in self.workers:
            if not future.done():
                future.set_result(QUERY)
        if isinstance(self.s.ws, TranscriptWS):
            self.s.ws.release.set()
        await self.real_wait_for(self.s.close(), 3)
        await self.s.close()
        self.assertTrue(self.s.engine.closed)
        self.assertTrue(all(t.done() for t in self.s.tasks + self.s.asr_tasks))
        self.assertFalse(self.s._asr_workers)
        self.assertFalse(self.s.asr_lock.locked())
        self.assertFalse([t for t in asyncio.all_tasks() if t is not asyncio.current_task()])

    async def waiting(self):
        entered = asyncio.create_task(self.wait_entered.wait())
        drained = asyncio.create_task(self.s._tool_queue.join())
        try:
            done, _ = await self.real_wait((entered, drained), timeout=1,
                                          return_when=asyncio.FIRST_COMPLETED)
            self.assertIn(entered, done, 'proposal finished without waiting for input readiness')
            self.assertFalse(drained.done(), 'proposal must remain pending at the readiness barrier')
            self.assertFalse(self.s.calls)
            self.assertFalse(self.s.engine.results)
        finally:
            for task in (entered, drained):
                task.cancel()
            await asyncio.gather(entered, drained, return_exceptions=True)

    async def cut(self, size=3200):
        task = self.s._cut_user(np.zeros(size, np.float32))
        self.assertIsNotNone(task)
        worker = await self.real_wait_for(self.entered.get(), 1)
        return task, worker

    async def drain(self):
        await self.real_wait_for(self.s._tool_queue.join(), 1)

    def published(self):
        return [e for e in self.s.ws.events if e['type'] == 'response.function_call_arguments.done']

    def unavailable(self):
        self.assertFalse(self.published())
        self.assertFalse(self.s.calls)
        self.assertEqual(len(self.s.engine.results), 1)
        self.assertIn('current caller query is unavailable', self.s.engine.results[0][1])

    async def test_proposal_before_asr_creation_waits_for_its_input(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        self.s._queue_tool(proposal())  # pending identity remains deduplicated
        await self.waiting()
        self.assertIsNone(self.s._inputs[item]['task'])
        self.assertEqual(self.wait_bounds, [], 'mid-speech must not start the ASR readiness timer')
        task, worker = await self.cut()
        self.assertFalse(self.published())
        worker.set_result(QUERY)
        await task
        await self.drain()
        self.assertEqual(self.s._inputs[item]['status'], 'available')
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual([e['call_id'] for e in self.published()], ['call_synthetic'])
        types = [e['type'] for e in self.s.ws.events]
        self.assertLess(types.index('conversation.item.input_audio_transcription.completed'),
                        types.index('response.function_call_arguments.done'))
        self.assertFalse(self.s.engine.results)
        self.assertEqual(self.wait_bounds, [2.5])

    async def test_transcript_delivery_precedes_tool_publication(self):
        self.s.ws = TranscriptWS()
        item = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.s._queue_tool(proposal())
        await self.waiting()
        self.assertFalse(self.published())
        self.assertFalse(self.s._inputs[item]['ready'].is_set())
        self.s.ws.release.set()
        await task
        await self.drain()
        self.assertEqual(self.s.ws.events[0]['item_id'], item)
        self.assertEqual(len(self.published()), 1)

    async def test_transcription_disabled_still_settles_successful_asr(self):
        self.s.cfg['audio']['input']['transcription'] = None
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await task
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(len(self.published()), 1)
        self.assertFalse(any(e['type'].endswith('transcription.completed') for e in self.s.ws.events))

    async def test_missing_asr_settles_precreation_wait_unavailable(self):
        item = self.s._user()
        self.s.asr = None
        self.s._queue_tool(proposal())
        await self.waiting()
        self.assertIsNone(self.s._cut_user())
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.unavailable()

    async def test_short_audio_settles_unavailable_without_worker(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task = self.s._cut_user(np.zeros(1600, np.float32))
        await task
        await self.drain()
        self.assertFalse(self.workers)
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.unavailable()

    async def test_empty_asr_settles_unavailable(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task, worker = await self.cut()
        worker.set_result('  ')
        await task
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s.heard, [])
        self.unavailable()

    async def test_failed_asr_settles_unavailable_without_private_error(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task, worker = await self.cut()
        worker.set_exception(ValueError('SYNTHETIC_PRIVATE_FAILURE'))
        await task
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertIsNone(self.s._inputs[item]['text'])
        self.assertNotIn('SYNTHETIC_PRIVATE_FAILURE', json.dumps(self.s.ws.events + self.s.engine.results))
        self.unavailable()

    async def test_failed_transcript_publication_is_not_available(self):
        self.s.ws = TranscriptWS()
        self.s.ws.failure = RuntimeError('SYNTHETIC_PRIVATE_FAILURE')
        item = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.s._queue_tool(proposal())
        await self.waiting()
        self.s.ws.release.set()
        await task
        await self.drain()
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s.heard, [])
        self.unavailable()

    async def test_cancelled_transcript_publication_is_not_available(self):
        self.s.ws = TranscriptWS()
        item = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.s._queue_tool(proposal())
        await self.waiting()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await self.drain()
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s.heard, [])
        self.unavailable()

    async def test_cancel_before_asr_starts_settles_barrier(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task = self.s._cut_user(np.zeros(3200, np.float32))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertFalse(self.workers)
        self.unavailable()

    async def test_cancelled_asr_keeps_worker_lock_until_resource_returns(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        task, worker = await self.cut()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await self.drain()
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertTrue(self.s.asr_lock.locked())
        self.assertFalse(worker.cancelled())
        self.assertIn(worker, self.s._asr_workers)
        self.unavailable()
        released = asyncio.Event()
        worker.add_done_callback(lambda _: released.set())
        worker.set_result(QUERY)
        await self.real_wait_for(released.wait(), 1)
        self.assertFalse(self.s.asr_lock.locked())
        self.assertFalse(self.s._asr_workers)
        self.assertEqual(self.s.heard, [])

    async def test_stuck_endpoint_is_bounded_through_actual_worker(self):
        self.s._user('synthetic_old')
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await task
        item = self.s._user()
        timeout = asyncio.timeout
        deadline = timeout(None)
        with patch.object(asyncio, 'timeout', lambda value: deadline if value == 15 else timeout(value)):
            self.s._queue_tool(proposal())
            await self.waiting()
            deadline.reschedule(asyncio.get_running_loop().time())
            await self.drain()
        self.assertFalse(self.published())
        self.assertFalse(self.s.engine.results)
        self.assertEqual(self.wait_bounds, [])
        self.assertFalse(self.s._inputs[item]['endpoint'].is_set())
        errors = [e['error']['code'] for e in self.s.ws.events if e['type'] == 'error']
        self.assertEqual(errors, ['input_endpoint_timeout'])
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await task
        self.s._queue_tool(proposal())
        await self.drain()
        self.assertFalse(self.published())

    async def test_standalone_guard_has_a_bounded_endpoint_wait(self):
        self.s._user()
        wait_for = asyncio.wait_for
        async def expire_endpoint(awaitable, timeout):
            return await wait_for(awaitable, .01 if timeout == 15 else timeout)
        with patch.object(asyncio, 'wait_for', expire_endpoint):
            rejected = await self.real_wait_for(self.s._guard(proposal()), 1)
        self.assertTrue(rejected)
        self.assertFalse(self.published())
        self.assertEqual(self.wait_bounds, [])
        self.assertEqual(self.s.ws.events[-1]['error']['code'], 'input_endpoint_timeout')

    async def test_timeout_does_not_cancel_asr_or_accept_undelivered_text(self):
        self.s.ws = TranscriptWS()
        item = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.expire_wait = True
        self.s._queue_tool(proposal())
        await self.waiting()
        self.expire_release.set()
        await self.drain()
        self.assertFalse(task.done())
        self.assertFalse(task.cancelling())
        self.assertFalse(self.s._inputs[item]['ready'].is_set())
        self.unavailable()
        self.s.ws.release.set()
        await task
        self.assertEqual(self.s._inputs[item]['status'], 'available')
        self.assertFalse(self.published())

    async def test_superseded_precreation_guard_is_drained_before_new_input(self):
        old_item = self.s._user()
        self.s._queue_tool(proposal('call_old'))
        await self.waiting()
        old_guard = self.s._guard_task
        self.s._user('synthetic_correction')
        await self.drain()
        self.assertTrue(old_guard.done())
        self.assertTrue(self.s._inputs[old_item]['ready'].is_set())
        self.assertFalse(self.s.engine.results)
        self.wait_entered.clear()
        self.s._queue_tool(proposal('call_new', 'kite'))
        await self.waiting()
        task, worker = await self.cut()
        worker.set_result(CORRECTION)
        await task
        await self.drain()
        self.assertEqual([e['call_id'] for e in self.published()], ['call_new'])
        self.assertNotIn('call_old', self.s.calls)

    async def test_close_settles_precreation_input_and_drains_waiter(self):
        item = self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        guard = self.s._guard_task
        await self.real_wait_for(self.s.close(), 1)
        self.assertTrue(guard.done())
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.assertFalse(self.published())
        self.assertFalse(self.s.engine.results)

    async def test_loaded_contract_is_revalidated_after_precreation_wait(self):
        self.s._user()
        self.s._queue_tool(proposal())
        await self.waiting()
        self.s.engine.cfg = {'extra_body': {'tools': []}}
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await task
        await self.drain()
        self.assertFalse(self.published())
        self.assertFalse(self.s.calls)
        self.assertIn('advertised tool contract changed', self.s.engine.results[0][1])

    async def test_current_query_not_earlier_turn_is_used_for_grounding(self):
        self.s._user('synthetic_old')
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await task
        self.s._user('synthetic_current')
        self.s._queue_tool(proposal())
        await self.waiting()
        task, worker = await self.cut()
        worker.set_result(CORRECTION)
        await task
        await self.drain()
        self.assertFalse(self.published())
        self.assertFalse(self.s.calls)
        self.assertEqual(self.s.heard, [QUERY, CORRECTION])
        self.assertIn('NOT EXECUTED', self.s.engine.results[0][1])
        self.assertNotIn('query is unavailable', self.s.engine.results[0][1])

    async def test_strict_schema_rejects_before_waiting(self):
        self.s._user()
        event = proposal()
        event['arguments'] = '{"vehicle":"comet","vehicle":"kite"}'
        self.s._queue_tool(event)
        await self.drain()
        self.assertEqual(self.wait_bounds, [])
        self.assertFalse(self.published())
        self.assertEqual(len(self.s.engine.results), 1)

    async def test_legacy_handmade_record_keeps_existing_task_wait(self):
        item = self.s._user()
        record = self.s._inputs[item]
        record.pop('ready')
        task, worker = await self.cut()
        self.s._queue_tool(proposal())
        await self.waiting()
        worker.set_result(QUERY)
        await task
        await self.drain()
        self.assertEqual(len(self.published()), 1)

    async def test_timeout_leaves_pending_worker_and_its_lock_owned(self):
        item = self.s._user()
        task, worker = await self.cut()
        self.expire_wait = True
        self.s._queue_tool(proposal())
        await self.waiting()
        self.expire_release.set()
        await self.drain()
        self.unavailable()
        self.assertIn('asr_readiness_timeout', [e['error']['code'] for e in self.s.ws.events if e['type'] == 'error'])
        self.assertFalse(task.done())
        self.assertFalse(task.cancelling())
        self.assertFalse(worker.done())
        self.assertIn(worker, self.s._asr_workers)
        self.assertTrue(self.s.asr_lock.locked())
        self.assertFalse(self.s._inputs[item]['ready'].is_set())
        worker.set_result(QUERY)
        await task
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertFalse(self.published())

    async def test_transcript_disconnect_never_commits_available_evidence(self):
        self.s.ws = TranscriptWS()
        self.s.ws.failure = realtime.websockets.ConnectionClosed(None, None)
        item = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.s._queue_tool(proposal())
        await self.waiting()
        self.s.ws.release.set()
        await task
        await self.drain()
        self.assertTrue(self.s.closed)
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.assertEqual(self.s.heard, [])
        self.assertFalse(self.published())
        self.assertFalse(self.s.engine.results)

    async def test_asr_task_capacity_settles_without_launching_another_task(self):
        self.s._user('synthetic_first')
        first = self.s._cut_user(np.zeros(3200, np.float32))
        self.s._user('synthetic_second')
        second = self.s._cut_user(np.zeros(3200, np.float32))
        item = self.s._user('synthetic_third')
        self.assertIsNone(self.s._cut_user(np.zeros(3200, np.float32)))
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        # Natural restarts now retain these two owners. Finish each resource
        # explicitly; the third input must not launch or borrow either result.
        first_worker = await self.real_wait_for(self.entered.get(), 1)
        self.assertEqual(len(self.workers), 1)
        first_worker.set_result(QUERY)
        await self.real_wait_for(first, 1)
        second_worker = await self.real_wait_for(self.entered.get(), 1)
        self.assertEqual(len(self.workers), 2)
        second_worker.set_result(CORRECTION)
        await self.real_wait_for(second, 1)
        self.assertFalse(first.cancelled() or second.cancelled())
        self.assertEqual(len(self.workers), 2)
        self.s._queue_tool(proposal())
        await self.drain()
        self.unavailable()

    async def test_closed_and_worker_capacity_cut_paths_settle_barrier(self):
        loop = asyncio.get_running_loop()
        with patch.object(self.s, '_asr_workers', {loop.create_future(), loop.create_future()}):
            item = self.s._user()
            self.assertIsNone(self.s._cut_user(np.zeros(3200, np.float32)))
            self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
            self.assertTrue(self.s._inputs[item]['ready'].is_set())
            self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        item = self.s._user()
        self.s.closed = True
        self.assertIsNone(self.s._cut_user(np.zeros(3200, np.float32)))
        self.assertTrue(self.s._inputs[item]['endpoint'].is_set())
        self.assertTrue(self.s._inputs[item]['ready'].is_set())
        self.assertEqual(self.s._inputs[item]['status'], 'unavailable')
        self.assertFalse(self.workers)

    async def test_vad_end_launches_asr_for_the_waiting_input(self):
        item = self.s._user()
        self.s.vad_on = True
        self.s.user_audio = [np.zeros(3200, np.float32)]
        self.s._queue_tool(proposal())
        await self.waiting()
        await self.s._vad_end()
        worker = await self.real_wait_for(self.entered.get(), 1)
        task = self.s._inputs[item]['task']
        self.assertIsNotNone(task)
        self.assertFalse(self.s.vad_on)
        self.assertEqual([e['item_id'] for e in self.s.ws.events if
                          e['type'] == 'input_audio_buffer.committed'], [item])
        worker.set_result(QUERY)
        await task
        await self.drain()
        self.assertEqual(self.s._inputs[item]['text'], QUERY)
        self.assertEqual(len(self.published()), 1)

    async def test_native_event_pump_progresses_during_precreation_wait(self):
        self.s._user()
        received = asyncio.Event()
        send = self.s.ws.send

        async def observe(raw):
            await send(raw)
            if json.loads(raw)['type'] == 'response.output_audio_transcript.delta':
                received.set()

        with patch.object(self.s.ws, 'send', observe):
            self.s.tasks.append(asyncio.create_task(self.s._engine_events()))
            self.s.engine.q.put_nowait(proposal())
            await self.waiting()
            self.s.engine.q.put_nowait({'t': 'text', 'rid': 'native_synthetic', 'delta': 'SYNTHETIC lead in'})
            await self.real_wait_for(received.wait(), 1)
            self.assertFalse(self.s.calls)
            self.assertFalse(self.s.engine.results)
            task, worker = await self.cut()
            worker.set_result(QUERY)
            await task
            await self.drain()
            self.assertEqual(len(self.published()), 1)

    async def test_natural_restart_retains_asr_but_fences_old_tool_proposals(self):
        old = self.s._user()
        self.s._queue_tool(proposal('call_old'))
        await self.waiting()
        task, worker = await self.cut()
        self.s._user('synthetic_followup')
        await self.drain()
        self.assertFalse(task.cancelling())
        self.assertFalse(self.s._inputs[old]['ready'].is_set())
        self.assertTrue(self.s.asr_lock.locked())
        worker.set_result(QUERY)
        await task
        self.assertEqual(self.s._inputs[old]['text'], QUERY)
        self.assertTrue(self.s._inputs[old]['ready'].is_set())
        self.assertEqual([e['item_id'] for e in self.s.ws.events if
            e['type'] == 'conversation.item.input_audio_transcription.completed'], [old])
        self.assertFalse(self.published())
        self.wait_entered.clear()
        self.s._queue_tool(proposal('call_new', 'kite'))
        await self.waiting()
        current, resource = await self.cut()
        resource.set_result(CORRECTION)
        await current
        await self.drain()
        self.assertEqual([e['call_id'] for e in self.published()], ['call_new'])
        self.assertEqual(self.s._inputs['synthetic_followup']['text'], CORRECTION)

    async def test_natural_restart_keeps_asr_before_its_first_step(self):
        old = self.s._user()
        task = self.s._cut_user(np.zeros(3200, np.float32))
        self.s._user('synthetic_followup')
        self.assertFalse(task.cancelling())
        worker = await self.real_wait_for(self.entered.get(), 1)
        worker.set_result(QUERY)
        await task
        self.assertEqual(self.s._inputs[old]['status'], 'available')
        self.assertEqual(self.s._inputs[old]['text'], QUERY)
        self.assertEqual(self.s._inputs['synthetic_followup']['status'], 'pending')
        self.assertFalse(self.published())

    async def test_explicit_cancel_still_fences_a_retained_asr(self):
        old = self.s._user()
        task, worker = await self.cut()
        self.s._user('synthetic_followup')
        await self.s.on_event({'type': 'response.cancel'})
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.assertEqual(self.s._inputs[old]['status'], 'unavailable')
        self.assertTrue(self.s.asr_lock.locked())
        released = asyncio.Event()
        worker.add_done_callback(lambda _: released.set())
        worker.set_result(QUERY)
        await released.wait()
        self.assertFalse(self.s.asr_lock.locked())
        self.assertFalse(any(e['type'].endswith('transcription.completed') for e in self.s.ws.events))

    async def test_close_joins_retained_asr_without_publishing_late_text(self):
        self.s._user()
        task, worker = await self.cut()
        self.s._user('synthetic_followup')
        closing = asyncio.create_task(self.s.close())
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(self.s.closed)
        worker.set_result(QUERY)
        await self.real_wait_for(closing, 1)
        self.assertFalse(self.s._asr_workers)
        self.assertFalse(any(e['type'].endswith('transcription.completed') for e in self.s.ws.events))

    async def test_evicted_retained_record_cannot_publish_an_orphan_transcript(self):
        old = self.s._user()
        task, worker = await self.cut()
        self.s._user('synthetic_followup')
        record = self.s._inputs.pop(old)
        worker.set_result(QUERY)
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(record['ready'].is_set())
        self.assertFalse(any(e['type'].endswith('transcription.completed') for e in self.s.ws.events))


    async def test_natural_restart_waits_for_original_transcript_publication(self):
        self.s.ws = TranscriptWS()
        old = self.s._user()
        task, worker = await self.cut()
        worker.set_result(QUERY)
        await self.real_wait_for(self.s.ws.entered.wait(), 1)
        self.s._user('synthetic_followup')
        self.assertFalse(task.cancelling())
        self.assertFalse(self.s._inputs[old]['ready'].is_set())
        self.s.ws.release.set()
        await task
        self.assertEqual(self.s._inputs[old]['status'], 'available')
        self.assertEqual(self.s._inputs['synthetic_followup']['status'], 'pending')
        self.assertEqual([e['item_id'] for e in self.s.ws.events if
            e['type'].endswith('transcription.completed')], [old])
        self.assertFalse(self.published())

    async def test_missing_original_record_cannot_borrow_historical_query(self):
        self.s._user('historical')
        task, worker = await self.cut()
        worker.set_result(QUERY); await task
        item = self.s._user('original_missing')
        self.s._inputs.pop(item)
        self.s._queue_tool(proposal())
        await self.drain()
        self.unavailable()
        self.assertEqual(self.s.heard, [QUERY])

    async def test_eviction_wakes_barriers_and_does_not_dispatch_asr_after_lock_wait(self):
        await self.s.asr_lock.acquire()
        entered = asyncio.Event()
        acquire = self.s.asr_lock.acquire
        async def tracked():
            entered.set(); await acquire()
        item = self.s._user('evicted_original')
        record = self.s._inputs[item]
        with patch.object(self.s.asr_lock, 'acquire', tracked):
            task = self.s._cut_user(np.zeros(3200, np.float32))
            await self.real_wait_for(entered.wait(), 1)
            for index in range(256): self.s._user('replacement_'+str(index))
            self.assertNotIn(item, self.s._inputs)
            self.assertTrue(record['endpoint'].is_set())
            self.assertTrue(record['ready'].is_set())
            self.assertEqual(record['status'], 'unavailable')
            self.s.asr_lock.release()
            await self.real_wait_for(task, 1)
        self.assertFalse(self.workers)
        self.assertFalse(self.s.asr_lock.locked())
        self.assertEqual(len(self.s._inputs), 256)
        self.assertFalse(self.published())

    async def test_proposal_queue_identity_and_worker_caps_survive_endpoint_wait(self):
        self.s._user()
        for index in range(300): self.s._queue_tool(proposal('capacity_'+str(index)))
        self.assertEqual(self.s._tool_queue.qsize(), 8)
        self.assertEqual(len(self.s._tool_ids), 256)
        self.assertEqual(len(self.s.tasks), 1)
        self.s._user('replacement')
        await self.drain()
        self.assertFalse(self.published())
        self.assertFalse(self.s.engine.results)
        self.assertFalse(self.s.calls)

    async def test_rejection_feedback_remains_session_bounded(self):
        self.s._user()
        for index in range(6):
            event = proposal('rejected_'+str(index)); event['name'] = 'forbidden'
            self.s._queue_tool(event); await self.drain()
        self.assertEqual(len(self.s.engine.results), 3)
        self.assertEqual(self.s.guard_counts['_feedback'], 3)
        self.assertEqual(self.wait_bounds, [])
        self.assertFalse(self.published())
        self.assertFalse(self.s.calls)

    async def test_total_deadline_notice_cannot_leave_worker_stuck_on_transport(self):
        self.s._user()
        timeout = asyncio.timeout
        work_deadline, notice_deadline = timeout(None), timeout(None)
        notice_entered = asyncio.Event()
        cancelled = asyncio.Event()
        send = self.s.ws.send
        async def blocked_notice(raw):
            if json.loads(raw)['type'] == 'error':
                notice_entered.set()
                try: await asyncio.Event().wait()
                finally: cancelled.set()
            await send(raw)
        def deadline(value):
            return work_deadline if value == 15 else notice_deadline if value == 1 else timeout(value)
        with patch.object(asyncio, 'timeout', deadline), patch.object(self.s.ws, 'send', blocked_notice):
            self.s._queue_tool(proposal()); await self.waiting()
            work_deadline.reschedule(asyncio.get_running_loop().time())
            await self.real_wait_for(notice_entered.wait(), 1)
            notice_deadline.reschedule(asyncio.get_running_loop().time())
            await self.drain()
        self.assertTrue(cancelled.is_set())
        self.assertFalse(self.published())
        self.assertFalse(self.s.engine.results)
