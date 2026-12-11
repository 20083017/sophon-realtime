"""Ordered native metadata/PCM ingress, using synthetic in-memory wire peers only."""
import asyncio
import base64
import copy
import json
import unittest
from unittest.mock import patch

import numpy as np

from live.sophon_live.adapters import VllmOmniAdapter
from live.sophon_live import realtime
from live.tests import test_s1b_direct_readonly as direct


class NativeWire:
    def __init__(self):
        self.events = []
        self.pcm = []
        self.owner = None
        self.inbound = asyncio.Queue()
        self.changed = asyncio.Event()
        self.auto_ack = False

    async def send(self, raw):
        event = json.loads(raw)
        self.events.append(event)
        if event['type'] == 'input_audio_buffer.append':
            pcm = np.frombuffer(base64.b64decode(event['audio']), '<f4').copy()
            self.pcm.append((self.owner, pcm))
        elif self.auto_ack and 'metadata' in event.get('session', {}):
            self.ack(event['session']['metadata']['input_item_id'])
        self.changed.set()

    def ack(self, owner):
        self.owner = owner
        eid=next((e['event_id'] for e in reversed(self.events)
                  if e['type']=='session.update' and 'metadata' in e.get('session',{})),None)
        self.emit(dict(type='session.updated', event_id=eid, session={'metadata': {'input_item_id': owner}}))

    def emit(self, event):
        self.inbound.put_nowait(json.dumps(event))

    def __aiter__(self): return self

    async def __anext__(self):
        raw = await self.inbound.get()
        if raw is None: raise StopAsyncIteration
        return raw

    async def close(self): self.inbound.put_nowait(None)

    async def wait_events(self, count):
        async with asyncio.timeout(1):
            while len(self.events) < count:
                self.changed.clear()
                await self.changed.wait()


class AdapterIngressTests(unittest.IsolatedAsyncioTestCase):
    async def make(self):
        adapter = VllmOmniAdapter('unused', 'unused')
        adapter.ws = NativeWire()
        adapter.cfg = {'instructions': 'Frozen synthetic policy', 'metadata': {'unrelated': 'retained'},
                       'extra_body': {'tools': [{'name': 'synthetic'}], 'history': [], 'language': 'zh'}}
        adapter._tasks = [asyncio.create_task(adapter._recv())]
        self.addAsyncCleanup(adapter.close)
        return adapter

    async def cancel(self, task):
        if not task.done(): task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def test_metadata_only_exact_echo_before_pcm_and_frozen_cfg(self):
        adapter = await self.make(); before = copy.deepcopy(adapter.cfg)
        stale = asyncio.get_running_loop().create_future(); adapter._acks['old_update'] = stale
        pcm = np.arange(19, dtype=np.float32) / 32768
        task = asyncio.create_task(adapter.send_audio(pcm, input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1)
        update = adapter.ws.events[0]
        self.assertEqual(update['type'], 'session.update')
        self.assertEqual(update['session'], {'metadata': {'input_item_id': 'input_A'}})
        self.assertTrue(update['event_id'])
        self.assertEqual(adapter.ws.pcm, [])
        adapter.ws.emit(dict(type='session.updated', session={'instructions': 'unrelated'}))
        await asyncio.sleep(0)
        self.assertFalse(task.done()); self.assertEqual(adapter.ws.pcm, [])
        adapter.ws.ack('input_A'); await asyncio.wait_for(task, 1)
        self.assertEqual(adapter.cfg, before); self.assertFalse(stale.done())
        self.assertEqual(adapter.ws.pcm[0][0], 'input_A')
        np.testing.assert_array_equal(adapter.ws.pcm[0][1], pcm)
        self.assertEqual(adapter.ws.events[1]['sample_rate_hz'], 16000)
        self.assertEqual(adapter.ws.events[1]['format'], 'pcm_f32le')

    async def test_wrong_echo_fails_closed_and_does_not_allow_idle_fallback(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.send_audio(np.ones(320, np.float32), input_item_id='input_B'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1); adapter.ws.ack('input_A')
        with self.assertRaises(RuntimeError): await asyncio.wait_for(task, 1)
        with self.assertRaises(RuntimeError): await adapter.send_audio(np.zeros(320, np.float32))
        self.assertEqual(adapter.ws.pcm, []); self.assertIsNone(adapter._input_ack)

    async def test_stale_or_uncorrelated_rejection_cannot_accept_then_timeout(self):
        for event in (dict(type='session.updated', session={}),
                      dict(type='error', error={'event_id':'old_update', 'code':'refused'})):
            adapter = await self.make(); adapter._input_ack_timeout_s = .03
            task = asyncio.create_task(adapter.send_audio(np.ones(320, np.float32), input_item_id='input_B'))
            self.addAsyncCleanup(self.cancel, task)
            await adapter.ws.wait_events(1); adapter.ws.emit(event)
            with self.assertRaises(RuntimeError): await asyncio.wait_for(task, 1)
            self.assertEqual(adapter.ws.pcm, []); self.assertIsNone(adapter._input_ack)

    async def test_generic_same_owner_echo_is_not_a_latch_receipt(self):
        for event_id in (None, 'old_binding'):
            adapter=await self.make();adapter._input_ack_timeout_s=.03
            task=asyncio.create_task(adapter.send_audio(np.ones(320,np.float32),input_item_id='input_A'))
            self.addAsyncCleanup(self.cancel,task)
            await adapter.ws.wait_events(1)
            ack=dict(type='session.updated',session={'metadata':{'input_item_id':'input_A'}})
            if event_id is not None:ack['event_id']=event_id
            adapter.ws.emit(ack)
            with self.assertRaises(RuntimeError):await asyncio.wait_for(task,1)
            self.assertEqual(adapter.ws.pcm,[])

    async def test_correlated_rejection_no_pcm_or_cfg_mutation(self):
        adapter = await self.make(); before = copy.deepcopy(adapter.cfg)
        task = asyncio.create_task(adapter.send_audio(np.ones(320, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1)
        adapter.ws.emit(dict(type='error', error={'event_id':adapter.ws.events[0]['event_id'],
                                                'code':'rejected', 'message':'PRIVATE synthetic detail'}))
        with self.assertRaises(RuntimeError) as caught: await asyncio.wait_for(task, 1)
        self.assertNotIn('PRIVATE', str(caught.exception))
        self.assertEqual(adapter.ws.pcm, []); self.assertEqual(adapter.cfg, before)

    async def test_timeout_no_pcm_pending_future_or_retry(self):
        adapter = await self.make(); adapter._input_ack_timeout_s = .01
        with self.assertRaises(RuntimeError):
            await adapter.send_audio(np.ones(320, np.float32), input_item_id='input_A')
        self.assertIsNone(adapter._input_ack); adapter.ws.ack('input_A')
        with self.assertRaises(RuntimeError):
            await adapter.send_audio(np.ones(320, np.float32), input_item_id='input_A')
        self.assertEqual(adapter.ws.pcm, [])

    async def test_audio_idle_and_ordinary_control_serialize_behind_latch(self):
        adapter = await self.make()
        a = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, a)
        await adapter.ws.wait_events(1)
        idle = asyncio.create_task(adapter.send_audio(np.zeros(2, np.float32)))
        control = asyncio.create_task(adapter.set_instructions('Ordinary compatible update'))
        self.addAsyncCleanup(self.cancel, idle); self.addAsyncCleanup(self.cancel, control)
        await asyncio.sleep(0)
        self.assertEqual(len(adapter.ws.events), 1)
        adapter.ws.ack('input_A')
        await asyncio.wait_for(asyncio.gather(a, idle), 1)
        await adapter.ws.wait_events(4)
        self.assertEqual([e['type'] for e in adapter.ws.events],
                         ['session.update', 'input_audio_buffer.append', 'input_audio_buffer.append', 'session.update'])
        self.assertEqual([o for o, _ in adapter.ws.pcm], ['input_A', 'input_A'])
        adapter.ws.emit(dict(type='session.updated', session={}))
        self.assertEqual(await asyncio.wait_for(control, 1), (True, None))

    async def test_two_owners_never_interleave_update_and_pcm(self):
        adapter = await self.make()
        a = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        b = asyncio.create_task(adapter.send_audio(np.ones(5, np.float32)*2, input_item_id='input_B'))
        self.addAsyncCleanup(self.cancel, a); self.addAsyncCleanup(self.cancel, b)
        await adapter.ws.wait_events(1); adapter.ws.ack('input_A')
        await adapter.ws.wait_events(3)
        self.assertEqual(len(adapter.ws.pcm), 1)
        adapter.ws.ack('input_B'); await asyncio.wait_for(asyncio.gather(a, b), 1)
        self.assertEqual([o for o, _ in adapter.ws.pcm], ['input_A', 'input_B'])
        self.assertEqual([e['type'] for e in adapter.ws.events],
                         ['session.update', 'input_audio_buffer.append']*2)

    async def test_cancel_latch_wakes_lock_waiter_without_pcm(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1)
        idle = asyncio.create_task(adapter.send_audio(np.zeros(2, np.float32)))
        self.addAsyncCleanup(self.cancel, idle)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        with self.assertRaises(RuntimeError): await asyncio.wait_for(idle, 1)
        self.assertIsNone(adapter._input_ack); self.assertEqual(adapter.ws.pcm, [])
        self.assertFalse(adapter._write_lock.locked())

    async def test_close_aborts_pending_latch_and_awaits_receive(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1); await asyncio.wait_for(adapter.close(), 1)
        await asyncio.gather(task, return_exceptions=True)
        self.assertIsNone(adapter._input_ack); self.assertEqual(adapter._tasks, [])
        self.assertEqual(adapter.ws.pcm, [])

    async def test_legacy_audio_and_explicit_clear_and_same_owner_cache(self):
        adapter = await self.make(); adapter.ws.auto_ack = True
        await adapter.send_audio(np.ones(1, np.float32))
        self.assertEqual([e['type'] for e in adapter.ws.events], ['input_audio_buffer.append'])
        await adapter.send_audio(np.ones(2, np.float32), input_item_id='input_A')
        await adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A')
        await adapter.send_audio(np.ones(4, np.float32), input_item_id=None)
        updates = [e['session'] for e in adapter.ws.events if e['type']=='session.update']
        self.assertEqual(updates, [{'metadata':{'input_item_id':'input_A'}}, {'metadata':{'input_item_id':None}}])
        self.assertEqual([o for o, _ in adapter.ws.pcm], [None, 'input_A', 'input_A', None])

    async def test_invalid_owner_rejected_before_any_write(self):
        adapter = await self.make()
        for owner in ('', 'a'*129, 'Ａ', 1, True, [], {}):
            with self.subTest(owner=owner):
                with self.assertRaises(ValueError):
                    await adapter.send_audio(np.ones(1, np.float32), input_item_id=owner)
        self.assertEqual(adapter.ws.events, [])
        adapter.ws.auto_ack = True
        await adapter.send_audio(np.ones(1, np.float32), input_item_id='x'*128)


class DirectAudioIngressTests(unittest.IsolatedAsyncioTestCase):
    make = direct.DirectGatewayTests.make
    set_instructions = direct.DirectGatewayTests.set_instructions
    cancel = AdapterIngressTests.cancel

    async def gateway(self, detector='energy'):
        session = await self.make()
        session.in_fmt = ('pcm', 16000)  # Identity resampling is valid only for 16k source PCM.
        adapter = VllmOmniAdapter('unused', 'unused'); adapter.ws = NativeWire(); adapter.ws.auto_ack = True
        adapter._tasks = [asyncio.create_task(adapter._recv())]
        session.engine = adapter
        self.enterContext(patch.object(realtime, 'VAD_KIND', detector))
        self.enterContext(patch.object(realtime, 'VAD_E_START_MS', 100))
        self.enterContext(patch.object(realtime, 'VAD_E_STOP_MS', 100))
        self.enterContext(patch.object(realtime, 'VAD_START_MS', 96))
        self.enterContext(patch.object(realtime, 'VAD_STOP_MS', 96))
        return session, adapter.ws

    async def append(self, session, pcm):
        await session.on_event(dict(type='input_audio_buffer.append',
            audio=base64.b64encode(pcm.astype('<i2').tobytes()).decode()))

    def pcm(self, wire):
        return np.concatenate([pcm for _, pcm in wire.pcm]) if wire.pcm else np.zeros(0, np.float32)

    async def two_turns(self, detector, frame):
        session, wire = await self.gateway(detector)
        if detector == 'silero':
            class SyntheticSilero:
                def run(self, _, feed):
                    p = .9 if np.any(feed['input'][0, 64:]) else .01
                    return np.array([[p]], np.float32), feed['state']
            self.enterContext(patch.object(realtime, '_silero', return_value=SyntheticSilero()))
        warm = np.zeros(frame*12, np.int16)
        first = np.full(frame*6, 3000, np.int16)
        silence = np.zeros(frame*12, np.int16)
        second = np.arange(frame*6, dtype=np.int16) % 200 + 4000
        source = np.concatenate([warm, first, silence, second, silence])
        for offset in range(0, len(source), 197):
            await self.append(session, source[offset:offset+197])
        expected = source.astype(np.float32)/32768
        np.testing.assert_array_equal(self.pcm(wire), expected)
        started = [e['item_id'] for e in session.ws.events if e['type']=='input_audio_buffer.speech_started']
        self.assertEqual(len(started), 2); self.assertNotEqual(*started)
        owners = np.concatenate([np.full(len(pcm), owner, dtype=object) for owner, pcm in wire.pcm])
        a0 = len(warm); b0 = a0+len(first)+len(silence)
        self.assertTrue(all(o == started[0] for o in owners[a0:a0+len(first)]))
        self.assertTrue(all(o == started[1] for o in owners[b0:b0+len(second)]))
        self.assertFalse(session.vad_on)
        self.assertTrue(session._inputs[started[1]]['endpoint'].is_set())
        self.assertEqual(len([e for e in wire.events if e['type']=='session.update']), 3)

    async def test_energy_a_to_b_exact_pcm_and_remainders(self): await self.two_turns('energy', 320)

    async def test_silero_a_to_b_exact_pcm_and_remainders(self): await self.two_turns('silero', 512)

    async def test_rejected_candidate_is_discarded_without_changing_prior_owner(self):
        session, wire = await self.gateway()
        session._user('input_A')
        await self.append(session, np.zeros(320*12, np.int16))
        before = len(self.pcm(wire))
        candidate = np.full(320*2, 3000, np.int16)
        await self.append(session, candidate)
        self.assertEqual(len(self.pcm(wire)), before)
        rejected = np.zeros(320*3, np.int16)
        await self.append(session, rejected)
        np.testing.assert_array_equal(self.pcm(wire)[before:], rejected/32768)
        self.assertTrue(all(owner == 'input_A' for owner, _ in wire.pcm))
        self.assertEqual(session.user_item, 'input_A')

    async def test_idle_silence_discards_candidate_and_endpoints_active_input(self):
        session, wire = await self.gateway()
        await self.append(session, np.zeros(320*12, np.int16))
        await self.append(session, np.full(320*6, 3000, np.int16))
        item = session.user_item
        self.assertTrue(session.vad_on)
        await session._ingest_audio(np.zeros(1600, np.float32), idle=True)
        self.assertFalse(session.vad_on); self.assertTrue(session._inputs[item]['endpoint'].is_set())
        self.assertEqual(wire.pcm[-1][0], item)
        await self.append(session, np.full(320*2, 3000, np.int16))
        before = len(self.pcm(wire))
        await session._ingest_audio(np.zeros(1600, np.float32), idle=True)
        self.assertEqual(len(self.pcm(wire))-before, 1600)
        self.assertEqual(session.user_item, item)

    async def test_held_audio_release_uses_same_onset_latch(self):
        session, wire = await self.gateway()
        await self.append(session, np.zeros(320*12, np.int16))
        source = np.full(320*6, .1, np.float32)
        session.held = [source[:197], source[197:]]; session.hold = {'id':'held'}
        await session._release_hold()
        self.assertFalse(session.held); self.assertIsNone(session.hold)
        np.testing.assert_array_equal(self.pcm(wire)[-len(source):], source)
        self.assertTrue(all(owner == session.user_item for owner, pcm in wire.pcm if np.any(pcm)))

    async def test_ambiguous_long_candidate_rolls_and_close_cleans_buffers(self):
        session, wire = await self.gateway()
        # Keep the existing adaptive noise history representative of silence;
        # otherwise a constant long tone is correctly rejected as background.
        await self.append(session, np.zeros(320*250, np.int16))
        before = len(self.pcm(wire))
        with patch.object(realtime, 'VAD_E_START_MS', 10000):
            await self.append(session, np.full(320*110, 3000, np.int16))
            await session._ingest_audio(np.zeros(1600, np.float32), idle=True)
        self.assertEqual(len(self.pcm(wire)), before)
        self.assertFalse(session.closed); self.assertFalse(session._direct_audio_failed)
        self.assertEqual(session._direct_candidate_samples, 32000)
        self.assertEqual(session._direct_evicted_samples, 4800)
        await session.close()
        self.assertEqual(session._direct_candidate, [])
        self.assertEqual(session._direct_audio_rem.size, 0)

    async def test_failed_native_ack_no_candidate_pcm_or_later_idle(self):
        session, wire = await self.gateway()
        await self.append(session, np.zeros(320*12, np.int16))
        before = len(self.pcm(wire)); wire.auto_ack = False
        session.engine._input_ack_timeout_s = .01
        await self.append(session, np.full(320*6, 3000, np.int16))
        errors = [event for event in session.ws.events if event['type']=='error']
        self.assertEqual(len(errors), 1); self.assertEqual(errors[0]['error']['code'], 'server_error')
        self.assertTrue(session.closed); self.assertTrue(session.ws.closed)
        self.assertEqual(len(self.pcm(wire)), before)
        with self.assertRaises(RuntimeError): await session._ingest_audio(np.zeros(1600, np.float32), idle=True)
        self.assertEqual(len(self.pcm(wire)), before)

    async def test_legacy_audio_path_remains_whole_chunk_and_unscoped(self):
        session, wire = await self.gateway(); session.tool_execution_policy = None
        source = np.zeros(997, np.float32)
        await session._ingest_audio(source)
        self.assertEqual([e['type'] for e in wire.events], ['input_audio_buffer.append'])
        np.testing.assert_array_equal(wire.pcm[0][1], source)


    async def test_gateway_idle_waits_behind_new_onset_latch(self):
        session, wire = await self.gateway()
        session._user('input_A')
        await self.append(session, np.zeros(320*12, np.int16))
        before = len(wire.events); samples_before = len(self.pcm(wire))
        wire.auto_ack = False
        source = np.full(320*6, 3000, np.int16)
        pending = asyncio.create_task(self.append(session, source))
        self.addAsyncCleanup(self.cancel, pending)
        await wire.wait_events(before+1)
        item = session.user_item
        self.assertNotEqual(item, 'input_A')
        idle = asyncio.create_task(session._ingest_audio(np.zeros(1600, np.float32), idle=True))
        self.addAsyncCleanup(self.cancel, idle)
        await asyncio.sleep(0)
        self.assertEqual(len(self.pcm(wire)), samples_before)
        self.assertEqual(wire.events[-1]['session'], {'metadata':{'input_item_id':item}})
        wire.ack(item); await asyncio.wait_for(asyncio.gather(pending, idle), 1)
        np.testing.assert_array_equal(self.pcm(wire)[samples_before:],
            np.concatenate([source.astype(np.float32)/32768, np.zeros(1600, np.float32)]))
        self.assertTrue(all(owner == item for owner, pcm in wire.pcm if np.any(pcm)))

    async def test_gateway_cancellation_fences_pcm_and_drops_pending_remainder(self):
        session, wire = await self.gateway()
        await self.append(session, np.zeros(320*12, np.int16))
        before = len(wire.events); samples_before = len(self.pcm(wire)); wire.auto_ack = False
        pending = asyncio.create_task(self.append(session, np.full(320*6+123, 3000, np.int16)))
        self.addAsyncCleanup(self.cancel, pending)
        await wire.wait_events(before+1)
        pending.cancel()
        with self.assertRaises(asyncio.CancelledError): await pending
        self.assertFalse(session._direct_candidate); self.assertEqual(session._direct_audio_rem.size, 0)
        self.assertFalse(session._direct_audio_lock.locked()); self.assertIsNone(session.engine._input_ack)
        self.assertEqual(len(self.pcm(wire)), samples_before)
        with self.assertRaises(RuntimeError): await session._ingest_audio(np.zeros(1600, np.float32), idle=True)

    async def test_idle_preserves_partial_source_frame_and_sample_order(self):
        session, wire = await self.gateway()
        await self.append(session, np.zeros(320*12, np.int16))
        samples_before = len(self.pcm(wire))
        source = np.full(320*4+123, 3000, np.int16)
        await self.append(session, source)
        self.assertEqual(len(self.pcm(wire)), samples_before)
        idle = np.zeros(1600, np.float32)
        await session._ingest_audio(idle, idle=True)
        tail = np.zeros(197, np.int16)
        await self.append(session, tail)
        np.testing.assert_array_equal(self.pcm(wire)[samples_before:],
            np.concatenate([source.astype(np.float32)/32768, idle, tail.astype(np.float32)]))
        self.assertEqual(session._direct_audio_rem.size, 0)

    async def test_silero_unavailable_reuses_existing_energy_fallback(self):
        session, wire = await self.gateway('silero')
        source = np.concatenate([np.zeros(320*12, np.int16), np.full(320*6, 3000, np.int16)])
        with patch.object(realtime, '_silero', return_value=None):
            for offset in range(0, len(source), 197):
                await self.append(session, source[offset:offset+197])
        self.assertEqual(session._direct_frame_samples, 320)
        self.assertTrue(session.vad_on)
        np.testing.assert_array_equal(self.pcm(wire), source.astype(np.float32)/32768)



class AdapterBlockedWriteTests(unittest.IsolatedAsyncioTestCase):
    make = AdapterIngressTests.make
    cancel = AdapterIngressTests.cancel
    async def test_stalled_metadata_write_is_bounded_and_cancelled_without_pcm(self):
        adapter = await self.make(); adapter._input_ack_timeout_s = .01
        cleaned = asyncio.Event()
        async def stalled(raw):
            try: await asyncio.Event().wait()
            finally: cleaned.set()
        adapter.ws.send = stalled
        with self.assertRaises(RuntimeError):
            await adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A')
        self.assertTrue(cleaned.is_set()); self.assertIsNone(adapter._input_ack)
        self.assertFalse(adapter._write_lock.locked()); self.assertEqual(adapter.ws.pcm, [])

    async def test_correlated_rejection_observed_after_echo_still_fences_pcm(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1)
        adapter.ws.ack('input_A')
        adapter.ws.emit(dict(type='error', event_id=adapter.ws.events[0]['event_id'], error={'code':'rejected'}))
        with self.assertRaises(RuntimeError): await asyncio.wait_for(task, 1)
        self.assertEqual(adapter.ws.pcm, [])

    async def test_receive_close_rejects_pending_latch_without_pcm(self):
        adapter = await self.make()
        task = asyncio.create_task(adapter.send_audio(np.ones(3, np.float32), input_item_id='input_A'))
        self.addAsyncCleanup(self.cancel, task)
        await adapter.ws.wait_events(1); adapter.ws.inbound.put_nowait(None)
        with self.assertRaises(RuntimeError): await asyncio.wait_for(task, 1)
        self.assertEqual(adapter.ws.pcm, []); self.assertIsNone(adapter._input_ack)
