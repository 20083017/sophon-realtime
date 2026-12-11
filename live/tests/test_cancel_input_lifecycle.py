"""Cancel/owner-clear/new-onset ordering over actual Gateway/Adapter/Tag methods."""
import asyncio
import base64
import json
import unittest
from unittest.mock import patch

import numpy as np

from live.sophon_live import realtime
import test_s1b_native_roundtrip as roundtrip
import test_s1_input_ingress as ingress
from test_cancel_native_projection import FrameworkHandover


class CancelInputLifecycleTests(unittest.IsolatedAsyncioTestCase):
    make = roundtrip.NativeRoundtripTests.make

    async def gateway(self, *, controlled=False):
        gateway, adapter, wire, control, buf, route, updates = await self.make()
        wire.commands = []; wire.framework = None
        send = wire.send
        async def dispatch(raw):
            event = json.loads(raw); wire.commands.append(event)
            if event['type'] == 'input.cancel':
                # Installed realtime_commands.py:288-289 accepts this command;
                # runner.py:587-588 awaits _on_cancel before the next update.
                if wire.framework is not None: wire.framework.cancel_input()
            else:
                await send(raw)
        wire.send = dispatch
        self.enterContext(patch.object(realtime, 'VAD_KIND', 'energy'))
        self.enterContext(patch.object(realtime, 'VAD_E_START_MS', 100))
        self.enterContext(patch.object(realtime, 'VAD_E_STOP_MS', 900))
        if controlled:
            gateway._speech_enabled = True; gateway._speech_lock = asyncio.Lock()
            async def speech_control(*args, **kwargs):
                return {'status': 'fenced', 'native_stop': 'unsupported', 'native_drain': 'unsupported'}
            adapter.speech_control = speech_control  # external bridge transport only
        await gateway.on_event({'type': 'input_audio_buffer.append',
            'audio': base64.b64encode(np.zeros(3200, dtype='<i2').tobytes()).decode()})
        return gateway, adapter, wire, control, buf

    async def voice(self, gateway, samples=1920):
        await gateway.on_event({'type': 'input_audio_buffer.append',
            'audio': base64.b64encode(np.full(samples, 5000, dtype='<i2').tobytes()).decode()})

    async def test_active_vad_cancel_clear_then_real_B_ack_without_silence_wait(self):
        for controlled in (False, True):
            with self.subTest(controlled=controlled):
                gateway, adapter, wire, control, buf = await self.gateway(controlled=controlled)
                await self.voice(gateway, 1921)
                a = gateway.user_item
                self.assertTrue(gateway.vad_on); self.assertEqual(buf.utt_input_item_id, a)
                response = await gateway._begin(erid='alias_A')
                input_position_ms = gateway.in_ms
                await gateway.on_event({'type': 'response.cancel'})
                self.assertFalse(gateway.vad_on)
                self.assertEqual(gateway.in_ms, input_position_ms)  # no injected endpoint silence
                self.assertIsNone(gateway.user_item)
                self.assertIsNone(buf.input_item_id)
                self.assertIn(a, buf.input_retired)
                self.assertFalse(buf.utt_input_seen)
                self.assertTrue(response['speech_fenced'])
                self.assertIsNone(await gateway._begin(erid='inflight_without_owner'))
                self.assertNotIn('inflight_without_owner', gateway._native_responses)
                self.assertEqual(gateway._direct_audio_rem.size, 0)
                self.assertEqual(gateway._direct_candidate, [])
                self.assertEqual(wire.updates[-1]['session'], {'metadata': {'input_item_id': None}})
                old_frames = len(wire.frames)
                await self.voice(gateway)
                b = gateway.user_item
                self.assertNotEqual(b, a); self.assertIsNotNone(b)
                self.assertEqual(buf.utt_input_item_id, b)
                self.assertEqual(wire.updates[-1]['session'], {'metadata': {'input_item_id': b}})
                self.assertTrue(all(owner == b for owner, pcm in wire.frames[old_frames:] if np.any(pcm)))
                stopped = [e for e in gateway.ws.events if e['type'] == 'input_audio_buffer.speech_stopped']
                self.assertEqual([e['item_id'] for e in stopped], [a])
                self.assertEqual(gateway.vad_silence, 0)

    async def test_queued_A_and_gap_output_never_bind_before_or_after_B(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway)
        response = await gateway._begin(erid='alias_A')
        # response.created is NOT forwarded. Its alias lifetime is still fenced.
        wire.q.put_nowait(json.dumps({'type': 'response.created', 'response': {'id': 'created_A'}}))
        wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': 'queued_A', 'delta': 'old'}))
        async with asyncio.timeout(1):
            while adapter.q.empty(): await asyncio.sleep(0)
        queued = await adapter.q.get()
        await gateway.on_event({'type': 'response.cancel'})
        wire.q.put_nowait(json.dumps({'type': 'response.created', 'response': {'id': 'gap_alias'}}))
        wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': 'gap_alias', 'delta': 'old'}))
        await self.voice(gateway)
        adapter.q.put_nowait(queued)  # old queue item delivered AFTER B admission
        for rid in ('created_A', 'gap_alias', 'queued_A'):
            wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': rid, 'delta': 'old'}))
        wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': 'valid_B', 'delta': 'new'}))
        pump = asyncio.create_task(gateway._engine_events()); gateway.tasks.append(pump)
        async with asyncio.timeout(1):
            while not any(e['type'] == 'response.output_audio_transcript.delta' and e['delta'] == 'new'
                          for e in gateway.ws.events): await asyncio.sleep(0)
        self.assertTrue(response['done'])
        self.assertNotIn('created_A', gateway._native_responses)
        self.assertNotIn('gap_alias', gateway._native_responses)
        self.assertNotIn('queued_A', gateway._native_responses)
        self.assertIn('valid_B', gateway._native_responses)
        self.assertEqual([e['delta'] for e in gateway.ws.events
                          if e['type'] == 'response.output_audio_transcript.delta'], ['new'])

    async def test_cancel_discards_rejected_onset_preroll_and_partial_tail(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway)
        await gateway._begin(erid='alias_A')
        gateway._direct_candidate = [np.full(320, .03, np.float32)]
        gateway._direct_candidate_samples = 320
        gateway._direct_audio_rem = np.full(31, .03, np.float32)
        await gateway.on_event({'type': 'response.cancel'})
        self.assertEqual(gateway._direct_candidate_samples, 0)
        self.assertEqual(gateway._direct_audio_rem.size, 0)
        self.assertEqual(getattr(gateway, 'pre_audio', []), [])
        self.assertEqual(gateway.user_audio, [])
        await self.voice(gateway)
        self.assertEqual(buf.utt_input_item_id, gateway.user_item)


    async def test_local_fence_precedes_blocked_clear_ack_and_new_PCM_waits(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway)
        response = await gateway._begin(erid='alias_A')
        held, cleared = [], asyncio.Event()
        emit = control._out.emit
        def output_sink(event):
            if event.get('type') == 'session.updated' and event['session']['metadata']['input_item_id'] is None:
                held.append(event); cleared.set()
            else: emit(event)
        control._out.emit = output_sink
        cancel = asyncio.create_task(gateway.on_event({'type': 'response.cancel'}))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, cancel)
        await asyncio.wait_for(cleared.wait(), 1)
        self.assertFalse(cancel.done()); self.assertTrue(response['speech_fenced'])
        self.assertFalse(gateway.vad_on); self.assertIsNone(gateway.user_item)
        self.assertIsNone(await gateway._begin(erid='blocked_gap'))
        wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta', 'response_id': 'gap_text', 'delta': 'old'}))
        barrier = asyncio.get_running_loop().create_future(); adapter._acks['synthetic_barrier'] = barrier
        wire.q.put_nowait(json.dumps({'type': 'error', 'error': {'event_id': 'synthetic_barrier', 'code': 'barrier'}}))
        # A separately correlated transaction settles only after the gap text;
        # an unbound Native error during cancellation must instead fail closed.
        self.assertFalse((await asyncio.wait_for(barrier, 1))[0])
        self.assertTrue(adapter.q.empty())
        adapter._acks.pop('synthetic_barrier')
        self.assertNotIn('gap_text', gateway._native_responses)
        frames = len(wire.frames)
        b = asyncio.create_task(self.voice(gateway))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, b)
        await asyncio.sleep(0)
        self.assertEqual(len(wire.frames), frames)
        # Deliver the real emitted receipt only now; no test bypass of latching.
        emit(held[0]); await asyncio.wait_for(cancel, 1); await asyncio.wait_for(b, 1)
        self.assertTrue(response['done'])
        self.assertIsNotNone(gateway.user_item)
        self.assertEqual(buf.utt_input_item_id, gateway.user_item)
        self.assertTrue(all(owner == gateway.user_item for owner, pcm in wire.frames[frames:] if np.any(pcm)))

    async def test_cancelled_clear_wait_fails_closed_without_later_ingress(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway); await gateway._begin(erid='alias_A')
        reached = asyncio.Event(); emit = control._out.emit
        def output_sink(event):
            if event.get('type') == 'session.updated' and event['session']['metadata']['input_item_id'] is None:
                reached.set()
            else: emit(event)
        control._out.emit = output_sink
        task = asyncio.create_task(gateway.on_event({'type': 'response.cancel'}))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, task)
        await asyncio.wait_for(reached.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(gateway._direct_audio_failed); self.assertTrue(adapter._input_failed)
        self.assertIsNone(gateway.user_item); self.assertIsNone(adapter._input_ack)
        frames = len(wire.frames)
        with self.assertRaises(RuntimeError): await self.voice(gateway)
        self.assertEqual(len(wire.frames), frames)
        self.assertIsNone(await gateway._begin(erid='failed_clear'))

    async def test_cancel_cuts_off_already_running_ingress_batch_after_current_write(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway); await gateway._begin(erid='alias_A')
        started, release = asyncio.Event(), asyncio.Event()
        send = wire.send
        async def blocked_send(raw):
            if json.loads(raw)['type'] == 'input_audio_buffer.append' and not started.is_set():
                started.set(); await release.wait()
            await send(raw)
        wire.send = blocked_send
        before = len(wire.frames)
        audio = asyncio.create_task(self.voice(gateway, samples=3200))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, audio)
        await asyncio.wait_for(started.wait(), 1)
        cancel = asyncio.create_task(gateway.on_event({'type': 'response.cancel'}))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, cancel)
        await asyncio.sleep(0)
        self.assertTrue(gateway._input_output_fenced)
        release.set(); await asyncio.wait_for(asyncio.gather(audio, cancel), 1)
        self.assertEqual(len(wire.frames), before + 1)  # not the other nine old frames
        self.assertEqual(gateway._direct_audio_rem.size, 0)
        self.assertIsNone(buf.input_item_id)


    async def test_active_native_A_suppressed_final_cancel_then_genuine_B_fresh_alias(self):
        import test_cancel_native_projection as projection
        gateway, adapter, wire, control, buf = await self.gateway()
        plugin = control._ctx.plugin
        namespace = dict(plugin.plan_append.__func__.__globals__)
        namespace.update(DuplexDataPlane=object, LEAD_TRIM=0, REP_GUARD=False)
        namespace = projection.original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], namespace)
        plane = namespace['SophonDataPlane'](plugin, lambda *args: 'synthetic_audio')
        plugin.data_plane = plane
        sink = wire.framework = FrameworkHandover(plane, lambda event: wire.q.put_nowait(json.dumps(event)))
        def plan(rid):
            payload = buf._payload('reply'); buf._accept_reply(bytes(buf.utt))
            _, info = projection.native.plan_reply(plugin, buf, payload, rid)
            info['raw'] = ''
            return info
        await self.voice(gateway); a = gateway.user_item
        old = plan('request_A'); self.assertEqual(old['input_item_id'], a)
        old_epoch = sink.accept('request_A')
        self.assertTrue(sink.project('request_A'))
        alias_a = sink.active_response_id
        async with asyncio.timeout(1):
            while adapter.q.empty(): await asyncio.sleep(0)
        queued = await adapter.q.get()
        await gateway._begin(erid=alias_a)
        # Last A output is suppressed while its Native response remains ACTIVE.
        # The metadata latch by itself cannot close that response/request state.
        buf.input_retired.add(a)
        self.assertEqual(sink.project('request_A', stage=2, finished=True), [])
        self.assertEqual(sink.active_request_id, 'request_A')
        self.assertEqual(sink.active_response_id, alias_a)
        await gateway.on_event({'type': 'response.cancel'})
        self.assertIsNone(sink.active_request_id)
        self.assertIsNone(sink.active_response_id)
        self.assertIsNone(sink.active_response_turn_id)
        self.assertIsNone(sink.stream_request_id)
        self.assertEqual(sink.epoch, old_epoch + 1)
        self.assertEqual(sink.closed_streams, ['request_A'])
        self.assertEqual(sink.project('request_A', expected_epoch=old_epoch), [])
        self.assertIsNone(buf.input_item_id)
        await self.voice(gateway); b = gateway.user_item
        new = plan('request_B'); self.assertEqual(new['input_item_id'], b)
        self.assertNotEqual(a, b)
        sink.accept('request_B')
        # Native's request mismatch gate remains strict, even with current epoch.
        self.assertEqual(sink.project('request_A'), [])
        adapter.q.put_nowait(queued)
        self.assertTrue(sink.project('request_B'))
        alias_b = sink.active_response_id
        self.assertNotEqual(alias_b, alias_a)
        pump = asyncio.create_task(gateway._engine_events()); gateway.tasks.append(pump)
        async with asyncio.timeout(1):
            while alias_b not in gateway._native_responses: await asyncio.sleep(0)
        self.assertEqual(sink.accepted, [('request_A', old_epoch), ('request_B', old_epoch + 1)])
        self.assertEqual(sink.aliases, [alias_a, alias_b])
        self.assertEqual(gateway.resp['_owner'][2], b)
        self.assertEqual([e['delta'] for e in gateway.ws.events
                          if e['type'] == 'response.output_audio_transcript.delta'], ['synthetic caption'])
        types = [e['type'] for e in wire.commands]
        cancel_at = types.index('input.cancel')
        self.assertEqual(wire.commands[cancel_at + 1]['session'], {'metadata': {'input_item_id': None}})
        self.assertEqual(wire.commands[cancel_at + 2]['session'], {'metadata': {'input_item_id': b}})
        self.assertEqual(wire.commands[cancel_at + 3]['type'], 'input_audio_buffer.append')


    async def test_native_cancel_send_blocks_clear_and_genuine_B_ingress(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway); response = await gateway._begin(erid='alias_A')
        entered, release = asyncio.Event(), asyncio.Event()
        send = wire.send
        async def held(raw):
            if json.loads(raw)['type'] == 'input.cancel':
                entered.set(); await release.wait()
            await send(raw)
        wire.send = held
        cancel = asyncio.create_task(gateway.on_event({'type': 'response.cancel'}))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, cancel)
        await asyncio.wait_for(entered.wait(), 1)
        self.assertTrue(response['speech_fenced']); self.assertTrue(adapter._input_output_fenced)
        self.assertIsNone(gateway.user_item); self.assertFalse(gateway.vad_on)
        updates, frames = len(wire.updates), len(wire.frames)
        b = asyncio.create_task(self.voice(gateway))
        self.addAsyncCleanup(ingress.AdapterIngressTests.cancel, self, b)
        await asyncio.sleep(0)
        self.assertEqual(len(wire.updates), updates); self.assertEqual(len(wire.frames), frames)
        release.set(); await asyncio.wait_for(asyncio.gather(cancel, b), 1)
        self.assertTrue(response['done'])
        self.assertIsNotNone(gateway.user_item)
        self.assertEqual(buf.input_item_id, gateway.user_item)
        self.assertEqual(wire.updates[updates]['session'], {'metadata': {'input_item_id': None}})
        self.assertTrue(all(owner == gateway.user_item for owner, pcm in wire.frames[frames:] if np.any(pcm)))

    async def test_native_cancel_rejection_fences_gateway_despite_clear_echo(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        await self.voice(gateway); response = await gateway._begin(erid='alias_A')
        send = wire.send
        async def reject(raw):
            event = json.loads(raw)
            if event['type'] == 'input.cancel':
                wire.q.put_nowait(json.dumps({'type': 'error', 'error': {
                    'event_id': event['event_id'], 'code': 'bad_event'}}))
            else: await send(raw)
        wire.send = reject
        with self.assertRaises(RuntimeError): await gateway.on_event({'type': 'response.cancel'})
        self.assertTrue(response['done']); self.assertTrue(response['speech_fenced'])
        self.assertTrue(gateway._direct_audio_failed); self.assertTrue(adapter._input_failed)
        self.assertTrue(gateway._input_output_fenced)
        self.assertIsNone(gateway.user_item); self.assertIsNone(adapter._input_ack)
        frames = len(wire.frames)
        with self.assertRaises(RuntimeError): await self.voice(gateway)
        self.assertEqual(len(wire.frames), frames)
        self.assertIsNone(await gateway._begin(erid='rejected_cancel_output'))

    async def test_repeated_idle_cancel_then_genuine_B_has_no_spurious_native_response(self):
        gateway, adapter, wire, control, buf = await self.gateway()
        sink = wire.framework = FrameworkHandover(None, lambda event: wire.q.put_nowait(json.dumps(event)))
        before = len(wire.commands)  # fixture has already ACKed its initial idle owner
        await gateway.on_event({'type': 'response.cancel'})
        await gateway.on_event({'type': 'response.cancel'})
        self.assertEqual(sink.epoch, 0); self.assertEqual(sink.aliases, [])
        self.assertIsNone(gateway.user_item); self.assertTrue(gateway._input_output_fenced)
        self.assertFalse(adapter._input_failed)
        self.assertEqual([e['type'] for e in wire.commands[before:]],
                         ['input.cancel', 'session.update', 'input.cancel', 'session.update'])
        await self.voice(gateway)
        self.assertIsNotNone(gateway.user_item)
        self.assertEqual(buf.utt_input_item_id, gateway.user_item)
        self.assertFalse(gateway._input_output_fenced)



class CancelAdapterOrderingTests(unittest.IsolatedAsyncioTestCase):
    make = ingress.AdapterIngressTests.make
    cancel = ingress.AdapterIngressTests.cancel

    async def test_metadata_only_clear_ack_serializes_new_ack_and_idle_before_pcm(self):
        adapter = await self.make(); adapter.ws.auto_ack = True
        await adapter.send_audio(np.ones(320, np.float32), input_item_id='A')
        adapter.ws.auto_ack = False
        clear = asyncio.create_task(adapter.send_audio(np.empty(0, np.float32), input_item_id=None))
        self.addAsyncCleanup(self.cancel, clear)
        await adapter.ws.wait_events(3)
        new = asyncio.create_task(adapter.send_audio(np.ones(320, np.float32), input_item_id='B'))
        idle = asyncio.create_task(adapter.send_audio(np.zeros(320, np.float32)))
        self.addAsyncCleanup(self.cancel, new); self.addAsyncCleanup(self.cancel, idle)
        await asyncio.sleep(0)
        self.assertEqual(len(adapter.ws.events), 3)
        adapter.ws.ack(None); await clear
        await adapter.ws.wait_events(4)
        self.assertEqual(adapter.ws.events[3]['session'], {'metadata': {'input_item_id': 'B'}})
        self.assertEqual([owner for owner, pcm in adapter.ws.pcm], ['A'])
        adapter.ws.ack('B'); await asyncio.gather(new, idle)
        self.assertEqual([owner for owner, pcm in adapter.ws.pcm], ['A', 'B', 'B'])
        self.assertTrue(all(pcm.size for owner, pcm in adapter.ws.pcm))

    async def test_clear_or_new_ack_failure_fails_closed_no_pcm_or_output(self):
        for failed_owner in (None, 'B'):
            with self.subTest(failed_owner=failed_owner):
                adapter = await self.make(); adapter.ws.auto_ack = True
                await adapter.send_audio(np.ones(320, np.float32), input_item_id='A')
                if failed_owner == 'B':
                    await adapter.cancel_input()
                adapter.ws.auto_ack = False
                count = len(adapter.ws.events)
                task = asyncio.create_task(adapter.send_audio(np.empty(0, np.float32), input_item_id=failed_owner))
                self.addAsyncCleanup(self.cancel, task)
                await adapter.ws.wait_events(count + 1)
                adapter.ws.ack('WRONG')
                with self.assertRaises(RuntimeError): await task
                with self.assertRaises(RuntimeError): await adapter.send_audio(np.ones(320, np.float32))
                adapter.ws.emit({'type': 'response.output_text.delta', 'response_id': 'late', 'delta': 'old'})
                await asyncio.sleep(0); await asyncio.sleep(0)
                self.assertTrue(adapter.q.empty())
                self.assertEqual(len(adapter.ws.pcm), 1)

    async def test_repeated_explicit_clear_is_a_fresh_metadata_only_ack(self):
        adapter = await self.make(); adapter.ws.auto_ack = True
        await adapter.send_audio(np.empty(0, np.float32), input_item_id=None)
        await adapter.send_audio(np.empty(0, np.float32), input_item_id=None)
        self.assertEqual([e['session'] for e in adapter.ws.events],
                         [{'metadata': {'input_item_id': None}}] * 2)
        self.assertNotEqual(adapter.ws.events[0]['event_id'], adapter.ws.events[1]['event_id'])
        self.assertEqual(adapter.ws.pcm, [])

    async def test_lifecycle_cancel_then_exact_clear_then_B_ack_and_pcm_under_one_lock(self):
        adapter = await self.make(); adapter.ws.auto_ack = True
        await adapter.send_audio(np.ones(320, np.float32), input_item_id='A')
        adapter.ws.auto_ack = False
        task = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(4)
        cancel, clear = adapter.ws.events[2:]
        self.assertEqual(cancel['type'], 'input.cancel')
        self.assertEqual(set(cancel), {'type', 'event_id'})
        self.assertEqual(clear['session'], {'metadata': {'input_item_id': None}})
        self.assertNotEqual(cancel['event_id'], clear['event_id'])
        new = asyncio.create_task(adapter.send_audio(np.ones(320, np.float32), input_item_id='B'))
        idle = asyncio.create_task(adapter.send_audio(np.zeros(320, np.float32)))
        self.addAsyncCleanup(self.cancel, new); self.addAsyncCleanup(self.cancel, idle)
        await asyncio.sleep(0)
        self.assertEqual(len(adapter.ws.events), 4)
        self.assertEqual([owner for owner, _ in adapter.ws.pcm], ['A'])
        adapter.ws.ack(None); await task
        await adapter.ws.wait_events(5)
        self.assertTrue(adapter._input_output_fenced)
        self.assertEqual(adapter.ws.events[4]['session'], {'metadata': {'input_item_id': 'B'}})
        self.assertEqual([owner for owner, _ in adapter.ws.pcm], ['A'])
        adapter.ws.ack('B'); await asyncio.gather(new, idle)
        self.assertFalse(adapter._input_output_fenced)
        self.assertEqual([owner for owner, _ in adapter.ws.pcm], ['A', 'B', 'B'])

    async def test_lifecycle_cancel_and_clear_rejection_fail_closed_even_beside_exact_echo(self):
        for rejected in ('input.cancel', 'session.update'):
            for after_echo in (False, True):
                with self.subTest(rejected=rejected, after_echo=after_echo):
                    adapter = await self.make(); adapter.ws.auto_ack = True
                    await adapter.send_audio(np.ones(320, np.float32), input_item_id='A')
                    adapter.ws.auto_ack = False
                    task = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, task)
                    await adapter.ws.wait_events(4)
                    eid = next(e['event_id'] for e in adapter.ws.events[2:] if e['type'] == rejected)
                    if after_echo: adapter.ws.ack(None)
                    adapter.ws.emit({'type': 'error', 'error': {'event_id': eid, 'code': 'rejected'}})
                    if not after_echo: adapter.ws.ack(None)
                    with self.assertRaises(RuntimeError): await task
                    self.assertTrue(adapter._input_failed)
                    self.assertTrue(adapter._input_output_fenced)
                    self.assertIsNone(adapter._input_ack)
                    with self.assertRaises(RuntimeError):
                        await adapter.send_audio(np.ones(320, np.float32), input_item_id='B')
                    self.assertIsNone(adapter._input_event({'rid': 'late_old'}))
                    self.assertEqual(len(adapter.ws.pcm), 1)

    async def test_lifecycle_wrong_missing_or_nonbarrier_ack_cannot_admit(self):
        for receipt in ('wrong_owner', 'wrong_event', 'missing_owner', 'audio.cancelled', 'response.done'):
            with self.subTest(receipt=receipt):
                adapter = await self.make(); adapter._input_ack_timeout_s = .05
                task = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, task)
                await adapter.ws.wait_events(2)
                eid = adapter.ws.events[-1]['event_id']
                if receipt == 'wrong_owner': adapter.ws.ack('WRONG')
                elif receipt == 'wrong_event':
                    adapter.ws.emit({'type': 'session.updated', 'event_id': 'not_the_clear',
                                     'session': {'metadata': {'input_item_id': None}}})
                elif receipt == 'missing_owner':
                    adapter.ws.emit({'type': 'session.updated', 'event_id': eid, 'session': {'metadata': {}}})
                else:
                    adapter.ws.emit({'type': receipt, 'response_id': 'old_alias',
                                     'response': {'id': 'old_alias', 'status': 'cancelled'}})
                with self.assertRaises(RuntimeError): await task
                self.assertTrue(adapter._input_failed); self.assertTrue(adapter._input_output_fenced)
                self.assertIsNone(adapter._input_ack)
                self.assertEqual(adapter.ws.pcm, [])

    async def test_lifecycle_transport_failure_or_timeout_never_allows_new_pcm(self):
        for failing_type in ('input.cancel', 'session.update'):
            for timeout in (False, True):
                with self.subTest(failing_type=failing_type, timeout=timeout):
                    adapter = await self.make(); adapter._input_ack_timeout_s = .05
                    send = adapter.ws.send
                    async def failure(raw):
                        if json.loads(raw)['type'] == failing_type:
                            if timeout: await asyncio.Event().wait()
                            raise OSError('synthetic transport refusal')
                        await send(raw)
                    adapter.ws.send = failure
                    with self.assertRaises((OSError, RuntimeError)): await adapter.cancel_input()
                    self.assertTrue(adapter._input_failed); self.assertTrue(adapter._input_output_fenced)
                    self.assertIsNone(adapter._input_ack)
                    with self.assertRaises(RuntimeError): await adapter.send_audio(np.ones(320, np.float32))
                    self.assertEqual(adapter.ws.pcm, [])

    async def test_pending_A_ack_cannot_reopen_synchronous_cancel_fence(self):
        adapter = await self.make()
        a = asyncio.create_task(adapter.send_audio(np.empty(0, np.float32), input_item_id='A'))
        self.addAsyncCleanup(self.cancel, a); await adapter.ws.wait_events(1)
        cancel = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, cancel)
        await asyncio.sleep(0)  # local generation changes before waiting for the A write lock
        adapter.ws.ack('A')
        adapter.ws.emit({'type': 'response.output_text.delta', 'response_id': 'late_A', 'delta': 'old'})
        await a; await adapter.ws.wait_events(3)
        self.assertTrue(adapter._input_output_fenced)
        self.assertTrue(adapter.q.empty())
        self.assertIsNone(adapter._input_rids['late_A'])
        adapter.ws.ack(None); await cancel
        adapter.ws.auto_ack = True
        await adapter.send_audio(np.ones(320, np.float32), input_item_id='B')
        self.assertIsNone(adapter._input_event({'rid': 'late_A'}))
        self.assertIsNotNone(adapter._input_event({'rid': 'fresh_B'}))

    async def test_repeated_idle_lifecycle_cancel_is_safe_without_alias_or_pcm(self):
        adapter = await self.make(); adapter.ws.auto_ack = True
        before = json.dumps(adapter.cfg, sort_keys=True)
        for _ in range(3): await adapter.cancel_input()
        self.assertEqual([e['type'] for e in adapter.ws.events], ['input.cancel', 'session.update'] * 3)
        self.assertEqual(len({e['event_id'] for e in adapter.ws.events}), 6)
        self.assertEqual(adapter.ws.pcm, []); self.assertEqual(adapter._input_rids, {})
        self.assertTrue(adapter._input_output_fenced); self.assertFalse(adapter._input_failed)
        self.assertEqual(json.dumps(adapter.cfg, sort_keys=True), before)
        self.assertTrue(all(e['session'] == {'metadata': {'input_item_id': None}}
                            for e in adapter.ws.events if e['type'] == 'session.update'))

    async def test_unbound_native_error_during_lifecycle_barrier_fails_closed(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(2)
        adapter.ws.emit({'type': 'error', 'error': {'code': 'internal_error'}})
        adapter.ws.ack(None)
        with self.assertRaises(RuntimeError): await task
        self.assertTrue(adapter._input_failed)
        self.assertEqual(adapter.ws.pcm, [])

    async def test_caller_cancelled_during_native_cancel_send_settles_owned_wait(self):
        adapter = await self.make(); entered = asyncio.Event()
        async def held(raw):
            entered.set(); await asyncio.Event().wait()
        adapter.ws.send = held
        task = asyncio.create_task(adapter.cancel_input()); self.addAsyncCleanup(self.cancel, task)
        await asyncio.wait_for(entered.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(adapter._input_failed); self.assertTrue(adapter._input_output_fenced)
        self.assertIsNone(adapter._input_ack)
        self.assertFalse(any(t.get_coro().__qualname__.endswith('_cancel_input_ordered')
                             for t in asyncio.all_tasks() if not t.done()))
        with self.assertRaises(RuntimeError): await adapter.send_audio(np.ones(320, np.float32))
