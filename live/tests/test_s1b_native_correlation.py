"""Original Tag buffer/request/bridge methods with offline numeric and transport boundaries."""
import asyncio
import base64
from collections.abc import Mapping
import copy
from dataclasses import dataclass, field
import json
import io
import wave
import logging
import os
import threading
import time
from types import SimpleNamespace
import unittest

import numpy as np

from test_logging_boundaries import original_classes
from test_logging_contract import ROOT, load_helper

LU = load_helper(ROOT / 'tag/plugin/sophon_realtime/logging_utils.py')
TOOLS = load_helper(ROOT / 'tag/plugin/sophon_realtime/tools.py')
TOOL_DIAGNOSTICS = load_helper(ROOT / 'tag/plugin/sophon_realtime/tool_diagnostics.py')
RAW_CALL = '<tool_call>{"name":"mario_skill","arguments":{"skill":"vehicle_query","params":{"vehicle_id":"DEMO_CAR"}}}</tool_call>'


def native_fixture():
    """Import no vLLM/model packages; compile whole original owned AST definitions."""
    logger = logging.getLogger('native_correlation_fixture')
    logger.handlers = [logging.NullHandler()]; logger.propagate = False
    ns = dict(dataclass=dataclass, field=field, threading=threading, time=time, os=os,
              np=np, base64=base64, copy=copy, Mapping=Mapping, Context=LU.Context,
              Output=LU.Output, emit=LU.emit, logger=logger, _diag=LU.Context(logger, 'tag'),
              PcmAppendBuffer=object, PcmAppendReservation=object, DuplexModelPlugin=object,
              DuplexRuntimeConfigError=ValueError, DuplexAppendPlan=lambda **kw: SimpleNamespace(**kw),
              NATIVE_SPEECH_CONTROL_V1=False, SR=16000, VAD_MINSTAT=False, MERGE_WINDOW=2.,
              RES_TIMEOUT=15., PERIODIC_S=0, CHECKS=[10.], THRS=[.9], IGNORE_SHORT=False,
              FALLBACK_S=2., BC_RESUME=False, MIN_RELEASE=0, MIN_RELEASE_AFTER=0,
              SPEC_AT=0, SPEC_MIN_SPEECH=.3, RETRY_MAX=3, VISION=False,
              HIST_TURNS=8, HIST_SEC=120, _tools=TOOLS, _tool_diagnostics=TOOL_DIAGNOSTICS, _display=lambda text, _: text,
              SYS={'en': 'synthetic instructions', 'zh': 'synthetic instructions'})
    ns = original_classes('tag/plugin/sophon_realtime/duplex.py',
                          ['_Res', 'SophonBuffer', 'SophonRealtimeDuplexPlugin', '_request_diag', '_trim_said'], ns)
    plugin = object.__new__(ns['SophonRealtimeDuplexPlugin'])
    plugin._reqs, plugin._bufs, plugin._keys = {}, {}, {}
    plugin._spec_rid, plugin._spec_pending, plugin._orphan_say = {}, {}, {}
    plugin._spec_lock = threading.Lock()
    events = []
    plugin.bridge = SimpleNamespace(start=lambda: None, push=lambda key, event: events.append((key, event)))
    plugin.tok = SimpleNamespace(apply_chat_template=lambda messages, **kw: json.dumps(messages))
    buf = ns['SophonBuffer']()
    buf.tool_mode = 'client'; buf.bridge_key = 'synthetic_bridge'
    plugin._bufs[id(buf)] = buf; plugin._keys[buf.bridge_key] = buf
    return ns, plugin, buf, events


def append_audio(buf, amplitude=.1, samples=1920, *, allow_emit=False):
    return buf.prepare_append({'format': 'pcm_f32le', 'sample_rate_hz': 16000,
        'audio': base64.b64encode(np.full(samples, amplitude, np.float32).tobytes()).decode()},
        operation_id='synthetic_append', chunk_period_ms=20, allow_emit=allow_emit)


def plan_reply(plugin, buf, payload=None, request_id='synthetic_request'):
    payload = buf._payload('reply') if payload is None else payload
    plan = plugin.plan_append(request_id=request_id, fence=SimpleNamespace(session_id='native_fixture', epoch=0, turn_id=1),
        session_config=None, runtime_config={'lang': 'en', 'tool_mode': 'client', 'bridge_key': buf.bridge_key},
        seq=1, turn_seq=1, payload=payload, final=False, sampling_params=[])
    info = plugin._reqs[request_id]
    info['raw'] = RAW_CALL
    return plan, info


class NativeCorrelationTests(unittest.TestCase):
    def setUp(self):
        self.ns, self.plugin, self.buf, self.events = native_fixture()

    def test_latch_is_explicit_ascii_bounded_and_transactional(self):
        self.assertFalse(self.buf.input_correlation)
        for invalid in ('', 'bad.owner', 'a:b', 'a b', 'a' * 129, '名字', True, 1, [], {}):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError): self.buf.latch_input_item_id(invalid)
                self.assertFalse(self.buf.input_correlation)
                self.assertIsNone(self.buf.input_item_id)
        self.buf.latch_input_item_id('A_-09')
        self.buf.latch_input_item_id('A_-09')
        self.buf.latch_input_item_id(None)
        self.assertTrue(self.buf.input_correlation)
        self.assertIsNone(self.buf.input_item_id)
        with self.assertRaises(ValueError): self.buf.latch_input_item_id('A_-09')
        for index in range(255): self.buf.latch_input_item_id('id_' + str(index))
        self.buf.latch_input_item_id(None)
        self.assertEqual(len(self.buf.input_retired), 256)
        with self.assertRaises(ValueError): self.buf.latch_input_item_id('overflow')
        self.buf.latch_input_item_id(None)
        self.assertIsNone(self.buf.input_item_id)
        self.assertEqual(len(self.buf.input_retired), 256)

    def test_real_buffer_payload_freezes_before_accept_and_publishes(self):
        self.buf.latch_input_item_id('input_A')
        append_audio(self.buf)
        self.buf.pending_reply = True
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        payload = reservation.payload
        self.assertEqual(payload['input_item_id'], 'input_A')
        self.assertEqual(self.buf.speech_ms, 0)
        self.assertEqual(self.buf.prev_user_input_item_id, 'input_A')
        reservation.commit()
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.assertEqual(info['input_item_id'], 'input_A')
        payload['input_item_id'] = 'not_the_origin'
        self.plugin._announce(info)
        self.plugin._announce(info)
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0][1]['input_item_id'], 'input_A')
        self.assertEqual(self.events[0][1]['name'], 'mario_skill')

    def test_old_payload_planned_during_B_never_gets_B_owner(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); self.buf._accept_reply(bytes(self.buf.utt))
        self.buf.latch_input_item_id('input_B')
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.assertEqual(info['input_item_id'], 'input_A')
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_old_request_completing_during_B_does_not_publish(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        _, info = plan_reply(self.plugin, self.buf)
        self.buf.latch_input_item_id('input_B')
        self.plugin._announce(info)
        self.plugin._finish_reply('synthetic_request', completed=True)
        self.assertEqual(self.events, [])
        self.assertEqual(self.buf.call_entry, {})

    def test_missing_snapshot_does_not_inherit_current_owner(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply')
        payload.pop('input_item_id'); payload.pop('input_correlation')
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.assertIsNone(info['input_item_id'])
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_late_opt_in_cannot_relabel_preexisting_voiced_input(self):
        append_audio(self.buf)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertIsNone(info['input_item_id'])
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_quiet_old_preroll_does_not_poison_B_speech(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf, 0., 6400)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertEqual(info['input_item_id'], 'input_B')
        self.plugin._announce(info)
        self.assertEqual(self.events[0][1]['input_item_id'], 'input_B')

    def test_voiced_old_preroll_is_mixed_not_relabelled(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf, .1, 640)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertIsNone(info['input_item_id'])
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_quiet_remainder_does_not_poison_new_owned_voice(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf, 0., 160)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf, .1, 1760)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertEqual(info['input_item_id'], 'input_B')
        self.plugin._announce(info)
        self.assertEqual(self.events[0][1]['input_item_id'], 'input_B')

    def test_fragmented_remainder_cannot_dilute_old_voiced_owner(self):
        for old_amplitude in (0., .016):
            for split in (False, True):
                with self.subTest(old_amplitude=old_amplitude, split=split):
                    _, plugin, buf, events = native_fixture()
                    buf.latch_input_item_id('input_A')
                    append_audio(buf, old_amplitude, 160)
                    buf.latch_input_item_id('input_B')
                    if split:
                        append_audio(buf, 0., 159); append_audio(buf, .1, 1761)
                    else:
                        pcm=np.concatenate([np.zeros(159,np.float32),np.full(1761,.1,np.float32)])
                        buf.prepare_append({'format':'pcm_f32le','sample_rate_hz':16000,
                            'audio':base64.b64encode(pcm.tobytes()).decode()},
                            operation_id='fragmented',chunk_period_ms=20,allow_emit=False)
                    _, info=plan_reply(plugin,buf)
                    expected='input_B' if old_amplitude==0. else None
                    self.assertEqual(info['input_item_id'],expected)
                    plugin._announce(info)
                    self.assertEqual(len(events),int(expected is not None))

    def test_cross_owner_remainder_is_unbound_but_next_frames_keep_B(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf, .1, 160)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf, .1, 1760)
        self.assertIsNone(self.buf._payload('reply')['input_item_id'])
        self.buf._reset_turn(); self.buf.pre.clear(); self.buf.pre_input_owners.clear()
        append_audio(self.buf)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_cross_owner_recovery_refuses_A_audio_and_keeps_verified_B(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        self.buf._accept_reply(bytes(self.buf.utt))
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        self.assertFalse(self.buf.merge_pending)
        self.assertIsNone(self.buf.mute_rid)
        self.assertEqual(len(self.buf.utt), 1920 * 4)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertEqual(info['input_item_id'], 'input_B')
        self.plugin._announce(info)
        self.assertEqual(self.events[0][1]['input_item_id'], 'input_B')

    def test_unknown_previous_audio_cannot_inherit_into_verified_B(self):
        append_audio(self.buf)
        self.buf._accept_reply(bytes(self.buf.utt))
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        self.assertFalse(self.buf.merge_pending)
        self.assertEqual(len(self.buf.utt), 1920 * 4)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_current_latch_alone_cannot_authorize_recovery_of_mixed_preroll(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        self.buf._accept_reply(bytes(self.buf.utt))
        append_audio(self.buf, .1, 640)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf, .1, 1280)
        self.assertFalse(self.buf.merge_pending)
        self.assertEqual(len(self.buf.utt), 1920 * 4)
        _, info = plan_reply(self.plugin, self.buf)
        self.assertIsNone(info['input_item_id'])
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_unbound_voiced_preroll_cannot_be_repaired_by_same_previous_latch(self):
        append_audio(self.buf, .1, 640)
        self.buf.latch_input_item_id('input_B')
        self.buf.prev_user = np.full(1920, .2, np.float32)
        self.buf.prev_user_input_item_id = 'input_B'; self.buf.t_reply = time.monotonic()
        append_audio(self.buf, .1, 1280)
        self.assertFalse(self.buf.merge_pending)
        self.assertIsNone(self.buf._payload('reply')['input_item_id'])
        self.assertEqual(len(self.buf.utt), 1920 * 4)

    def test_same_B_recovery_prepends_actual_previous_samples(self):
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf, .2)
        previous = bytes(self.buf.utt); self.buf._accept_reply(previous)
        append_audio(self.buf, .1)
        self.assertTrue(self.buf.merge_pending)
        self.assertEqual(bytes(self.buf.utt[:len(previous)]), previous)
        self.assertEqual(len(self.buf.utt), 3840 * 4)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_expired_same_owner_recovery_is_skipped(self):
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        self.buf._accept_reply(bytes(self.buf.utt)); self.buf.t_reply -= 3
        append_audio(self.buf)
        self.assertFalse(self.buf.merge_pending)
        self.assertEqual(len(self.buf.utt), 1920 * 4)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_original_Greeting_then_Turn2_source_audio_does_not_cross_merge(self):
        self.ns['FALLBACK_S'] = 1000.; self.ns['CHECKS'] = [1000.]
        def feed(name):
            with wave.open(str(ROOT / 'live/cases/s1b-tool-flow-v1' / name), 'rb') as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 24000))
                pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype='<i2').astype(np.float32) / 32768
            # Deterministic CPU resampling of the pinned originals, no ASR/model.
            pcm = np.interp(np.arange(len(pcm) * 2 // 3) * 1.5, np.arange(len(pcm)), pcm).astype('<f4')
            pcm = np.pad(pcm, (0, (-len(pcm)) % 320))
            for start in range(0, len(pcm), 320):
                self.buf.prepare_append({'format':'pcm_f32le', 'sample_rate_hz':16000,
                    'audio':base64.b64encode(pcm[start:start+320].tobytes()).decode()},
                    operation_id='original_fixture', chunk_period_ms=20, allow_emit=False)
            return pcm
        self.buf.latch_input_item_id('Greeting_A'); feed('turn1.wav')
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'Greeting_A')
        self.buf._accept_reply(bytes(self.buf.utt))
        self.buf.latch_input_item_id('Turn2_B'); turn2 = feed('turn2.wav')
        self.assertFalse(self.buf.merge_pending)
        self.assertLessEqual(len(self.buf.utt), turn2.size * 4)
        reservation = self.buf.prepare_commit(operation_id='fixture_reply', chunk_period_ms=20)
        self.assertEqual(reservation.payload['input_item_id'], 'Turn2_B')
        _, info = plan_reply(self.plugin, self.buf, reservation.payload)
        self.assertEqual(info['input_item_id'], 'Turn2_B')
        self.plugin._announce(info)
        self.assertEqual(self.events[0][1]['input_item_id'], 'Turn2_B')

    def test_first_assignment_and_first_loss_have_actual_source_operands(self):
        stream = io.StringIO(); logger = self.ns['logger']
        logger.handlers = [logging.StreamHandler(stream)]; logger.setLevel(logging.INFO)
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        rows = [r for r in rows if r['event'] == 'input_owner_witness']
        self.assertEqual([r['owner_boundary'] for r in rows], ['first_assignment', 'null_transition'])
        first, loss = rows
        self.assertFalse(first['utt_input_seen_before']); self.assertTrue(first['utt_input_seen_after'])
        self.assertIsNone(first['utt_input_item_id_before'])
        self.assertEqual(first['utt_input_item_id_after'], 'input_A')
        self.assertEqual(first['contributing_input_item_id'], 'input_A')
        self.assertEqual(first['owner_source'], 'preroll')
        self.assertEqual(loss['utt_input_item_id_before'], 'input_A')
        self.assertIsNone(loss['utt_input_item_id_after'])
        self.assertEqual(loss['contributing_input_item_id'], 'input_B')
        self.assertEqual(loss['owner_source'], 'frame')
        for row in rows:
            self.assertNotIn('metadata_omitted', row)
            self.assertIn('ts_utc', row); self.assertIn('clock_origin', row)
            self.assertEqual(row['clock_domain'], 'backend_monotonic')
            self.assertEqual(row['planned_request'], 'unbound')
            self.assertFalse(row['trace_complete'])
        self.assertIsNone(self.buf._payload('reply')['input_item_id'])

    def test_unknown_first_assignment_is_explicit_and_stays_sticky(self):
        stream = io.StringIO(); logger = self.ns['logger']
        logger.handlers = [logging.StreamHandler(stream)]; logger.setLevel(logging.INFO)
        append_audio(self.buf, .1, 640)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf, .1, 1280)
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        first, = [r for r in rows if r['event'] == 'input_owner_witness']
        self.assertEqual(first['owner_boundary'], 'first_assignment')
        self.assertIsNone(first['contributing_input_item_id'])
        self.assertIsNone(first['utt_input_item_id_after'])
        self.assertFalse(first['utt_input_seen_before']); self.assertTrue(first['utt_input_seen_after'])
        self.assertIsNone(self.buf._payload('reply')['input_item_id'])
        append_audio(self.buf)
        self.assertIsNone(self.buf._payload('reply')['input_item_id'])

    def test_owner_witness_lifetime_bound_is_explicit_without_changing_samples(self):
        stream = io.StringIO(); logger = self.ns['logger']
        logger.handlers = [logging.StreamHandler(stream)]; logger.setLevel(logging.INFO)
        self.buf.latch_input_item_id('input_B')
        for _ in range(270):
            append_audio(self.buf)
            self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')
            self.buf._reset_turn()
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        rows = [r for r in rows if r['event'] == 'input_owner_witness']
        self.assertLessEqual(len(rows), 256)
        self.assertEqual(rows[-1]['reason'], 'witness_limit')
        self.assertFalse(rows[-1]['owner_witness_complete'])
        self.assertFalse(self.buf._payload('reply')['_sophon_owner_witness_complete'])
        self.assertLessEqual(len(self.buf._input_witnesses), 3)

    def test_idle_silence_does_not_change_owner_and_same_owner_merge_is_valid(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        self.buf._accept_reply(bytes(self.buf.utt))
        append_audio(self.buf, 0., 3200); append_audio(self.buf)
        self.assertTrue(self.buf.merge_pending)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_A')

    def test_retry_preserves_frozen_origin(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); self.buf._accept_reply(bytes(self.buf.utt))
        self.buf._not_sent(payload)
        self.buf.latch_input_item_id('input_B')
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        self.assertEqual(reservation.payload['input_item_id'], 'input_A')
        _, info = plan_reply(self.plugin, self.buf, reservation.payload)
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_new_request_supersedes_older_same_owner_request(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        _, old = plan_reply(self.plugin, self.buf, request_id='old')
        _, new = plan_reply(self.plugin, self.buf, request_id='new')
        self.plugin._announce(old); self.plugin._announce(new)
        self.assertEqual(len(self.events), 1)
        self.assertTrue(old['input_superseded'])

    def test_client_followup_retains_origin_and_synthetic_say_is_unbound(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); self.buf._accept_reply(bytes(self.buf.utt))
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.plugin._finish_reply('synthetic_request', completed=True)
        call_id = self.events[0][1]['call_id']
        self.assertTrue(self.plugin._bridge_result(self.buf.bridge_key, call_id, 'synthetic_result', True))
        self.buf.inflight_t = 0
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        self.assertEqual(reservation.payload['input_item_id'], 'input_A')
        reservation.commit()
        self.buf.latch_input_item_id('input_B')
        _, followup = plan_reply(self.plugin, self.buf, reservation.payload, request_id='followup')
        self.assertEqual(followup['input_item_id'], 'input_A')
        self.plugin._announce(followup)
        self.assertEqual(len(self.events), 1)
        self.buf.inflight_t = 0; self.buf.say_q.append('synthetic announcement')
        say = append_audio(self.buf, 0., 0, allow_emit=True)
        self.assertIsNone(say.payload['input_item_id'])

    def test_None_clears_at_capacity_without_making_an_ID_reusable(self):
        for index in range(256): self.buf.latch_input_item_id('owner_' + str(index))
        self.buf.latch_input_item_id(None)
        self.assertIsNone(self.buf.input_item_id)
        self.assertEqual(len(self.buf.input_retired), 256)
        for owner in ('owner_255', 'new_owner'):
            with self.assertRaises(ValueError): self.buf.latch_input_item_id(owner)

    def test_late_A_receipt_during_B_retains_facts_without_followup(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); self.buf._accept_reply(bytes(self.buf.utt))
        plan_reply(self.plugin, self.buf, payload)
        self.plugin._finish_reply('synthetic_request', completed=True)
        call_id = self.events[0][1]['call_id']
        self.buf.latch_input_item_id('input_B')
        self.assertFalse(self.plugin._bridge_result(self.buf.bridge_key, call_id, 'synthetic_result', True))
        self.assertEqual(self.buf.call_state[call_id]['output'], 'synthetic_result')
        self.assertNotIn('chain', self.buf.history[-1])
        self.assertIsNone(self.buf.client_followup)

    def test_preroll_eviction_keeps_owner_window_bounded(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf, .1, 640)
        append_audio(self.buf, 0., 12160)
        self.assertEqual(len(self.buf.pre_input_owners), 30)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_resume_with_different_original_audio_owner_is_unbound(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); self.buf._accept_reply(bytes(self.buf.utt))
        plan_reply(self.plugin, self.buf, payload)
        self.plugin._finish_reply('synthetic_request', completed=False)
        self.buf.prev_user = None
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        payload = self.buf._payload('reply'); payload['resume'] = 'synthetic prefix'
        _, info = plan_reply(self.plugin, self.buf, payload, 'resume')
        self.assertIsNone(info['input_item_id'])
        self.plugin._announce(info)
        self.assertEqual(self.events, [])

    def test_speculative_request_cannot_publish_until_release_or_after_new_owner(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        payload = self.buf._payload('reply'); payload['spec_id'] = 'synthetic_spec'
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.plugin._announce(info)
        self.assertEqual(self.events, [])
        with self.buf.lock:
            self.assertTrue(self.plugin._release('synthetic_spec'))
        self.assertEqual(self.events[0][1]['input_item_id'], 'input_A')
        self.buf.latch_input_item_id('input_B')
        self.plugin._announce(info)
        self.assertEqual(len(self.events), 1)

    def test_latch_changes_only_identity_fields_and_does_not_reset_audio(self):
        append_audio(self.buf)
        audio = bytes(self.buf.utt); generation = self.buf.gen
        self.buf.history.append({'a_text': 'synthetic history'})
        self.buf.tool_mocks = {'synthetic': {}}; self.buf.fb_s = 7.
        history = copy.deepcopy(self.buf.history)
        self.buf.latch_input_item_id('input_A')
        self.assertEqual(bytes(self.buf.utt), audio)
        self.assertEqual(self.buf.gen, generation)
        self.assertEqual(self.buf.history, history)
        self.assertEqual(self.buf.tool_mode, 'client')
        self.assertEqual(self.buf.tool_mocks, {'synthetic': {}})
        self.assertEqual(self.buf.fb_s, 7.)

    def test_owner_validation_accepts_exact_token_edges(self):
        for owner in ('a', '_', '-', 'A0_z-' * 25 + 'ABC'):
            self.buf.latch_input_item_id(owner)
            self.assertEqual(self.buf.input_item_id, owner)
        self.assertEqual(len(self.buf.input_item_id), 128)

    def test_clear_does_not_rebind_or_erase_pending_input_ownership(self):
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)
        self.buf.clear(); self.buf.latch_input_item_id('input_B')
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_A')

    def test_legacy_unnegotiated_publish_keeps_original_wire_shape(self):
        append_audio(self.buf)
        payload = self.buf._payload('reply')
        self.assertNotIn('input_item_id', payload)
        _, info = plan_reply(self.plugin, self.buf, payload)
        self.plugin._announce(info)
        self.assertEqual(set(self.events[0][1]), {'type', 'call_id', 'name', 'arguments', 't'})
        self.assertNotIn('input_item_id', info)


class NativeMetadataHandlerTests(unittest.IsolatedAsyncioTestCase):
    def make(self):
        ns, plugin, buf, bridge = native_fixture()
        ns = original_classes('tag/plugin/sophon_realtime/duplex.py',
            ['_input_metadata_update', '_input_metadata_patch'], ns)
        events, errors = [], []
        instructions, tools = 'frozen instructions', [{'name': 'frozen_tool'}]
        config = SimpleNamespace(instructions=instructions, tools=tools,
            extra_body={'realtime_metadata': {'retained': 'value'}, 'tools': tools,
                        'tool_execution_policy': 's1b_direct_readonly_v1'})
        session = SimpleNamespace(config=config, runtime_config={'tools': tools}, config_generation=7,
            as_public_dict=lambda: {'id': 'native_session'})
        async def tail(): return True
        class Control:
            async def on_session_update(self, payload, *, realtime_event_id=None):
                events.append({'delegated': payload})
        ctl=Control();ctl._ctx=SimpleNamespace(session=session,model_state=SimpleNamespace(audio_buffer=buf),plugin=plugin)
        ctl._bridge_events=bridge
        ctl._wait_for_append_tail=tail
        ctl._out=SimpleNamespace(emit=events.append,emit_error=lambda *a,**kw: errors.append((a,kw)))
        ns['_input_metadata_patch'](SimpleNamespace(Control=Control))
        return ctl,buf,session,events,errors,ns

    async def test_first_buffer_latches_without_runtime_rebuild_and_ack_proves_latch(self):
        ctl,buf,s,events,errors,_=self.make()
        config,runtime,tools=s.config,s.runtime_config,s.config.tools
        await ctl.on_session_update({'metadata':{'input_item_id':'input_A'}},realtime_event_id='bind_A')
        self.assertEqual(buf.input_item_id,'input_A')
        self.assertIs(s.config,config);self.assertIs(s.runtime_config,runtime)
        self.assertIs(s.config.tools,tools);self.assertEqual(s.config_generation,7)
        self.assertEqual(s.config.instructions,'frozen instructions')
        self.assertEqual(s.config.extra_body['tool_execution_policy'],'s1b_direct_readonly_v1')
        self.assertEqual(s.config.extra_body['realtime_metadata'],{'retained':'value','input_item_id':'input_A'})
        self.assertEqual(events,[{'type':'session.updated','event_id':'bind_A','session':{
            'id':'native_session','metadata':{'retained':'value','input_item_id':'input_A'}}}])
        self.assertEqual(errors,[])
        append_audio(buf)
        self.assertEqual(buf._payload('reply')['input_item_id'],'input_A')

    async def test_append_tail_is_a_barrier_and_failure_has_no_latch(self):
        ctl,buf,s,events,errors,_=self.make();entered=asyncio.Event();release=asyncio.Event()
        async def tail(): entered.set();await release.wait();return False
        ctl._wait_for_append_tail=tail
        task=asyncio.create_task(ctl.on_session_update({'metadata':{'input_item_id':'input_A'}},realtime_event_id='bind_A'))
        await entered.wait();self.assertIsNone(buf.input_item_id);self.assertEqual(events,[])
        release.set();await task
        self.assertFalse(buf.input_correlation);self.assertEqual(events,[]);self.assertEqual(len(errors),1)
        self.assertEqual(s.config.extra_body['realtime_metadata'],{'retained':'value'})

    async def test_invalid_stale_or_mixed_updates_never_reconfigure(self):
        ctl,buf,s,events,errors,_=self.make()
        await ctl.on_session_update({'metadata':{'input_item_id':'input_A'}},realtime_event_id='bind_A')
        await ctl.on_session_update({'metadata':{'input_item_id':'input_B'}},realtime_event_id='bind_B')
        for payload,eid in [({'metadata':{'input_item_id':'input_A'}},'stale'),
            ({'metadata':{'input_item_id':'bad owner'}},'bad'),
            ({'metadata':{'input_item_id':'input_C'},'instructions':'changed'},'mixed'),
            ({'metadata':{'input_item_id':'input_C','retained':'changed'}},'extra'),
            ({'metadata':{'input_item_id':'input_C'}},None)]:
            await ctl.on_session_update(payload,realtime_event_id=eid)
            self.assertEqual(buf.input_item_id,'input_B');self.assertEqual(len(events),2)
        self.assertEqual(len(errors),5);self.assertEqual(s.config.instructions,'frozen instructions')
        await ctl.on_session_update({'metadata':{'input_item_id':None}},realtime_event_id='clear')
        self.assertTrue(buf.input_correlation);self.assertIsNone(buf.input_item_id)
        self.assertIsNone(events[-1]['session']['metadata']['input_item_id'])

    async def test_nonmatching_update_delegates_and_patch_is_idempotent(self):
        ctl,buf,s,events,errors,ns=self.make()
        wrapper=type(ctl).on_session_update
        ns['_input_metadata_patch'](SimpleNamespace(Control=type(ctl)))
        self.assertIs(type(ctl).on_session_update,wrapper)
        await ctl.on_session_update({'metadata':{'other':True}},realtime_event_id='ordinary')
        self.assertEqual(events,[{'delegated':{'metadata':{'other':True}}}])
        self.assertFalse(buf.input_correlation)


if __name__ == '__main__':
    unittest.main()
