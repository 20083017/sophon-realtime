"""Real Native close with controlled transports; no GPU/footer-drain claim.

The installed serializer puts session_id at the wire top level; its event_id
need not echo the initiating command. No extracted framework source executes.
"""
import asyncio
import io
import json
import logging
import os
import unittest
from unittest.mock import AsyncMock, patch

import numpy as np

from live.sophon_live import adapters

_STOP = object()


class NativeWire:
    def __init__(self, session_id):
        self.incoming = asyncio.Queue()
        self.deliver({'type': 'session.created', 'session': {} if session_id is None else {'id': session_id}})
        self.sent = []
        self.read = asyncio.Queue()
        self.close_sent = asyncio.Event()
        self.audio_entered = asyncio.Event()
        self.audio_gate = None
        self.close_gate = None
        self.send_failure = None
        self.closed = 0

    def deliver(self, event):
        self.incoming.put_nowait(json.dumps(event))

    def end(self):
        self.incoming.put_nowait(_STOP)

    async def recv(self):
        value = await self.incoming.get()
        if value is _STOP:
            raise StopAsyncIteration
        self.read.put_nowait(json.loads(value)['type'])
        return value

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.recv()

    async def send(self, raw):
        event = json.loads(raw)
        if event['type'] == 'input_audio_buffer.append':
            self.audio_entered.set()
            if self.audio_gate is not None:
                await self.audio_gate.wait()
        self.sent.append(event)
        if event['type'] == 'session.close':
            self.close_sent.set()
            if self.send_failure is not None:
                raise self.send_failure
            if self.close_gate is not None:
                await self.close_gate.wait()

    async def close(self):
        self.closed += 1
        self.end()

    def acknowledge(self, session_id='native_close'):
        self.deliver(dict(type='session.closed', session_id=session_id, reason='closed', event={}))

    @property
    def close_commands(self):
        return [e for e in self.sent if e['type'] == 'session.close']


class BridgeHTTP:
    def __init__(self):
        self.closed = 0
        self.failure = None
        self.poll_entered = asyncio.Event()
        self.poll_cancelled = asyncio.Event()

    def get(self, *args, **kwargs):
        outer = self

        class Response:
            async def __aenter__(self):
                outer.poll_entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    outer.poll_cancelled.set()

            async def __aexit__(self, *args):
                return False

        return Response()

    async def close(self):
        self.closed += 1
        if self.failure is not None:
            raise self.failure


class NativeCloseTraceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.resources = []
        self.callers = []
        self.stream = io.StringIO()
        self.logger = adapters.log
        self.previous = self.logger.handlers[:], self.logger.propagate, self.logger.level
        self.logger.handlers = [logging.StreamHandler(self.stream)]
        self.logger.propagate = False
        self.logger.setLevel(logging.INFO)

    async def asyncTearDown(self):
        for adapter, wire, _ in self.resources:
            if wire.audio_gate is not None:
                wire.audio_gate.set()
            if wire.close_gate is not None:
                wire.close_gate.set()
            wire.acknowledge()
            try:
                await adapter.close()
            except RuntimeError:
                pass
        for task in self.callers:
            if not task.done():
                task.cancel()
        await asyncio.gather(*self.callers, return_exceptions=True)
        self.logger.handlers, self.logger.propagate, self.logger.level = self.previous

    def spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.callers.append(task)
        return task

    async def make(self, *, session_id='native_close', speech=False):
        wire, http = NativeWire(session_id), BridgeHTTP()
        with patch.dict(os.environ, {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': str(int(speech))}), \
                patch.object(adapters.websockets, 'connect', AsyncMock(return_value=wire)), \
                patch.object(adapters.aiohttp, 'ClientSession', return_value=http):
            adapter = adapters.VllmOmniAdapter('ws://native.invalid', 'http://bridge.invalid')
            await adapter.start(instructions='synthetic', voice='synthetic', lang='en', tools=[], history=[])
        self.resources.append((adapter, wire, http))
        await asyncio.wait_for(http.poll_entered.wait(), 1)
        return adapter, wire, http

    async def begin_close(self, adapter, wire):
        task = self.spawn(adapter.close())
        await asyncio.wait_for(wire.close_sent.wait(), 1)
        return task

    async def read_until(self, wire, kind):
        async def receive():
            while await wire.read.get() != kind:
                pass
        await asyncio.wait_for(receive(), 1)

    async def wait_pending(self, adapter, attribute):
        async def observe():
            while not getattr(adapter, attribute):
                await asyncio.sleep(0)
        await asyncio.wait_for(observe(), 1)

    def records(self, event):
        return [r for line in self.stream.getvalue().splitlines()
                if (r := json.loads(line)).get('event') == event]

    def assert_clean(self, adapter, wire, http):
        self.assertEqual(wire.closed, 1)
        self.assertEqual(http.closed, 1)
        self.assertEqual(adapter._tasks, [])
        self.assertFalse(adapter._acks)
        self.assertIsNone(adapter._native_close_ack)
        self.assertTrue(adapter._close_future.done())
        leftovers = [task for task in asyncio.all_tasks()
                     if task.get_coro().__qualname__ in ('Queue.put', 'VllmOmniAdapter._recv', 'VllmOmniAdapter._poll')]
        self.assertEqual(leftovers, [])

    async def test_actual_wire_ack_before_teardown_and_immutable_timed_receipt(self):
        adapter, wire, http = await self.make()
        self.assertEqual(adapter._native_close_timeout_s, 2)
        closing = await self.begin_close(adapter, wire)
        self.assertFalse(closing.done())
        self.assertEqual(wire.closed, 0)
        self.assertFalse(adapter._recv_task.done())
        wire.deliver({'type': 'session.closed', 'session_id': 'native_close',
            'event_id': 'event_not_the_request', 'reason': 'PRIVATE close reason',
            'event': {'private': 'PRIVATE terminal payload'}})
        self.assertIsNone(await closing)
        receipt = adapter.native_close_receipt
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt['native_session'], 'native_close')
        self.assertEqual(receipt['mapping'], 'exact')
        self.assertEqual(receipt['clock_domain'], 'backend_monotonic')
        self.assertTrue(receipt['clock_origin'].startswith('process-'))
        self.assertIn('ts_utc', receipt)
        self.assertEqual(receipt['mono_ms'], round(receipt['mono_ms'], 3))
        self.assertFalse(receipt['trace_complete'])
        for key in ('session_id', 'turn_id', 'generation_id', 'delivery_id'):
            self.assertEqual(receipt[key], 'unbound')
        for key in ('native_stop', 'native_drain'):
            self.assertEqual(receipt[key], 'unverified')
        with self.assertRaises(TypeError):
            receipt['native_session'] = 'other'
        observations = self.records('native_session_closed')
        self.assertEqual(len(observations), 1)
        for key in receipt:
            if key != 'ts_utc':
                self.assertEqual(observations[0][key], receipt[key])
        self.assertNotIn('metadata_omitted', observations[0])
        self.assertNotIn('PRIVATE', self.stream.getvalue())
        self.assert_clean(adapter, wire, http)

    async def test_concurrent_and_repeated_close_send_once_and_keep_same_receipt(self):
        adapter, wire, http = await self.make()
        first = await self.begin_close(adapter, wire)
        others = [self.spawn(adapter.close()) for _ in range(3)]
        wire.acknowledge()
        self.assertEqual(await asyncio.gather(first, *others), [None] * 4)
        receipt = adapter.native_close_receipt
        self.assertIsNone(await adapter.close())
        self.assertIs(adapter.native_close_receipt, receipt)
        self.assertEqual(len(wire.close_commands), 1)
        self.assertEqual(len(self.records('native_session_closed')), 1)
        self.assert_clean(adapter, wire, http)

    async def test_wrong_missing_nested_or_nonstring_session_never_receipts(self):
        for event in ({'session_id': 'foreign'}, {}, {'session': {'id': 'native_close'}},
                      {'session_id': None}, {'session_id': 123}):
            with self.subTest(event=event):
                adapter, wire, http = await self.make()
                adapter._native_close_timeout_s = .03
                closing = await self.begin_close(adapter, wire)
                wire.deliver(dict(type='session.closed', reason='closed', event={}, **event))
                with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
                    await closing
                self.assertIsNone(adapter.native_close_receipt)
                self.assert_clean(adapter, wire, http)

    async def test_socket_disconnect_is_not_a_native_close_receipt(self):
        adapter, wire, http = await self.make()
        closing = await self.begin_close(adapter, wire)
        wire.end()
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await closing
        self.assertIsNone(adapter.native_close_receipt)
        self.assertEqual(self.records('native_session_close')[-1]['reason'], 'disconnected')
        self.assert_clean(adapter, wire, http)

    async def test_timeout_and_late_ack_keep_same_failure_for_all_close_callers(self):
        adapter, wire, http = await self.make()
        adapter._native_close_timeout_s = .03
        first = await self.begin_close(adapter, wire)
        second = self.spawn(adapter.close())
        for task in (first, second):
            with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
                await task
        wire.acknowledge()
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await adapter.close()
        self.assertIsNone(adapter.native_close_receipt)
        self.assertEqual(len(wire.close_commands), 1)
        self.assertEqual(self.records('native_session_close')[-1]['outcome'], 'native_close_pending')
        self.assertEqual(self.records('native_session_close')[-1]['reason'], 'timeout')
        self.assert_clean(adapter, wire, http)

    async def test_unsolicited_and_expired_ack_are_not_accepted(self):
        adapter, wire, http = await self.make()
        adapter._native_close_timeout_s = .03
        wire.acknowledge()
        await self.read_until(wire, 'session.closed')
        await asyncio.sleep(0)
        self.assertIsNone(adapter.native_close_receipt)
        closing = await self.begin_close(adapter, wire)
        adapter._native_close_deadline = 0
        wire.acknowledge()
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await closing
        self.assertIsNone(adapter.native_close_receipt)
        self.assert_clean(adapter, wire, http)

    async def test_owned_but_unbound_session_fails_without_inventing_identity(self):
        adapter, wire, http = await self.make(session_id=None)
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await adapter.close()
        self.assertIsNone(adapter.native_close_receipt)
        self.assertFalse(wire.close_commands)
        self.assert_clean(adapter, wire, http)

    async def test_never_started_legacy_transport_only_close_stays_successful(self):
        adapter = adapters.VllmOmniAdapter('unused', 'unused')
        wire = NativeWire('synthetic_legacy')
        adapter.ws = wire
        self.assertIsNone(await adapter.close())
        self.assertIsNone(await adapter.close())
        self.assertIsNone(adapter.native_close_receipt)
        self.assertFalse(wire.close_commands)
        self.assertEqual(wire.closed, 1)

    async def test_existing_write_precedes_close_and_new_input_controls_are_refused(self):
        adapter, wire, http = await self.make()
        wire.audio_gate = asyncio.Event()
        audio = self.spawn(adapter.send_audio(np.zeros(16, np.float32)))
        await asyncio.wait_for(wire.audio_entered.wait(), 1)
        closing = self.spawn(adapter.close())
        await asyncio.sleep(0)
        self.assertTrue(adapter._closed)
        self.assertFalse(wire.close_commands)
        late = self.spawn(adapter.send_audio(np.zeros(16, np.float32)))
        with self.assertRaisesRegex(RuntimeError, 'closed'):
            await adapter.send_audio(np.zeros(16, np.float32), input_item_id='later_owner')
        previous = dict(adapter.cfg)
        self.assertEqual((await adapter.set_instructions('later'))[0], False)
        self.assertEqual(adapter.cfg, previous)
        self.assertFalse(await adapter.say('later'))
        self.assertFalse(await adapter.tool_result('call', 'later'))
        self.assertEqual((await adapter.speech_say('later', 'owner'))['status'], 'unsupported')
        wire.audio_gate.set()
        await asyncio.wait_for(wire.close_sent.wait(), 1)
        wire.acknowledge()
        await asyncio.gather(audio, late, closing)
        self.assertEqual([e['type'] for e in wire.sent],
            ['session.update', 'input_audio_buffer.append', 'session.close'])
        self.assert_clean(adapter, wire, http)

    async def test_pending_ownership_ack_is_cancelled_without_future_pcm(self):
        adapter, wire, http = await self.make()
        audio = self.spawn(adapter.send_audio(np.zeros(16, np.float32), input_item_id='owner'))
        await self.wait_pending(adapter, '_input_ack')
        closing = await self.begin_close(adapter, wire)
        wire.acknowledge()
        with self.assertRaises(asyncio.CancelledError):
            await audio
        await closing
        self.assertNotIn('input_audio_buffer.append', [e['type'] for e in wire.sent])
        self.assertIsNone(adapter._input_ack)
        self.assert_clean(adapter, wire, http)

    async def test_full_speech_queue_unblocks_receiver_and_routes_ack(self):
        adapter, wire, http = await self.make(speech=True)
        self.assertEqual(adapter.q.maxsize, 32)
        for _ in range(32):
            adapter.q.put_nowait({'t': 'synthetic'})
        wire.deliver({'type': 'audio.cancelled', 'response_id': 'request'})
        await self.read_until(wire, 'audio.cancelled')
        await asyncio.sleep(0)
        self.assertTrue(adapter.q.full())
        closing = await self.begin_close(adapter, wire)
        for _ in range(40):
            wire.deliver({'type': 'audio.cancelled', 'response_id': 'request'})
        wire.acknowledge()
        await closing
        self.assertIsNotNone(adapter.native_close_receipt)
        self.assertTrue(adapter.q.empty())
        self.assertTrue(http.poll_cancelled.is_set())
        self.assert_clean(adapter, wire, http)

    async def test_caller_cancellation_waits_for_safe_cleanup_then_propagates(self):
        adapter, wire, http = await self.make()
        closing = await self.begin_close(adapter, wire)
        closing.cancel()
        await asyncio.sleep(0)
        self.assertFalse(closing.done())
        self.assertEqual(wire.closed, 0)
        wire.acknowledge()
        with self.assertRaises(asyncio.CancelledError):
            await closing
        self.assertIsNotNone(adapter.native_close_receipt)
        self.assertIsNone(await adapter.close())
        self.assert_clean(adapter, wire, http)

    async def test_cancelled_receiver_settles_pending_ack(self):
        adapter, wire, http = await self.make()
        closing = await self.begin_close(adapter, wire)
        adapter._recv_task.cancel()
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await closing
        self.assertIsNone(adapter.native_close_receipt)
        self.assert_clean(adapter, wire, http)

    async def test_remote_error_fails_close_without_payload_disclosure(self):
        adapter, wire, http = await self.make()
        closing = await self.begin_close(adapter, wire)
        wire.deliver({'type': 'error', 'error': {'message': 'PRIVATE backend error'}})
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await closing
        self.assertIsNone(adapter.native_close_receipt)
        self.assertNotIn('PRIVATE', self.stream.getvalue())
        self.assertEqual(self.records('native_session_close')[-1]['reason'], 'native_error')
        self.assert_clean(adapter, wire, http)

    async def test_close_send_failure_still_tears_down_without_receipt(self):
        adapter, wire, http = await self.make()
        wire.send_failure = OSError('PRIVATE send failure')
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await adapter.close()
        self.assertIsNone(adapter.native_close_receipt)
        self.assertNotIn('PRIVATE', self.stream.getvalue())
        self.assert_clean(adapter, wire, http)

    async def test_close_send_timeout_is_bounded_and_settles_future(self):
        adapter, wire, http = await self.make()
        adapter._native_close_timeout_s = .03
        wire.close_gate = asyncio.Event()
        closing = await self.begin_close(adapter, wire)
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await closing
        self.assertIsNone(adapter.native_close_receipt)
        self.assertFalse(adapter._write_lock.locked())
        self.assert_clean(adapter, wire, http)

    async def test_http_failure_retains_actual_receipt_but_consistent_close_failure(self):
        adapter, wire, http = await self.make()
        http.failure = OSError('PRIVATE http cleanup')
        first = await self.begin_close(adapter, wire)
        second = self.spawn(adapter.close())
        wire.acknowledge()
        for task in (first, second):
            with self.assertRaisesRegex(RuntimeError, 'adapter cleanup remains incomplete'):
                await task
        with self.assertRaisesRegex(RuntimeError, 'adapter cleanup remains incomplete'):
            await adapter.close()
        self.assertIsNotNone(adapter.native_close_receipt)
        self.assertNotIn('PRIVATE', self.stream.getvalue())
        self.assert_clean(adapter, wire, http)


    async def test_matching_event_before_command_admission_is_not_a_receipt(self):
        adapter, wire, http = await self.make()
        await adapter._write_lock.acquire()
        try:
            closing = self.spawn(adapter.close())
            await self.wait_pending(adapter, '_native_close_ack')
            wire.acknowledge()
            await self.read_until(wire, 'session.closed')
            await asyncio.sleep(0)
            self.assertIsNone(adapter.native_close_receipt)
            self.assertFalse(wire.close_commands)
        finally:
            adapter._write_lock.release()
        await asyncio.wait_for(wire.close_sent.wait(), 1)
        wire.acknowledge()
        await closing
        self.assertIsNotNone(adapter.native_close_receipt)
        self.assert_clean(adapter, wire, http)

    async def test_cancelled_close_without_ack_keeps_pending_failure_after_cleanup(self):
        adapter, wire, http = await self.make()
        adapter._native_close_timeout_s = .03
        closing = await self.begin_close(adapter, wire)
        closing.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await closing
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await adapter.close()
        self.assertIsNone(adapter.native_close_receipt)
        self.assert_clean(adapter, wire, http)

    async def test_pending_instruction_ack_releases_write_lock_for_close(self):
        adapter, wire, http = await self.make()
        update = self.spawn(adapter.set_instructions('synthetic update'))
        await self.wait_pending(adapter, '_acks')
        closing = await self.begin_close(adapter, wire)
        wire.acknowledge()
        with self.assertRaises(asyncio.CancelledError):
            await update
        await closing
        self.assertEqual([e['type'] for e in wire.sent], ['session.update', 'session.update', 'session.close'])
        self.assert_clean(adapter, wire, http)

    async def test_ended_receiver_never_turns_transport_cleanup_into_native_receipt(self):
        adapter, wire, http = await self.make()
        wire.end()
        await asyncio.wait_for(asyncio.shield(adapter._recv_task), 1)
        with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
            await adapter.close()
        self.assertFalse(wire.close_commands)
        self.assertIsNone(adapter.native_close_receipt)
        self.assert_clean(adapter, wire, http)

    async def test_task_drain_failure_still_reaches_ws_and_http_cleanup(self):
        adapter, wire, http = await self.make()
        entered, release = asyncio.Event(), asyncio.Event()
        async def slow_owned():
            entered.set()
            for _ in range(3):
                try:
                    await release.wait()
                    return
                except asyncio.CancelledError:
                    pass
        owned = self.spawn(slow_owned())
        adapter._tasks.append(owned)
        await asyncio.wait_for(entered.wait(), 1)
        try:
            closing = await self.begin_close(adapter, wire)
            wire.acknowledge()
            with self.assertRaisesRegex(RuntimeError, 'adapter cleanup remains incomplete'):
                await closing
            self.assertIsNotNone(adapter.native_close_receipt)
            self.assertEqual(wire.closed, 1)
            self.assertEqual(http.closed, 1)
            self.assertEqual(adapter._tasks, [owned])
            self.assertEqual(self.records('cleanup')[-1]['outcome'], 'incomplete')
        finally:
            release.set()
            await asyncio.wait_for(owned, 1)

    async def test_lock_acquisition_uses_the_same_close_ack_timeout(self):
        adapter, wire, http = await self.make()
        adapter._native_close_timeout_s = .03
        await adapter._write_lock.acquire()
        try:
            with self.assertRaisesRegex(RuntimeError, '^native_close_pending$'):
                await adapter.close()
            self.assertFalse(wire.close_commands)
            self.assertIsNone(adapter.native_close_receipt)
            self.assert_clean(adapter, wire, http)
        finally:
            adapter._write_lock.release()

    async def test_legacy_first_resource_error_and_repeated_incomplete_remain_compatible(self):
        adapter = adapters.VllmOmniAdapter('unused', 'unused')
        http = BridgeHTTP()
        http.failure = OSError('synthetic cleanup failure')
        adapter._http = http
        with self.assertRaises(OSError):
            await adapter.close()
        with self.assertRaisesRegex(RuntimeError, 'adapter cleanup remains incomplete'):
            await adapter.close()
        self.assertEqual(http.closed, 1)
        self.assertIsNone(adapter.native_close_receipt)


if __name__ == '__main__':
    unittest.main()
