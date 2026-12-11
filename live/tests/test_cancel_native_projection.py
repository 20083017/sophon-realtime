"""Source admission before framework aliases; real Tag buffer/plan/project ASTs."""
from types import SimpleNamespace as NS
import unittest

import numpy as np

from test_logging_boundaries import original_classes
import test_s1b_native_correlation as native


def plane_fixture():
    ns, plugin, buf, events = native.native_fixture()
    ns.update(DuplexDataPlane=object, LEAD_TRIM=0, REP_GUARD=False)
    ns = original_classes('tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], ns)
    plane = ns['SophonDataPlane'](plugin, lambda *args: 'encoded_synthetic_pcm')
    plugin.data_plane = plane
    return ns, plugin, buf, plane, events


def output(rid, stage=0, *, finished=False):
    return NS(request_id=rid, stage_id=stage, finished=finished,
              outputs=[NS(text='synthetic caption' if stage == 0 else '')],
              multimodal_output={'audio': [np.full(32, .1, np.float32)], 'sr': 16000}
                  if stage == 2 else {})


class CancelNativeProjectionTests(unittest.TestCase):
    def setUp(self):
        self.ns, self.plugin, self.buf, self.plane, self.events = plane_fixture()

    def plan(self, owner='input_A', rid='request_A'):
        self.buf.latch_input_item_id(owner)
        native.append_audio(self.buf)
        payload = self.buf._payload('reply')
        self.buf._accept_reply(bytes(self.buf.utt))
        _, info = native.plan_reply(self.plugin, self.buf, payload, rid)
        info['raw'] = ''
        return info

    def project(self, rid, **kwargs):
        return list(self.plane.project({'data_plane_outputs': [output(rid, **kwargs)]}))

    def assert_suppressed(self, rid):
        for stage in (0, 2):
            for finished in (False, True):
                self.assertEqual(self.project(rid, stage=stage, finished=finished), [])
        self.assertEqual(self.events, [])

    def test_cancelled_owner_zero_yields_no_fake_terminal_or_alias(self):
        self.plan(); self.buf.latch_input_item_id(None)
        self.assert_suppressed('request_A')

    def test_superseded_owner_and_explicit_supersession_zero_yields(self):
        for field in ('input_superseded', 'input_suppressed', 'dropped', 'speech_fenced'):
            with self.subTest(field=field):
                info = self.plan(rid='request_' + field)
                info[field] = True
                self.assert_suppressed('request_' + field)
        self.buf.latch_input_item_id('input_B')
        self.assert_suppressed('request_input_superseded')

    def test_unknown_conflicting_unbound_and_prefix_are_not_exact_proof(self):
        info = self.plan()
        self.assert_suppressed('unknown_request')
        self.assert_suppressed('request_A_suffix')
        for owner in (None, 'input_B', 'bad owner'):
            info['input_item_id'] = owner
            self.assert_suppressed('request_A')
        info['input_item_id'] = 'input_A'
        info['input_correlation'] = False
        self.assert_suppressed('request_A')

    def test_old_owner_never_acquires_B_and_valid_new_owner_projects(self):
        old = self.plan()
        self.buf.latch_input_item_id(None)
        new = self.plan('input_B', 'request_B')
        self.assertEqual(old['input_item_id'], 'input_A')
        self.assertEqual(new['input_item_id'], 'input_B')
        self.assert_suppressed('request_A')
        events = self.project('request_B')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['text'], 'synthetic caption')
        self.assertFalse(events[0]['end_of_turn'])
        audio = self.project('request_B', stage=2)
        self.assertEqual(audio[0]['audio_data'], 'encoded_synthetic_pcm')

    def test_clear_resets_real_utterance_and_discards_A_remainder_and_preroll(self):
        self.buf.latch_input_item_id('input_A')
        native.append_audio(self.buf, samples=1921)
        self.assertTrue(self.buf.utt_input_seen)
        self.assertEqual(self.buf.rem.size, 1)
        self.buf.latch_input_item_id(None)
        self.assertFalse(self.buf.utt_input_seen)
        self.assertEqual(self.buf.utt, bytearray())
        self.assertEqual(self.buf.rem.size, 0)
        self.assertEqual(self.buf.pre, bytearray())
        self.assertEqual(self.buf.rem_input_owners, [])
        self.assertEqual(self.buf.pre_input_owners, [])
        self.buf.latch_input_item_id('input_B')
        native.append_audio(self.buf, samples=1920)
        self.assertTrue(self.buf.utt_input_seen)
        self.assertEqual(self.buf.utt_input_item_id, 'input_B')
        self.assertEqual(self.buf._payload('reply')['input_item_id'], 'input_B')

    def test_clear_cancels_spec_and_reservation_without_retry(self):
        self.buf.latch_input_item_id('input_A'); native.append_audio(self.buf)
        self.buf.pending_reply = True
        reservation = native.append_audio(self.buf, amplitude=0, samples=0, allow_emit=True)
        drops = []
        self.buf.owner_drop = drops.append; self.buf.spec_id = 'spec_A'
        self.buf.retry = {'input_item_id': 'input_A'}
        self.buf.latch_input_item_id(None)
        self.assertFalse(reservation.active)
        self.assertEqual(self.buf.reservations, [])
        self.assertEqual(drops, ['spec_A'])
        self.assertIsNone(self.buf.retry)
        self.assertFalse(self.buf.pending_reply)

    def test_each_held_yield_rechecks_owner_after_caller_resumes(self):
        info = self.plan()
        info['held'] = [{'text': 'held_one'}, {'text': 'held_two'}]
        stream = self.plane.project({'data_plane_outputs': [output('request_A')]})
        self.assertEqual(next(stream)['text'], 'held_one')
        self.buf.latch_input_item_id(None)
        self.assertEqual(list(stream), [])

    def test_explicit_uncorrelated_legacy_request_retains_projection_contract(self):
        native.append_audio(self.buf)
        _, info = native.plan_reply(self.plugin, self.buf)
        info['raw'] = ''
        events = self.project('synthetic_request')
        self.assertFalse(self.buf.input_correlation)
        self.assertEqual(events[0]['text'], 'synthetic caption')

    def test_negotiated_project_uses_same_exact_source_guard_and_per_yield_fence(self):
        info = self.plan()
        self.ns['NATIVE_SPEECH_CONTROL_V1'] = True
        self.plane._speech_terminal = set()
        self.buf.speech_control = {'generation': 0, 'owner': None, 'request_id': 'request_A'}
        info['speech_generation'] = 0
        events = self.project('request_A')
        self.assertEqual(events[0]['text'], 'synthetic caption')
        self.buf.latch_input_item_id(None)
        raw = info['raw']; history = list(self.buf.history)
        self.assert_suppressed('request_A')
        self.assertEqual(info['raw'], raw)
        self.assertEqual(self.buf.history, history)
        self.assert_suppressed('request_A_suffix')

    def test_generic_framework_clear_still_preserves_A_and_cannot_relabel_B(self):
        self.buf.latch_input_item_id('input_A'); native.append_audio(self.buf)
        self.buf.clear()  # not the explicit metadata owner-clear transaction
        self.buf.latch_input_item_id('input_B')
        self.assertEqual(self.buf.utt_input_item_id, 'input_A')
        self.assertTrue(self.buf.utt_input_seen)
        native.append_audio(self.buf)
        self.assertIsNone(self.buf.utt_input_item_id)  # unchanged mixed-input rejection


class FrameworkHandover:
    """Selected installed 0.30 auto-response contract, not a serving import.

    model_channel.py:550-603/817-840/948/1123 and runner.py:1435-1485:
    zero project yields leave active state unchanged; equal model_turn_id reuses
    the active alias; input.cancel ends the response, advances epoch and closes
    the old stream. No GPU/history/capture-footer behavior is simulated.
    """
    def __init__(self, plane, emit):
        self.plane = plane; self.emit = emit
        self.epoch = 0; self.turn_id = 0
        self.active_request_id = None; self.stream_request_id = None
        self.active_response_id = None; self.active_response_turn_id = None
        self.aliases = []; self.closed_streams = []; self.accepted = []

    def accept(self, rid):
        self.turn_id += 1
        self.active_request_id = rid; self.stream_request_id = rid
        self.accepted.append((rid, self.epoch))
        return self.epoch

    def project(self, rid, *, expected_epoch=None, **kwargs):
        if expected_epoch is not None and expected_epoch != self.epoch:
            return []
        if self.active_request_id is not None and self.active_request_id != rid:
            return []
        events = list(self.plane.project({'data_plane_outputs': [output(rid, **kwargs)]},
            context={'epoch': self.epoch, 'turn_id': self.turn_id,
                     'active_response_turn_id': self.active_response_turn_id}))
        for event in events:
            request = event.get('data_plane_request_id')
            if self.active_request_id is not None and self.active_request_id != request:
                continue
            model_turn = event.get('model_turn_id')
            if (self.active_response_id is not None and model_turn is not None
                    and self.active_response_turn_id is not None
                    and model_turn > self.active_response_turn_id):
                self.active_response_id = None; self.active_response_turn_id = None
            if self.active_response_id is None:
                self.active_response_id = 'framework_alias_' + str(len(self.aliases) + 1)
                self.active_response_turn_id = self.turn_id if model_turn is None else model_turn
                self.aliases.append(self.active_response_id)
                self.emit({'type': 'response.created', 'response': {'id': self.active_response_id}})
            if event.get('text'):
                self.emit({'type': 'response.output_text.delta', 'response_id': self.active_response_id,
                           'delta': event['text']})
        return events

    def cancel_input(self):
        old_request = self.active_request_id
        old_alias = self.active_response_id
        if old_request is None and old_alias is None and self.stream_request_id is None:
            return  # runner._cancel_active_response: idle/repeated input.cancel is safe
        self.active_request_id = None; self.stream_request_id = None
        self.active_response_id = None; self.active_response_turn_id = None
        self.epoch += 1
        if old_request is not None:
            self.plane.close_stream(old_request)
            self.closed_streams.append(old_request)
        if old_alias is not None:
            self.emit({'type': 'audio.cancelled', 'response_id': old_alias})


class FrameworkHandoverContractTests(unittest.TestCase):
    setUp = CancelNativeProjectionTests.setUp
    plan = CancelNativeProjectionTests.plan

    def test_active_alias_is_not_reallocated_by_each_yield_or_metadata_clear(self):
        self.plan()
        sink = FrameworkHandover(self.plane, lambda event: None)
        sink.accept('request_A'); sink.project('request_A')
        a = sink.active_response_id
        sink.project('request_A')
        self.assertEqual(sink.aliases, [a])
        self.buf.latch_input_item_id(None)
        self.assertEqual(sink.project('request_A', stage=2, finished=True), [])
        self.assertEqual(sink.active_response_id, a)  # zero-yield caller does not end it
        self.plan('input_B', 'request_B'); sink.accept('request_B')
        self.assertTrue(sink.project('request_B'))
        self.assertEqual(sink.active_response_id, a)  # reproduces the old-alias reuse bug
        sink.cancel_input()
        self.assertIsNone(sink.active_response_id)
        self.assertIsNone(sink.active_request_id)
        self.assertIsNone(sink.stream_request_id)
        self.assertEqual(sink.epoch, 1)
        sink.accept('request_B'); self.assertTrue(sink.project('request_B'))
        self.assertNotEqual(sink.active_response_id, a)
