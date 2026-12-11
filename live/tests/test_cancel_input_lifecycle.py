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


class CancelInputLifecycleTests(unittest.IsolatedAsyncioTestCase):
    make = roundtrip.NativeRoundtripTests.make

    async def gateway(self, *, controlled=False):
        gateway, adapter, wire, control, buf, route, updates = await self.make()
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
        wire.q.put_nowait(json.dumps({'type': 'error', 'error': {'code': 'synthetic_barrier'}}))
        # The ordered receiver reaches this sentinel only after the gap text.
        sentinel = await asyncio.wait_for(adapter.q.get(), 1)
        self.assertEqual(sentinel['t'], 'error'); self.assertTrue(adapter.q.empty())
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


    async def test_real_project_zero_yields_prevent_sink_alias_then_valid_B_reaches_gateway(self):
        import test_cancel_native_projection as projection
        gateway, adapter, wire, control, buf = await self.gateway()
        plugin = control._ctx.plugin
        namespace = dict(plugin.plan_append.__func__.__globals__)
        namespace.update(DuplexDataPlane=object, LEAD_TRIM=0, REP_GUARD=False)
        namespace = projection.original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], namespace)
        plane = namespace['SophonDataPlane'](plugin, lambda *args: 'synthetic_audio')
        plugin.data_plane = plane
        aliases = []
        def source_to_sink(rid, alias):
            events = list(plane.project({'data_plane_outputs': [projection.output(rid)]}))
            # Approved P0's sink boundary: no projected events means NO alias
            # allocation/fallback. This fake only replaces the framework sink.
            if events:
                aliases.append(alias)
                wire.q.put_nowait(json.dumps({'type': 'response.created', 'response': {'id': alias}}))
                for event in events:
                    if event.get('text'):
                        wire.q.put_nowait(json.dumps({'type': 'response.output_text.delta',
                            'response_id': alias, 'delta': event['text']}))
            return events
        def plan(rid):
            payload = buf._payload('reply'); buf._accept_reply(bytes(buf.utt))
            _, info = projection.native.plan_reply(plugin, buf, payload, rid)
            info['raw'] = ''
            return info
        await self.voice(gateway); a = gateway.user_item
        old = plan('request_A'); self.assertEqual(old['input_item_id'], a)
        self.assertTrue(source_to_sink('request_A', 'alias_A'))
        async with asyncio.timeout(1):
            while adapter.q.empty(): await asyncio.sleep(0)
        queued = await adapter.q.get()
        await gateway._begin(erid='alias_A')
        await gateway.on_event({'type': 'response.cancel'})
        self.assertEqual(source_to_sink('request_A', 'forbidden_gap_alias'), [])
        await self.voice(gateway); b = gateway.user_item
        new = plan('request_B'); self.assertEqual(new['input_item_id'], b)
        self.assertNotEqual(a, b)
        self.assertEqual(source_to_sink('request_A', 'forbidden_late_A_alias'), [])
        adapter.q.put_nowait(queued)
        self.assertTrue(source_to_sink('request_B', 'alias_B'))
        pump = asyncio.create_task(gateway._engine_events()); gateway.tasks.append(pump)
        async with asyncio.timeout(1):
            while 'alias_B' not in gateway._native_responses: await asyncio.sleep(0)
        self.assertEqual(aliases, ['alias_A', 'alias_B'])
        self.assertEqual(gateway.resp['_owner'][2], b)
        self.assertEqual([e['delta'] for e in gateway.ws.events
                          if e['type'] == 'response.output_audio_transcript.delta'], ['synthetic caption'])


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
                    await adapter.send_audio(np.empty(0, np.float32), input_item_id=None)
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
