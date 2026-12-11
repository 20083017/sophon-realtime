"""Offline request capture witnesses; no model imports, traffic or historical data."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_logging_contract import ROOT, load_helper
from test_s1b_native_correlation import native_fixture, append_audio, RAW_CALL, TOOLS

DIAG = load_helper(ROOT / 'tag/plugin/sophon_realtime/tool_diagnostics.py')
SCHEMA = TOOLS.normalize_tools([{'name': 'mario_skill', 'parameters': {'type': 'object'}}])


class ParserObserverTests(unittest.TestCase):
    def test_actual_parser_parity_reasons_and_uuid_count(self):
        cases = [
            ('plain text', None),
            ('<tool_call>broken</tool_call>', 'json_decode_rejected_or_null'),
            ('<tool_call>[]</tool_call>', 'not_object'),
            ('<tool_call>null</tool_call>', 'json_decode_rejected_or_null'),
            ('＜tool_call＞{}＜/tool_call＞', None),
            ('<tool_call>{"arguments":{}}</tool_call>', 'invalid_name_type'),
            ('<tool_call>{"name":" x ","arguments":{}}</tool_call>', 'invalid_name'),
            ('<tool_call>{"name":"x","arguments":{},"parameters":{}}</tool_call>', 'ambiguous_arguments'),
            ('<tool_call>{"name":"x"}</tool_call>', 'invalid_arguments'),
            ('<tool_call>{"name":"x","arguments":{"a":NaN}}</tool_call>', 'json_decode_rejected_or_null'),
            ('<tool_call>{"name":"x","arguments":{},"arguments":{}}</tool_call>', 'json_decode_rejected_or_null'),
            ('<tool_call>{"name":"x","parameters":"{}"}', 'accepted'),
            ('<tool_call>{"name":"x","arguments":{"a":1e999}}</tool_call>', 'json_decode_rejected_or_null'),
            ('<tool_call>{"name":"x","arguments":"[]"}</tool_call>', 'invalid_arguments'),
            ('<tool_call>{"name":"x","arguments":null}</tool_call>', 'invalid_arguments'),
            (RAW_CALL, 'accepted'),
        ]
        for raw, reason in cases:
            with self.subTest(reason=reason), patch.object(TOOLS.uuid, 'uuid4', return_value=SimpleNamespace(hex='a'*32)) as uuid:
                expected = TOOLS.parse_tool_calls(raw)
                uuid.reset_mock(); events = []
                actual = TOOLS.parse_tool_calls(raw, observer=events.append)
                self.assertEqual(actual, expected)
                self.assertEqual(uuid.call_count, len(actual))
                self.assertEqual([e['reason'] for e in events], [] if reason is None else [reason])
                self.assertNotIn(raw, json.dumps(events))

    def test_observer_failure_cannot_change_acceptance(self):
        def broken(_): raise OSError('private callback failure')
        self.assertEqual(len(TOOLS.parse_tool_calls(RAW_CALL, observer=broken)), 1)
        self.assertEqual(TOOLS.parse_tool_calls('<tool_call>bad', observer=broken), [])


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'new-capture'
        self.env = patch.dict(os.environ, {'SOPHON_TOOL_DIAGNOSTICS_DIR': str(self.root)})
        self.env.start(); self.addCleanup(self.env.stop)
        self.ns, self.plugin, self.buf, self.published = native_fixture()
        self.ns["DuplexDataPlane"] = object
        # Each test is an independent process-lifetime fixture. Sessions inside
        # a test share the real module inventory, not this reset.
        inventory = patch.object(self.ns['_tool_diagnostics'], '_inventory', None)
        inventory.start(); self.addCleanup(inventory.stop)
        self.buf.latch_input_item_id('input_A'); append_audio(self.buf)

    def plan(self, **kw):
        payload = kw.pop('payload', self.buf._payload('reply'))
        rid = kw.pop('request_id', 'capture_request')
        session_id = kw.pop('session_id', 'native_session')
        runtime = kw.pop('runtime', {'lang':'en', 'tool_mode':'client', 'bridge_key':self.buf.bridge_key, 'tools':SCHEMA})
        self.plugin.plan_append(request_id=rid,
            fence=SimpleNamespace(session_id=session_id, epoch=0, turn_id=6),
            session_config=None, runtime_config=runtime,
            seq=1, turn_seq=1, payload=payload, final=False, sampling_params=[])
        return self.plugin._reqs[rid]

    def finish(self, info, status='completed'):
        info['_tool_capture'].finish(info, status)
        run = info['_tool_capture'].run
        run.close(); run.wait(timeout=5)
        return info['_tool_capture'].document()

    def plane(self):
        return __import__('test_logging_boundaries').original_classes(
            'tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], self.ns)['SophonDataPlane'](
                self.plugin, lambda *_: '')

    def raw_stage0(self, info, *, request_id=None, stage_id=0, segment_finished=True,
                   output_finished=False, text='', context=None):
        """Drive the installed raw hook explicitly, never from finish()/plan()."""
        header = info['_tool_capture'].header
        if context is None:
            context = SimpleNamespace(segment_finished=segment_finished, identity=SimpleNamespace(
                session_id=header['native_session_id'], fence=SimpleNamespace(
                    epoch=header['native_epoch'], turn_id=header['native_fence_turn_id'])))
        output = SimpleNamespace(request_id=header['planned_request_id'] if request_id is None else request_id,
            stage_id=stage_id, finished=output_finished,
            outputs=[SimpleNamespace(text=text)], multimodal_output={})
        result = self.plugin.project_intermediate_output(stage_id=stage_id, output=output, context=context)
        self.assertIs(result, False, 'observer must preserve ordinary native forwarding')
        return output

    def continuation_pair(self, *, storm=False, tamper=False, replay=False):
        self.offline_writes = {}
        def write(index, raw, metadata):
            self.offline_writes[index] = (raw, metadata)
        writer = patch.object(self.ns['_tool_diagnostics'].CaptureRun, '_write', side_effect=write)
        writer.start(); self.addCleanup(writer.stop)
        # Actual reservation/planner/publication/registration/receipt/planner.
        # No second input audio or retrospective voiced witness.
        payload = self.buf._payload('reply')
        reservation = self.buf._res('parent', payload); reservation.commit()
        self.buf._accept_reply(bytes(self.buf.utt))
        rid = 'duplex-' + 'b' * 32 + '-turn6'
        parent = self.plan(payload=payload, request_id=rid)
        parent['raw'] = RAW_CALL
        self.raw_stage0(parent, request_id=rid + '-stage0-turn6')
        self.plugin._finish_reply(rid, completed=True)
        cid = self.published[0][1]['call_id']
        self.assertTrue(self.plugin._bridge_result(self.buf.bridge_key, cid, 'offline_result', True))
        if replay:
            frozen = json.dumps(self.buf.client_followup['step']['_tool_continuation'], sort_keys=True)
            self.assertTrue(self.plugin._bridge_result(self.buf.bridge_key, cid, 'offline_result', True))
            self.assertEqual(json.dumps(self.buf.client_followup['step']['_tool_continuation'], sort_keys=True), frozen)
            self.assertEqual(len(self.buf.history[-1]['chain']), 1)
        self.buf.inflight_t = 0
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        reservation.commit()
        if tamper:
            reservation.payload['_sophon_tool_continuation']['call_id'] = 'forged_call'
        child = self.plan(payload=reservation.payload, request_id=rid)
        if storm:
            for _ in range(256):
                child['_tool_capture'].caption(child, rid, '', 'X' * 3000, 'delta')
        self.raw_stage0(child, request_id=rid + '-stage0-turn6')
        self.plugin._finish_reply(rid, completed=True)
        run = child['_tool_capture'].run
        run.close(); run.wait(timeout=5)
        return json.loads(self.offline_writes[1][1]), json.loads(self.offline_writes[2][1]), cid

    def test_continuation_actual_caller_chain_has_no_fabricated_audio(self):
        parent, child, cid = self.continuation_pair()
        self.assertEqual(child['owner_origin'], 'tool_continuation')
        link, = [e for e in child['events'] if e['event'] == 'tool_continuation_provenance']
        self.assertEqual(link['schema'], 'sophon.tool_continuation.v1')
        self.assertEqual(link['call_id'], cid)
        self.assertEqual(link['parent']['raw_file'], parent['raw_file'])
        self.assertNotEqual(child['capture_id'], parent['capture_id'])
        self.assertEqual(child['planned_request_id'], parent['planned_request_id'])
        witnesses = next(e for e in child['events'] if e['event'] == 'input_owner_provenance')['source_witnesses']
        self.assertEqual([r['owner_boundary'] for r in witnesses], ['reservation_creation', 'planner_entry'])
        self.assertTrue(child['critical_trace_complete'], child['limitations'])
        self.assertLessEqual(len(json.dumps(child).encode()), DIAG.METADATA_BYTES)
        self.assertNotIn('offline_result', json.dumps(link))
        self.assertNotIn(self.buf.bridge_key, json.dumps(link))

    def test_continuation_snapshot_storm_keeps_critical_link_and_caps(self):
        parent, child, cid = self.continuation_pair(storm=True)
        self.assertTrue(child['critical_trace_complete'], child['limitations'])
        self.assertFalse(child['snapshot_complete'])
        self.assertEqual(sum(e['event'] == 'tool_continuation_provenance' for e in child['events']), 1)
        self.assertLessEqual(len(self.offline_writes[2][1]), DIAG.METADATA_BYTES)
        self.assertLessEqual(len(child['events']), DIAG.MAX_EVENTS)
        self.assertLessEqual(len(self.offline_writes[None][1]), DIAG.FOOTER_BYTES)

    def test_continuation_payload_tampering_only_invalidates_diagnostics(self):
        parent, child, cid = self.continuation_pair(tamper=True)
        self.assertFalse(child['critical_trace_complete'])
        self.assertIn('continuation_provenance_missing', child['limitations'])
        self.assertEqual(child['status'], 'completed')
        self.assertEqual(len(self.published), 1)

    def test_continuation_receipt_replay_preserves_first_immutable_link(self):
        parent, child, cid = self.continuation_pair(replay=True)
        self.assertTrue(child['critical_trace_complete'], child['limitations'])
        self.assertEqual(len(self.published), 1)

    def test_missing_registered_parent_is_incomplete_not_behavior_change(self):
        original = self.plugin._run_tools
        def without_capture(*args, **kw):
            kw.pop('_capture', None)
            return original(*args, **kw)
        with patch.object(self.plugin, '_run_tools', side_effect=without_capture):
            parent, child, _ = self.continuation_pair()
        self.assertFalse(child['critical_trace_complete'])
        self.assertIn('continuation_provenance_missing', child['limitations'])
        self.assertEqual(len(self.published), 1)
        self.assertEqual(child['status'], 'completed')

    def test_raw_stage0_boundary_before_projection_no_double_text_or_early_tools(self):
        info = self.plan(); cap = info['_tool_capture']
        info['raw'] = 'SYNTHETIC_PREFIX '
        self.ns.update(LEAD_TRIM=0, REP_GUARD=False)
        plane = self.plane()
        output = SimpleNamespace(request_id='capture_request-stage0-turn6', finished=False)
        self.assertIsNone(self.plugin.decide_output(stage_id=0, final_stage_id=2,
            segment_finished=True, segment_token_ids=(), segment_output_metadata={}, output=output))
        output = self.raw_stage0(info, request_id=output.request_id, text=RAW_CALL)
        self.assertEqual(info['raw'], 'SYNTHETIC_PREFIX ')
        self.assertNotIn('calls', info)
        self.assertEqual(self.published, [])
        finish, = [e for e in cap.events if e.get('boundary') == 'stage_finished']
        self.assertEqual(finish['completion_source'], 'native_duplex_output_context.segment_finished')
        self.assertEqual(finish['raw_cumulative_chars'], len('SYNTHETIC_PREFIX '))
        self.assertEqual(finish['raw_text_observation'], 'before_current_output_projection')
        self.assertEqual(finish['mapping'], 'prefix_compat')
        self.assertEqual(finish['native_output_request_id'], output.request_id)
        self.assertEqual((finish['stage_id'], finish['stage_finished']), (0, True))
        self.assertEqual(finish['clock_domain'], 'backend_monotonic')
        self.assertEqual(finish['clock_origin'], cap.run.origin)
        self.assertEqual(finish['mono_ms'], round(finish['mono_ms'], 3))
        self.assertIn('ts_utc', finish)
        list(plane.project({'data_plane_outputs': [output]}))
        self.assertEqual(info['raw'], 'SYNTHETIC_PREFIX ' + RAW_CALL)
        self.assertEqual(self.published, [])
        text, = [e for e in cap.events if e['event'] == 'stage0_text']
        self.assertEqual(text['completion_text'], RAW_CALL)
        self.assertFalse(text['stage_finished'])
        self.assertLess(finish['event_seq'], text['event_seq'])
        written = {}
        with patch.object(cap.run, '_write', side_effect=lambda i, raw, meta: written.update({i: json.loads(meta)})):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertEqual(len(self.published), 1)
        self.assertTrue(cap.document()['critical_trace_complete'])
        self.assertTrue(cap.document()['capture_complete'])
        self.assertTrue(written[1]['critical_trace_complete'])
        self.assertTrue(written[1]['capture_complete'])
        self.assertTrue(written[None]['capture_complete'])
        self.assertEqual(written[None]['requests_critical_incomplete'], 0)

    def test_raw_stage0_completion_is_deduplicated_and_freezes_speculative_state(self):
        info = self.plan(); cap = info['_tool_capture']
        info.update(spec=True, released=False)
        for _ in range(3000):
            self.raw_stage0(info)
        info['released'] = True
        self.raw_stage0(info)
        finishes = [e for e in cap.events if e.get('boundary') == 'stage_finished']
        self.assertEqual(len(finishes), 1)
        self.assertEqual(finishes[0]['speculative_release'], 'held')
        self.assertEqual(finishes[0]['mapping'], 'exact')
        self.assertFalse(cap.limitations)
        self.assertLessEqual(cap.lane_bytes['critical'], DIAG.LANES['critical'][0])
        self.finish(info, 'interrupted')

    def test_raw_stage0_rejects_wrong_stage_request_and_context_without_latch_repair(self):
        info = self.plan(); cap = info['_tool_capture']
        for kwargs in (dict(stage_id=2), dict(stage_id=1), dict(request_id='unknown'), dict(request_id=''),
                       dict(request_id='capture_request1-stage0'), dict(segment_finished=False, output_finished=True)):
            with self.subTest(kwargs=kwargs): self.raw_stage0(info, **kwargs)
        for identity in (None, SimpleNamespace(session_id='wrong_session'),
                         SimpleNamespace(session_id='native_session', fence=SimpleNamespace(epoch=1, turn_id=6)),
                         SimpleNamespace(session_id='native_session', fence=SimpleNamespace(epoch=0, turn_id=7))):
            self.raw_stage0(info, context=SimpleNamespace(segment_finished=True, identity=identity))
        self.buf.latch_input_item_id('new_latch')
        self.assertFalse(any(e.get('boundary') == 'stage_finished' for e in cap.events))
        self.assertEqual(info['input_item_id'], 'input_A')
        with patch.object(cap.run, '_write'):
            doc = self.finish(info)
        self.assertIn('stage0_completion_missing', doc['limitations'])
        self.assertFalse(doc['critical_trace_complete'])
        self.assertFalse(doc['capture_complete'])

    def test_completed_without_raw_stage0_has_incomplete_producer_and_footer(self):
        info = self.plan(); info['raw'] = RAW_CALL; cap = info['_tool_capture']
        written = {}
        with patch.object(cap.run, '_write', side_effect=lambda i, raw, meta: written.update({i: json.loads(meta)})):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertEqual(len(self.published), 1, 'missing telemetry must not suppress product output')
        for doc in (cap.document(), written[1]):
            self.assertEqual(doc['status'], 'completed')
            self.assertIn('stage0_completion_missing', doc['limitations'])
            self.assertFalse(doc['capture_complete'])
            self.assertFalse(doc['critical_trace_complete'])
        self.assertFalse(written[None]['capture_complete'])
        self.assertEqual(written[None]['requests_critical_incomplete'], 1)
        self.assertEqual(written[None]['requests_incomplete'], 1)

    def test_projected_finished_and_later_stage2_never_synthesize_raw_completion(self):
        info = self.plan(); cap = info['_tool_capture']
        self.ns.update(LEAD_TRIM=0, REP_GUARD=False); plane = self.plane()
        projected = SimpleNamespace(request_id='capture_request', stage_id=0, finished=True,
            outputs=[SimpleNamespace(text=RAW_CALL)], multimodal_output={})
        list(plane.project({'data_plane_outputs': [projected]}))
        stage2 = SimpleNamespace(request_id='capture_request', stage_id=2, finished=True,
            outputs=[], multimodal_output={})
        self.assertIs(self.plugin.project_intermediate_output(stage_id=2, output=stage2,
            context=SimpleNamespace(segment_finished=True)), False)
        list(plane.project({'data_plane_outputs': [stage2]}))
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            doc = self.finish(info)
        self.assertTrue(any(e.get('boundary') == 'projected_finished' for e in doc['events']))
        self.assertFalse(any(e.get('boundary') == 'stage_finished' for e in doc['events']))
        self.assertIn('stage0_completion_missing', doc['limitations'])
        self.assertFalse(doc['critical_trace_complete'])
        self.assertFalse(doc['capture_complete'])

    def test_raw_stage0_failure_and_default_off_preserve_forwarding_and_text(self):
        info = self.plan(); cap = info['_tool_capture']
        with patch.object(cap, 'stage0_complete', side_effect=RuntimeError('PRIVATE_PAYLOAD')):
            self.raw_stage0(info, text=RAW_CALL)
        with patch.object(cap, '_event', side_effect=ValueError('PRIVATE_PAYLOAD')):
            self.raw_stage0(info, text=RAW_CALL)
        self.assertIn('observer_failure', cap.limitations)
        self.assertNotIn('PRIVATE_PAYLOAD', json.dumps(cap.document()))
        self.assertNotIn('raw', info)
        self.assertEqual(self.published, [])
        with patch.object(cap.run, '_write'):
            self.finish(info, 'interrupted')
        os.environ.pop('SOPHON_TOOL_DIAGNOSTICS_DIR')
        other = self.plan(request_id='off_request')
        with patch.object(self.plugin, '_match', side_effect=AssertionError('must stay inert')):
            with patch.dict(self.ns, {'_tool_diagnostics': None}):
                self.assertIs(self.plugin.project_intermediate_output(stage_id=0,
                    output=SimpleNamespace(request_id='unknown'), context=None), False)
        self.assertNotIn('_tool_capture', other)
        self.assertNotIn('raw', other)

    def test_raw_stage0_speculative_snapshot_includes_unknown_and_fenced(self):
        states = [({'spec': False}, 'non_speculative'),
                  ({'spec': True, 'released': False}, 'held'),
                  ({'spec': True, 'released': True}, 'released'),
                  ({'spec': True, 'dropped': True}, 'dropped'),
                  ({'spec': True, 'speech_fenced': True}, 'fenced'),
                  ({'spec': True, 'released': None}, 'unknown'),
                  ({'spec': None}, 'unknown')]
        for index, (fields, expected) in enumerate(states):
            info = self.plan(request_id='spec_' + str(index)); info.update(fields)
            self.raw_stage0(info)
            event, = [e for e in info['_tool_capture'].events if e.get('boundary') == 'stage_finished']
            self.assertEqual(event['speculative_release'], expected)
            info['_tool_capture'].finish(info, 'interrupted')
        run = self.plugin._tool_capture_run; run.close(); run.wait(timeout=5)

    def test_raw_stage0_critical_overflow_is_incomplete_without_budget_expansion(self):
        info = self.plan(); cap = info['_tool_capture']
        for index in range(200):
            cap._event('critical_fixture', index=index)
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            doc = self.finish(info)
        self.assertFalse(doc['critical_trace_complete'])
        self.assertFalse(doc['capture_complete'])
        self.assertIn('stage0_completion_missing', doc['limitations'])
        self.assertIn('critical_event_bound', doc['limitations'])
        self.assertTrue(any(e.get('phase') == 'terminal' for e in doc['events']))
        self.assertLessEqual(len(cap.metadata_bytes()), DIAG.METADATA_BYTES)
        # Historical 24-request fixture remains below its old 2 MiB envelope.
        self.assertLess(24 * (DIAG.RAW_BYTES + DIAG.METADATA_BYTES + DIAG.FOOTER_BYTES), 2*1024*1024)

    def test_noncompleted_terminal_without_stage0_is_not_upgraded(self):
        for index, status in enumerate(('interrupted', 'disconnected', 'cancelled', 'dropped')):
            info = self.plan(request_id='terminal_' + str(index)); cap = info['_tool_capture']
            with patch.object(cap.run, '_write'):
                cap.finish(info, status)
                cap.run.wait(timeout=5)
                doc = cap.document()
            self.assertEqual(doc['status'], status)
            self.assertNotIn('stage0_completion_missing', doc['limitations'])
            self.assertTrue(doc['critical_trace_complete'])
            self.assertFalse(any(e.get('boundary') == 'stage_finished' for e in doc['events']))
        run = self.plugin._tool_capture_run; run.close(); run.wait(timeout=5)

    def test_check_direct_decision_branch_does_not_record_reply_completion(self):
        info = self.plan(); cap = info['_tool_capture']
        info['kind'] = 'check'; info['top'] = {}
        self.ns.update(DuplexOutputAction=SimpleNamespace(DIRECT_RESPONSE='direct'),
                       DuplexOutputDecision=lambda **kw: SimpleNamespace(**kw))
        with patch.object(self.plugin, '_finish_check') as finish_check:
            decision = self.plugin.decide_output(stage_id=0, final_stage_id=2,
                segment_finished=True, segment_token_ids=(), segment_output_metadata={},
                output=SimpleNamespace(request_id='capture_request', finished=False, outputs=[]))
        self.assertEqual(decision.action, 'direct')
        self.assertTrue(decision.metadata['sophon_check'])
        finish_check.assert_called_once_with('capture_request', info)
        self.raw_stage0(info)  # defensive: an erroneous caller cannot certify a check as reply
        self.assertFalse(any(e.get('boundary') == 'stage_finished' for e in cap.events))
        self.finish(info, 'interrupted')

    def test_raw_stage0_alias_bound_and_late_observations_stay_bounded(self):
        info = self.plan(); cap = info['_tool_capture']
        for index in range(12):
            self.raw_stage0(info, request_id='capture_request-stage0-' + str(index))
        self.assertEqual(len(cap.stage0_boundaries), 8)
        self.assertEqual(len([e for e in cap.events if e.get('boundary') == 'stage_finished']), 8)
        self.assertIn('critical_alias_bound', cap.limitations)
        with patch.object(cap.run, '_write'):
            self.finish(info)
        before = cap.metadata_bytes()
        self.raw_stage0(info)
        self.assertEqual(cap.metadata_bytes(), before)
        self.assertFalse(cap.document()['critical_trace_complete'])
        self.assertFalse(cap.document()['capture_complete'])

    def test_negotiated_speech_raw_completion_still_accumulates_only_in_projection(self):
        info = self.plan(); cap = info['_tool_capture']
        self.buf.speech_control = dict(generation=0, owner=None, request_id=None)
        info.update(speech_generation=0, speech_owner=None)
        self.ns['NATIVE_SPEECH_CONTROL_V1'] = True
        plane = self.plane()
        raw = 'SYNTHETIC_CAPTION ' + RAW_CALL
        output = self.raw_stage0(info, text=raw)
        self.assertNotIn('raw', info)
        events = list(plane.project({'data_plane_outputs': [output]}))
        self.assertEqual(events[0]['text'], 'SYNTHETIC_CAPTION ')
        self.assertEqual(info['raw'], raw)
        self.assertEqual(self.published, [])
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            doc = self.finish(info)
        self.assertEqual(cap.raw, raw.encode())
        self.assertEqual(len(self.published), 1)
        self.assertTrue(doc['capture_complete'])
        self.assertTrue(doc['critical_trace_complete'])

    def next_buffer(self, index):
        self.buf = self.ns['SophonBuffer']()
        self.buf.tool_mode = 'client'; self.buf.bridge_key = 'synthetic_bridge_' + str(index)
        self.plugin._bufs[id(self.buf)] = self.buf
        self.plugin._keys[self.buf.bridge_key] = self.buf
        self.buf.latch_input_item_id('input_' + str(index)); append_audio(self.buf)

    def test_frozen_reservation_and_planner_source_witnesses_survive_reset_and_new_latch(self):
        self.buf.pending_reply = True
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        self.assertEqual(self.buf.speech_ms, 0)
        self.buf.latch_input_item_id('input_B')
        info = self.plan(payload=reservation.payload)
        cap = info['_tool_capture']
        source, = [e for e in cap.events if e['event'] == 'input_owner_provenance']
        rows = source['source_witnesses']
        self.assertTrue(source['source_witness_complete'])
        self.assertEqual([r['owner_boundary'] for r in rows],
                         ['first_assignment', 'reservation_creation', 'planner_entry'])
        first, reserved, planned = rows
        self.assertEqual(first['utt_input_item_id_after'], 'input_A')
        self.assertEqual(first['planned_request'], 'unbound')
        self.assertEqual(reserved['payload_input_item_id'], 'input_A')
        self.assertEqual(planned['payload_input_item_id'], 'input_A')
        self.assertEqual(planned['current_input_item_id'], 'input_B')
        self.assertEqual(planned['planned_request'], 'capture_request')
        self.assertEqual(planned['mapping'], 'exact')
        self.assertEqual({r['owner_utterance_seq'] for r in rows}, {0})
        self.assertEqual(len({r['owner_buffer'] for r in rows}), 1)
        before = json.dumps(rows, sort_keys=True)
        self.buf._reset_turn(); reservation.payload['_sophon_owner_witnesses'].clear()
        self.assertEqual(json.dumps(source['source_witnesses'], sort_keys=True), before)
        self.assertEqual(info['input_item_id'], 'input_A')
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertEqual(self.published, [])
        self.assertTrue(cap.document()['critical_trace_complete'])

    def test_first_null_operands_persist_independently_of_latest_latch(self):
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        reservation = self.buf.prepare_commit(operation_id='mixed_reply', chunk_period_ms=20)
        info = self.plan(payload=reservation.payload); cap = info['_tool_capture']
        source, = [e for e in cap.events if e['event'] == 'input_owner_provenance']
        first, loss, reserved, planned = source['source_witnesses']
        self.assertEqual(first['owner_boundary'], 'first_assignment')
        self.assertEqual(loss['owner_boundary'], 'null_transition')
        self.assertEqual(loss['utt_input_item_id_before'], 'input_A')
        self.assertIsNone(loss['utt_input_item_id_after'])
        self.assertEqual(loss['contributing_input_item_id'], 'input_B')
        self.assertEqual(loss['owner_source'], 'frame')
        self.assertIsNone(reserved['payload_input_item_id'])
        self.assertIsNone(planned['payload_input_item_id'])
        for row in source['source_witnesses']:
            self.assertIn('ts_utc', row); self.assertIn('clock_origin', row)
            self.assertEqual(row['clock_domain'], 'backend_monotonic')
            self.assertEqual(row['mono_ms'], round(row['mono_ms'], 3))
            self.assertFalse(row['trace_complete'])
            self.assertNotIn('metadata_omitted', row)
            self.assertLessEqual(row['mono_ms'], source['mono_ms'])
        self.assertNotIn(RAW_CALL, json.dumps(source))
        self.assertNotIn('audio', json.dumps(source))
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertTrue(cap.document()['critical_trace_complete'])
        self.assertEqual(self.published, [])

    def test_recovery_skip_witness_keeps_decision_operands(self):
        self.buf._accept_reply(bytes(self.buf.utt))
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        reservation = self.buf.prepare_commit(operation_id='new_B', chunk_period_ms=20)
        info = self.plan(payload=reservation.payload); info['raw'] = RAW_CALL
        cap = info['_tool_capture']
        source, = [e for e in cap.events if e['event'] == 'input_owner_provenance']
        recovery, first, reserved, planned = source['source_witnesses']
        self.assertEqual(recovery['owner_boundary'], 'recovery_decision')
        self.assertEqual(recovery['previous_input_item_id'], 'input_A')
        self.assertEqual(recovery['source_input_item_id'], 'input_B')
        self.assertEqual(recovery['reason'], 'cross_owner')
        self.assertTrue(recovery['source_owner_verified'])
        self.assertFalse(recovery['accepted'])
        self.assertEqual(first['utt_input_item_id_after'], 'input_B')
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertTrue(cap.document()['critical_trace_complete'])
        self.assertEqual(len(self.published), 1)
        self.assertLessEqual(len(cap.metadata_bytes()), DIAG.METADATA_BYTES)

    def test_source_witness_overflow_is_critical_incomplete_without_publication_change(self):
        self.buf._owner_witness_overflow = True
        info = self.plan(); info['raw'] = RAW_CALL; cap = info['_tool_capture']
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertIn('owner_witness_incomplete', cap.limitations)
        self.assertFalse(cap.document()['critical_trace_complete'])
        self.assertEqual(len(self.published), 1)

    def test_same_owner_recovery_witness_and_full_five_row_first_loss_fit_critical_budget(self):
        self.buf._accept_reply(bytes(self.buf.utt)); append_audio(self.buf)
        self.assertTrue(self.buf.merge_pending)
        self.buf.latch_input_item_id('input_B'); append_audio(self.buf)
        reservation = self.buf.prepare_commit(operation_id='mixed_recovered_reply', chunk_period_ms=20)
        info = self.plan(payload=reservation.payload); info['raw'] = RAW_CALL
        cap = info['_tool_capture']
        source, = [e for e in cap.events if e['event'] == 'input_owner_provenance']
        recovery, first, loss, reserved, planned = source['source_witnesses']
        self.assertEqual(recovery['reason'], 'same_owner'); self.assertTrue(recovery['accepted'])
        self.assertEqual(recovery['source_input_item_id'], 'input_A')
        self.assertEqual(first['owner_source'], 'recovery')
        self.assertEqual(loss['utt_input_item_id_before'], 'input_A')
        self.assertIsNone(loss['utt_input_item_id_after'])
        self.assertEqual(loss['contributing_input_item_id'], 'input_B')
        cap.stage0(info, '', 'capture_request', False)
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertTrue(cap.document()['critical_trace_complete'])
        self.assertEqual(self.published, [])
        self.assertLessEqual(len(cap.metadata_bytes()), DIAG.METADATA_BYTES)
        self.assertLessEqual(cap.lane_bytes['critical'], DIAG.LANES['critical'][0])

    def test_retry_replaces_reservation_witness_without_growing_source_proof(self):
        self.buf.pending_reply = True
        reservation = append_audio(self.buf, 0., 0, allow_emit=True)
        first = reservation.payload['_sophon_owner_witnesses'][0].copy()
        for _ in range(3):
            reservation.rollback()
            reservation = append_audio(self.buf, 0., 0, allow_emit=True)
            rows = reservation.payload['_sophon_owner_witnesses']
            self.assertEqual([r['owner_boundary'] for r in rows], ['first_assignment', 'reservation_creation'])
            self.assertEqual(rows[0], first)
            self.assertEqual(rows[-1]['payload_input_item_id'], 'input_A')
        self.assertEqual(reservation.payload['sophon_retry'], 3)
        reservation.commit()
        info = self.plan(payload=reservation.payload); info['raw'] = RAW_CALL
        cap = info['_tool_capture']
        self.raw_stage0(info)
        with patch.object(cap.run, '_write'):
            self.plugin._finish_reply('capture_request', completed=True)
            cap.run.close(); cap.run.wait(timeout=5)
        self.assertTrue(cap.document()['critical_trace_complete'])
        self.assertEqual(len(self.published), 1)

    def test_original_planner_captures_second_session_on_same_plugin(self):
        plane = self.plane()
        first = self.plan(request_id='first_request')
        first['raw'] = RAW_CALL
        self.raw_stage0(first)
        self.plugin._finish_reply('first_request', completed=True)
        first_run = first['_tool_capture'].run
        plane.close_session('native_session'); first_run.wait(timeout=5)
        self.assertTrue(first_run.closed)
        if os.name == 'posix':
            original_files = {p.name: p.read_bytes() for p in self.root.iterdir()}
        self.next_buffer(2)
        second = self.plan(request_id='second_request', session_id='native_session_2')
        self.assertIsNotNone(second.get('_tool_capture'), 'second session must be admitted')
        second_run = second['_tool_capture'].run
        self.assertIsNot(second_run, first_run)
        self.assertFalse(second_run.closed)
        self.assertNotEqual(second_run.directory, first_run.directory)
        self.assertIs(first_run.inventory, second_run.inventory)
        self.assertEqual(second_run.inventory.requests_admitted, 2)
        second['raw'] = RAW_CALL + ' SECOND_SYNTHETIC'
        self.raw_stage0(second)
        self.plugin._finish_reply('second_request', completed=True)
        plane.close_session('native_session_2'); second_run.wait(timeout=5)
        self.assertEqual(len(self.published), 2)
        for run, info, session_id in ((first_run, first, 'native_session'),
                                     (second_run, second, 'native_session_2')):
            cap = info['_tool_capture']; doc = cap.document()
            self.assertEqual(doc['native_session_id'], session_id)
            self.assertEqual(doc['inventory_id'], run.inventory.inventory_id)
            self.assertEqual(doc['run_id'], run.run_id)
            terminal = [e for e in doc['events'] if e.get('phase') == 'terminal']
            self.assertEqual(len(terminal), 1)
            self.assertEqual(terminal[0]['reason'], 'completed')
            self.assertEqual(terminal[0]['published_count'], 1)
            self.assertTrue(any(e['event'] == 'calls_selection' for e in doc['events']))
            self.assertTrue(any(e.get('reason') == 'bridge_push_returned' for e in doc['events']))
            if os.name == 'posix':
                leaf = Path(run.directory)
                self.assertEqual(set(p.name for p in leaf.iterdir()),
                                 {'request-01.raw.txt', 'request-01.json', 'capture-status.json'})
                saved = json.loads((leaf/'request-01.json').read_bytes())
                self.assertEqual(saved['native_session_id'], session_id)
                self.assertTrue(saved['critical_trace_complete'])
                self.assertEqual(stat.S_IMODE(leaf.stat().st_mode), 0o700)
                self.assertTrue(all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in leaf.iterdir()))
                self.assertEqual((leaf/'request-01.raw.txt').read_bytes(), info['raw'].encode())
                footer = json.loads((leaf/'capture-status.json').read_bytes())
                self.assertEqual((footer['inventory_id'], footer['run_id']),
                                 (saved['inventory_id'], saved['run_id']))
                self.assertEqual(footer['native_session_id'], session_id)
                self.assertEqual(footer['requests_written'], 1)
                self.assertTrue(footer['capture_complete'])
                self.assertEqual(footer['capture_scope'], 'admitted_before_close')
                self.assertEqual(footer['requests_critical_incomplete'], 0)
                self.assertFalse(footer['inventory_complete'])
                self.assertLessEqual((leaf/'capture-status.json').stat().st_size, 1024)
            else:
                self.assertEqual(cap.persistence_status, 'failed')
                self.assertTrue(run.failed)
                self.assertFalse(Path(run.directory).exists())
        if os.name == 'posix':
            self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, original_files)

    def test_process_request_and_run_budget_never_reset_across_sessions_or_plugins(self):
        plane = self.plane()
        inventory = None
        for index in range(1, 25):
            self.next_buffer(index)
            session_id = 'session_' + str(index)
            rid = 'request_' + str(index)
            info = self.plan(request_id=rid, session_id=session_id)
            cap = info.get('_tool_capture')
            self.assertIsNotNone(cap)
            run = cap.run
            inventory = run.inventory if inventory is None else inventory
            self.assertIs(run.inventory, inventory)
            self.assertEqual(run.run_index, index)
            self.assertEqual(Path(run.directory), self.root if index == 1 else
                             Path(str(self.root) + '.run-' + str(index).zfill(2)))
            info['raw'] = RAW_CALL
            self.plugin._finish_reply(rid, completed=True)
            plane.close_session(session_id); run.wait(timeout=5)
        self.assertEqual((inventory.requests_admitted, len(inventory.runs)), (24, 24))
        self.assertTrue(all(r.closed for r in inventory.runs))
        self.assertTrue(all(len(r.futures) == 2 for r in inventory.runs))
        # Historical 24-request fixture remains below its old 2 MiB envelope.
        self.assertLess(24 * (DIAG.RAW_BYTES + DIAG.METADATA_BYTES + DIAG.FOOTER_BYTES), 2*1024*1024)
        rejected = self.plan(request_id='overflow', session_id='new_session_over_budget')
        self.assertIsNone(rejected.get('_tool_capture'))
        self.assertEqual(rejected['_tool_capture_rejection'], 'process_run_limit')
        # A second plugin instance in the same process cannot get a fresh budget.
        other_ns, self.plugin, self.buf, _ = native_fixture()
        # AST fixtures load fresh helper modules; real plugin instances import
        # one module in a process. Retain that same real helper here as well.
        other_ns['_tool_diagnostics'] = self.ns['_tool_diagnostics']
        self.buf.latch_input_item_id('other_plugin_input'); append_audio(self.buf)
        rejected = self.plan(request_id='other_plugin_request', session_id='other_plugin_session')
        self.assertIs(self.plugin._tool_capture_inventory, inventory)
        self.assertIsNone(rejected.get('_tool_capture'))
        self.assertEqual(rejected['_tool_capture_rejection'], 'process_run_limit')
        self.assertEqual(inventory.requests_rejected, 2)
        self.assertEqual((inventory.requests_admitted, len(inventory.runs)), (24, 24))
        if os.name == 'posix':
            total = sum(p.stat().st_size for r in inventory.runs for p in Path(r.directory).iterdir())
            self.assertLess(total, 2*1024*1024)
            for run in inventory.runs:
                footer = json.loads((Path(run.directory)/'capture-status.json').read_bytes())
                self.assertFalse(footer['inventory_complete'])
                self.assertLessEqual((Path(run.directory)/'capture-status.json').stat().st_size, 1024)
        else:
            self.assertTrue(all(r.failed and not Path(r.directory).exists() for r in inventory.runs))

    def test_close_uses_session_owner_not_latest_or_unrelated_run(self):
        plane = self.plane()
        first = self.plan(request_id='first')
        first['raw'] = RAW_CALL
        self.plugin._finish_reply('first', completed=True)
        first_run = first['_tool_capture'].run
        self.next_buffer(2)
        second = self.plan(request_id='second', session_id='second_session')
        second_run = second['_tool_capture'].run
        self.assertIs(self.plugin._tool_capture_run, second_run)
        plane.close_session('unrelated')
        self.assertFalse(first_run.closed); self.assertFalse(second_run.closed)
        plane.close_session('native_session'); first_run.wait(timeout=5)
        self.assertTrue(first_run.closed); self.assertFalse(second_run.closed)
        self.assertFalse(second['_tool_capture'].finished)
        second['raw'] = RAW_CALL
        self.plugin._finish_reply('second', completed=True)
        plane.close_session('native_session')  # even a completed latest run is not this session's
        self.assertFalse(second_run.closed)
        plane.close_session('second_session'); second_run.wait(timeout=5)
        self.assertEqual([c.status for r in (first_run, second_run) for c in r.requests],
                         ['completed', 'completed'])
        self.assertEqual((len(first_run.futures), len(second_run.futures)), (2, 2))

    def test_independent_session_writers_drain_without_crossover(self):
        import threading
        started, release = threading.Event(), threading.Event()
        plane = self.plane()
        first = self.plan(request_id='blocked_first')
        first_run = first['_tool_capture'].run
        original_write = first_run._write
        def blocked_write(index, raw, metadata):
            if index is not None:
                started.set()
                if not release.wait(timeout=5):
                    raise TimeoutError('synthetic bounded writer wait')
            original_write(index, raw, metadata)
        try:
            with patch.object(first_run, '_write', side_effect=blocked_write):
                first['raw'] = RAW_CALL
                self.plugin._finish_reply('blocked_first', completed=True)
                self.assertTrue(started.wait(timeout=5))
                plane.close_session('native_session')
                self.next_buffer(2)
                second = self.plan(request_id='independent_second', session_id='independent_session')
                second['raw'] = RAW_CALL
                self.plugin._finish_reply('independent_second', completed=True)
                second_run = second['_tool_capture'].run
                plane.close_session('independent_session'); second_run.wait(timeout=5)
                self.assertTrue(second_run.closed)
                self.assertFalse(first_run.futures[0].done())
                release.set(); first_run.wait(timeout=5)
        finally:
            release.set(); first_run.close(); first_run.wait(timeout=5)
        self.assertEqual((len(first_run.futures), len(second_run.futures)), (2, 2))
        expected = 'written' if os.name == 'posix' else 'failed'
        self.assertEqual([r.requests[0].persistence_status for r in (first_run, second_run)], [expected]*2)

    def test_rejections_are_explicit_and_closed_footer_is_immutable(self):
        plane = self.plane()
        info = self.plan(); info['raw'] = RAW_CALL
        self.plugin._finish_reply('capture_request', completed=True)
        run = info['_tool_capture'].run
        plane.close_session('native_session'); run.wait(timeout=5)
        footer = (self.root/'capture-status.json').read_bytes() if os.name == 'posix' else None
        closed_rejections = run.requests_rejected
        rejected = self.plan(request_id='late_same_session')
        self.assertIsNone(rejected.get('_tool_capture'))
        self.assertEqual(rejected['_tool_capture_rejection'], 'session_closed')
        self.assertEqual(run.requests_rejected, closed_rejections)
        for session_id in (None, '', 'x'*127):
            rejected = self.plan(request_id='unbound', session_id=session_id)
            self.assertIsNone(rejected.get('_tool_capture'))
            self.assertEqual(rejected['_tool_capture_rejection'], 'native_session_unbound')
        os.environ['SOPHON_TOOL_DIAGNOSTICS_DIR'] = str(self.root) + '_different'
        rejected = self.plan(request_id='changed_directory', session_id='fresh_session')
        self.assertIsNone(rejected.get('_tool_capture'))
        self.assertEqual(rejected['_tool_capture_rejection'], 'capture_directory_changed')
        self.assertEqual(run.inventory.requests_admitted, 1)
        self.assertEqual(run.inventory.requests_rejected, 5)
        self.assertEqual(len(run.inventory.runs), 1)
        plane.close_session('native_session')
        self.assertEqual(len(run.futures), 2)
        if os.name == 'posix':
            self.assertEqual((self.root/'capture-status.json').read_bytes(), footer)
            self.assertFalse(json.loads(footer)['inventory_complete'])

    def test_footer_rejection_completeness_and_maximum_size_on_all_platforms(self):
        captured = []
        info = self.plan(session_id='x'*126)  # exactly 128 encoded JSON bytes
        run = info['_tool_capture'].run
        def collect(index, raw, metadata):
            if index is None: captured.append(metadata)
        with patch.object(run, '_write', side_effect=collect):
            for index in range(1, 64):
                current = self.plan(request_id='limited_' + str(index), session_id='x'*126)
                current['_tool_capture'].finish(current, 'interrupted')
            rejected = self.plan(request_id='over_budget', session_id='x'*126)
            self.assertIsNone(rejected.get('_tool_capture'))
            self.assertEqual(rejected['_tool_capture_rejection'], 'process_request_limit')
            info['_tool_capture'].finish(info, 'interrupted')
            run.requests_rejected = 2**53
            run.inventory.requests_rejected = 2**53
            run.close(); run.wait(timeout=5)
        self.assertEqual(len(captured), 1)
        footer = json.loads(captured[0])
        self.assertLessEqual(len(captured[0]), DIAG.FOOTER_BYTES)
        self.assertEqual(footer['requests_admitted'], 64)
        self.assertEqual(footer['requests_rejected'], 2**53)
        self.assertEqual(footer['process_requests_admitted'], 64)
        self.assertEqual(footer['process_requests_rejected'], 2**53)
        self.assertTrue(footer['request_limit_reached'])
        self.assertFalse(footer['capture_complete'])
        self.assertFalse(footer['inventory_complete'])
        with self.assertRaisesRegex(OSError, 'private capture byte bound'):
            run._write(None, b'', b'x'*(DIAG.FOOTER_BYTES + 1))

    def test_second_leaf_refuses_existing_directory_or_posix_symlink(self):
        plane = self.plane()
        first = self.plan(); first['raw'] = RAW_CALL
        self.plugin._finish_reply('capture_request', completed=True)
        first_run = first['_tool_capture'].run
        plane.close_session('native_session'); first_run.wait(timeout=5)
        leaf = Path(str(self.root) + '.run-02')
        target = Path(self.tmp.name)/'unrelated'; target.mkdir()
        sentinel = target/'sentinel'; sentinel.write_text('untouched', encoding='utf-8')
        if os.name == 'posix':
            leaf.symlink_to(target, target_is_directory=True)
        else:
            leaf.mkdir(); (leaf/'sentinel').write_text('untouched', encoding='utf-8')
        self.next_buffer(2)
        second = self.plan(request_id='second', session_id='native_session_2')
        second['raw'] = RAW_CALL
        self.plugin._finish_reply('second', completed=True)
        second_run = second['_tool_capture'].run
        plane.close_session('native_session_2'); second_run.wait(timeout=5)
        self.assertEqual(second['_tool_capture'].persistence_status, 'failed')
        self.assertTrue(second_run.failed)
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'untouched')
        self.assertEqual(set(p.name for p in leaf.iterdir()), {'sentinel'})
        self.assertEqual(len(self.published), 2)
        self.assertEqual(second_run.inventory.requests_admitted, 2)

    def test_trailing_separator_still_uses_generated_sibling_leaves(self):
        os.environ['SOPHON_TOOL_DIAGNOSTICS_DIR'] = str(self.root) + os.sep
        plane = self.plane()
        first = self.plan()
        first_run = first['_tool_capture'].run
        plane.close_session('native_session'); first_run.wait(timeout=5)
        self.next_buffer(2)
        second = self.plan(request_id='second', session_id='second_session')
        second_run = second['_tool_capture'].run
        self.assertEqual(Path(second_run.directory), Path(str(self.root) + '.run-02'))
        self.assertEqual(Path(second_run.directory).parent, self.root.parent)
        plane.close_session('second_session'); second_run.wait(timeout=5)
        if os.name == 'posix':
            self.assertEqual(first['_tool_capture'].persistence_status, 'written')
            self.assertEqual(second['_tool_capture'].persistence_status, 'written')
        else:
            self.assertTrue(first_run.failed and second_run.failed)

    def test_invalid_base_cannot_become_valid_by_suffixing_later_sessions(self):
        for base in ('relative', str(self.root/'..')):
            with self.subTest(base_kind='relative' if base == 'relative' else 'traversal'):
                # Independent startup bindings; neither invalid attempt may allocate a run.
                with patch.object(self.ns['_tool_diagnostics'], '_inventory', None):
                    os.environ['SOPHON_TOOL_DIAGNOSTICS_DIR'] = base
                    for index in range(2):
                        info = self.plan(request_id='invalid_' + str(index), session_id='session_' + str(index))
                        self.assertIsNone(info.get('_tool_capture'))
                        self.assertEqual(info['_tool_capture_rejection'], 'capture_directory_invalid')
                    inventory = self.plugin._tool_capture_inventory
                    self.assertEqual((inventory.requests_admitted, len(inventory.runs)), (0, 0))
                    self.assertEqual(inventory.requests_rejected, 2)
        self.assertFalse(self.root.exists())

    def test_lost_unfinished_request_has_explicit_incomplete_footer(self):
        info = self.plan()
        run = info['_tool_capture'].run
        self.plugin._reqs.pop('capture_request')  # no fabricated terminal success
        captured = []
        with patch.object(run, '_write', side_effect=lambda index, raw, meta: captured.append((index, meta))):
            self.plane().close_session('native_session'); run.wait(timeout=5)
        self.assertTrue(run.closed)
        self.assertEqual(len(captured), 1)
        index, metadata = captured[0]
        self.assertIsNone(index)
        footer = json.loads(metadata)
        self.assertEqual(footer['requests_finished'], 0)
        self.assertEqual(footer['requests_written'], 0)
        self.assertEqual(footer['requests_incomplete'], 1)
        self.assertEqual(footer['requests_critical_incomplete'], 1)
        self.assertFalse(footer['capture_complete'])
        self.assertFalse(footer['inventory_complete'])
        self.assertTrue(run.executor._shutdown)

    def test_footer_writer_allocation_failure_cannot_escape_session_close(self):
        info = self.plan()
        run = info['_tool_capture'].run
        self.plugin._reqs.pop('capture_request')
        with patch.object(self.ns['_tool_diagnostics'], 'ThreadPoolExecutor', side_effect=RuntimeError('synthetic')):
            self.plane().close_session('native_session')
        self.assertTrue(run.closed)
        self.assertTrue(run.failed)
        self.assertIsNone(run.executor)
        self.assertEqual(run.futures, [])
        self.assertIn('writer_close_failure', info['_tool_capture'].limitations)
        self.assertFalse(info['_tool_capture'].document()['critical_trace_complete'])
        self.assertFalse(self.root.exists())

    def test_default_off_has_no_capture_threads_files_or_parser_observer(self):
        os.environ.pop('SOPHON_TOOL_DIAGNOSTICS_DIR')
        with patch.object(DIAG, 'CaptureRun', side_effect=AssertionError('must stay inert')):
            info = self.plan(); info['raw'] = RAW_CALL
            self.plugin._announce(info)
        self.assertNotIn('_tool_capture', info)
        self.assertFalse(hasattr(self.plugin, '_tool_capture_run'))
        self.assertFalse(self.root.exists())
        self.assertEqual(len(self.published), 1)

    def test_only_negotiated_client_tools_current_or_request_owner_admitted(self):
        self.buf.input_correlation = False
        info = self.plan(); self.assertNotIn('_tool_capture', info)
        self.buf.input_correlation = True
        self.buf.latch_input_item_id(None)
        self.buf.utt_input_item_id = None
        info = self.plan(request_id='unowned'); self.assertNotIn('_tool_capture', info)
        self.buf.latch_input_item_id('input_B')
        payload = self.buf._payload('reply'); payload['input_item_id'] = None
        info = self.plan(request_id='owner_unknown', payload=payload)
        self.assertIn('_tool_capture', info)
        self.assertIsNone(info['input_item_id'])
        self.finish(info, 'disconnected')

    def test_valid_call_owner_suppression_retains_actual_pre_filter_count(self):
        info = self.plan(); info['raw'] = RAW_CALL
        self.buf.latch_input_item_id('input_B')
        self.plugin._finish_reply('capture_request', completed=True)
        self.plugin._tool_capture_run.close(); self.plugin._tool_capture_run.wait(timeout=5)
        doc = info['_tool_capture'].document()
        self.assertEqual(self.published, [])
        decisions = [e for e in doc['events'] if e['event'] == 'publication_decision']
        self.assertTrue(any(e['reason'] == 'input_owner_suppressed' and e['request_owner_retired'] for e in decisions))
        selected = [e for e in doc['events'] if e['event'] == 'calls_selection'][-1]
        self.assertEqual((selected['pre_filter_count'], selected['post_filter_count']), (1, 0))
        self.assertEqual(selected['source'], 'parsed_at_finish')
        self.assertEqual(doc['status'], 'completed')

    def test_malformed_and_cached_selection_no_reparse(self):
        info = self.plan(); info['raw'] = '<tool_call>bad</tool_call>'
        self.plugin._announce(info)
        cached = info['calls']
        info['raw'] += RAW_CALL
        with patch.object(TOOLS, 'parse_tool_calls', side_effect=AssertionError('cached means no parse')):
            self.plugin._finish_reply('capture_request', completed=True)
        doc = self.finish(info)
        self.assertEqual(cached, [])
        self.assertTrue(any(e.get('reason') == 'json_decode_rejected_or_null' for e in doc['events']))
        selected = [e for e in doc['events'] if e['event'] == 'calls_selection'][-1]
        self.assertEqual(selected['source'], 'announced_cache')
        self.assertEqual(selected['pre_filter_count'], 0)

    def test_exact_raw_schema_and_delta_caption_snapshots(self):
        info = self.plan(); cap = info['_tool_capture']
        plane_ns = __import__('test_logging_boundaries').original_classes(
            'tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], self.ns)
        plane_ns.update(LEAD_TRIM=0, REP_GUARD=False)
        plane = plane_ns['SophonDataPlane'](self.plugin, lambda *_: '')
        raw = ''
        for delta in ('让我查一下。', '让我查一下。', RAW_CALL):
            raw += delta
            output = SimpleNamespace(request_id='capture_request-stage0-turn6', stage_id=0,
                finished=delta == RAW_CALL, outputs=[SimpleNamespace(text=delta)], multimodal_output={})
            events = list(plane.project({'data_plane_outputs':[output]}, context={'turn_id':6}))
            self.assertEqual(events[0]['text'], '' if delta == RAW_CALL else delta)
        doc = self.finish(info)
        self.assertEqual(cap.raw, raw.encode('utf-8'))
        self.assertEqual(doc['normalized_tools'], SCHEMA)
        self.assertEqual(doc['schema_sha256'], hashlib.sha256(json.dumps(SCHEMA, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        stage = [e for e in doc['events'] if e['event'] == 'stage0_text']
        self.assertEqual([e['completion_text'] for e in stage], ['让我查一下。', '让我查一下。', RAW_CALL])
        self.assertEqual(stage[-1]['raw_cumulative_chars'], len(raw))
        caption = [e for e in doc['events'] if e['event'] == 'caption_projection']
        self.assertEqual(caption[1]['caption_cumulative'], '让我查一下。让我查一下。')
        self.assertEqual(caption[1]['caption_delta'], '让我查一下。')
        self.assertEqual(doc['native_fence_turn_id'], 6)
        self.assertIsNone(doc['turn_id'])
        for e in doc['events']:
            self.assertIn('ts_utc', e); self.assertEqual(e['clock_domain'], 'backend_monotonic')
            self.assertIn('clock_origin', e); self.assertIn('mono_ms', e)

    def test_request_raw_event_and_total_byte_bounds_explicit(self):
        caps = []
        for n in range(66):
            info = self.plan(request_id='req_'+str(n))
            if '_tool_capture' not in info: continue
            cap = info['_tool_capture']; caps.append(cap)
            info['raw'] = '测' * 70000
            for _ in range(140): cap.stage0(info, 'x'*1000, 'native_stage0', False)
            cap.finish(info, 'disconnected')
        run = self.plugin._tool_capture_run; run.close(); run.wait(timeout=5)
        self.assertEqual(len(caps), 64)
        for cap in caps:
            doc = cap.document()
            self.assertLessEqual(len(cap.raw), 65536)
            self.assertTrue(doc['raw_truncated']); self.assertTrue(doc['events_truncated'])
            self.assertLessEqual(len(cap.metadata_bytes()), 20480)
            self.assertEqual(doc['status'], 'disconnected')
        self.assertLess(sum(len(c.raw) + len(c.metadata_bytes()) for c in caps) + 4096, 6*1024*1024)

    def test_snapshot_and_repeated_announce_storm_cannot_starve_critical_trace(self):
        info = self.plan(); info.update(raw=RAW_CALL, spec=True, released=False)
        cap = info['_tool_capture']; run = self.plugin._tool_capture_run
        with patch.object(run, '_write'):
            for _ in range(3000):
                cap.stage0(info, 'x'*500, 'native_stage0', False)
                cap.caption(info, 'native_stage0', 'before', 'caption'*100, 'held')
                self.plugin._announce(info)
            info['released'] = True
            self.raw_stage0(info)
            self.plugin._finish_reply('capture_request', completed=True)
            run.close(); run.wait(timeout=5)
        doc = cap.document()
        self.assertTrue(doc['critical_trace_complete'])
        self.assertFalse(doc['snapshot_complete'])
        self.assertTrue(doc['events_truncated'])
        self.assertFalse(doc['raw_truncated'])
        self.assertGreater(doc['critical_repeats_suppressed'], 0)
        self.assertEqual(len(self.published), 1)
        kinds = {e['event'] for e in doc['events']}
        self.assertTrue({'parser_candidate','calls_selection','publication_decision','stage0_lifecycle'} <= kinds)
        self.assertTrue(any(e.get('phase')=='terminal' for e in doc['events']))
        self.assertTrue(any(e.get('reason')=='bridge_push_returned' for e in doc['events']))
        self.assertLessEqual(len(cap.metadata_bytes()), DIAG.METADATA_BYTES)
        self.assertLessEqual(len(doc['events']), DIAG.MAX_EVENTS)

    def test_critical_overflow_fails_closed_but_selection_and_terminal_are_reserved(self):
        info = self.plan(); info['raw'] = RAW_CALL
        cap = info['_tool_capture']; run = self.plugin._tool_capture_run
        with patch.object(run, '_write'):
            observe = cap.parser_observer('announce')
            for index in range(2000):
                observe(dict(candidate_index=index, reason='accepted', char_start=index, char_end=index+1))
            self.plugin._finish_reply('capture_request', completed=True)
            run.close(); run.wait(timeout=5)
        doc = cap.document()
        self.assertFalse(doc['critical_trace_complete'])
        self.assertTrue(doc['critical_events_truncated'])
        self.assertTrue(any(e['event']=='calls_selection' for e in doc['events']))
        self.assertTrue(any(e.get('phase')=='admission' for e in doc['events']))
        self.assertTrue(any(e.get('phase')=='terminal' for e in doc['events']))
        self.assertLessEqual(len(cap.metadata_bytes()), DIAG.METADATA_BYTES)

    def test_routine_owner_counts_and_final_reason_survive_capture_off(self):
        import io
        import logging
        os.environ.pop('SOPHON_TOOL_DIAGNOSTICS_DIR')
        logger = self.ns['logger']; stream = io.StringIO()
        logger.handlers = [logging.StreamHandler(stream)]; logger.setLevel(logging.INFO)
        payload = self.buf._payload('reply'); payload['input_item_id'] = None
        info = self.plan(payload=payload); info['raw'] = RAW_CALL
        self.plugin._announce(info)
        self.plugin._finish_reply('capture_request', completed=True)
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        rows = [r for r in rows if r['event']=='tool_ownership']
        self.assertEqual([r['phase'] for r in rows], ['admission','announce','terminal'])
        terminal = rows[-1]
        self.assertEqual(terminal['reason'], 'input_unbound')
        self.assertFalse(terminal['request_owner_present'])
        self.assertTrue(terminal['current_owner_present'])
        self.assertEqual((terminal['pre_filter_count'], terminal['post_filter_count']), (1,0))
        self.assertTrue(terminal['parser_ran'])
        for row in rows:
            self.assertNotIn('metadata_omitted', row)
            self.assertIn('ts_utc', row)
            self.assertEqual(row['clock_domain'], 'backend_monotonic')
            self.assertIn('clock_origin', row)
            self.assertEqual(row['mono_ms'], round(row['mono_ms'],3))
            self.assertFalse(row['trace_complete'])
            for key in ('session_id','turn_id','generation_id','delivery_id'):
                self.assertEqual(row[key], 'unbound')
            self.assertEqual(row['speculative_release'], 'non_speculative')
        self.assertNotIn(RAW_CALL, stream.getvalue())
        self.assertNotIn('vehicle_id', stream.getvalue())
        self.assertEqual(self.published, [])

    def test_capture_off_disconnect_logs_terminal_before_context_closes_once(self):
        import io
        import logging
        os.environ.pop('SOPHON_TOOL_DIAGNOSTICS_DIR')
        stream=io.StringIO(); logger=self.ns['logger']
        logger.handlers=[logging.StreamHandler(stream)]; logger.setLevel(logging.INFO)
        info=self.plan()
        plane=__import__('test_logging_boundaries').original_classes(
            'tag/plugin/sophon_realtime/duplex.py',['SophonDataPlane'],self.ns)['SophonDataPlane'](self.plugin,lambda *_:'')
        plane.close_session('native_session'); plane.close_session('native_session')
        rows=[json.loads(line) for line in stream.getvalue().splitlines()]
        terminals=[r for r in rows if r['event']=='tool_ownership' and r['phase']=='terminal']
        self.assertEqual(len(terminals),1)
        self.assertEqual(terminals[0]['reason'],'disconnected')
        self.assertTrue(info['_diag']._closed)

    def test_actual_release_and_drop_callbacks_capture_lifecycle(self):
        info=self.plan(); info.update(raw=RAW_CALL,spec=True,released=False)
        self.plugin._spec_rid['draft']='capture_request'
        self.plugin._announce(info)
        with self.buf.lock:
            self.assertTrue(self.plugin._release('draft'))
        self.plugin._drop('draft')
        cap=info['_tool_capture']
        self.finish(info,'dropped')
        decisions=[e for e in cap.document()['events'] if e['event']=='publication_decision']
        self.assertTrue(any(e.get('phase')=='release' and e['speculative_release']=='released' for e in decisions))
        self.assertTrue(any(e.get('phase')=='drop' and e['speculative_release']=='dropped' for e in decisions))

    def test_private_new_files_or_fail_closed_on_non_posix(self):
        info = self.plan(); info['raw'] = RAW_CALL
        self.finish(info)
        cap = info['_tool_capture']
        if os.name != 'posix':
            self.assertEqual(cap.persistence_status, 'failed')
            self.assertFalse(self.root.exists())
        else:
            self.assertEqual(cap.persistence_status, 'written')
            self.assertEqual(stat.S_IMODE(self.root.stat().st_mode), 0o700)
            for path in self.root.iterdir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.assertEqual(path.stat().st_uid, os.getuid())
            saved = json.loads((self.root/'request-01.json').read_bytes())
            self.assertEqual((self.root/'request-01.raw.txt').read_bytes(), RAW_CALL.encode())
            self.assertEqual(saved['raw_sha256'], hashlib.sha256(RAW_CALL.encode()).hexdigest())

    def test_existing_directory_symlink_and_write_failure_never_change_product(self):
        self.root.mkdir()
        (self.root/'unrelated').write_text('untouched', encoding="utf-8")
        info = self.plan(); info['raw'] = RAW_CALL
        self.plugin._announce(info)
        self.finish(info)
        self.assertEqual(info['_tool_capture'].persistence_status, 'failed')
        self.assertEqual((self.root/'unrelated').read_text(encoding="utf-8"), 'untouched')
        self.assertEqual(len(self.published), 1)
        if os.name == 'posix':
            link = Path(self.tmp.name)/'linked'; link.symlink_to(self.root, target_is_directory=True)
            run = DIAG.CaptureRun(str(link/'new'))
            with self.assertRaises(OSError): run._write(1, b'private', b'{}')
            run.close(); self.assertFalse((self.root/'new').exists())

    def test_capture_failure_and_disconnect_are_nonfunctional(self):
        info = self.plan(); info['raw'] = RAW_CALL
        cap = info['_tool_capture']
        with patch.object(cap, '_event', side_effect=ValueError('private')):
            self.plugin._announce(info)
        self.assertEqual(len(self.published), 1)
        plane = __import__('test_logging_boundaries').original_classes(
            'tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], self.ns)['SophonDataPlane'](self.plugin, lambda *_:'')
        plane.close_session('native_session')
        self.plugin._tool_capture_run.wait(timeout=5)
        self.assertEqual(cap.document()['status'], 'disconnected')
        self.assertIn('observer_failure', cap.document()['limitations'])



    def test_unbound_request_valid_latch_is_captured_and_never_published(self):
        payload = self.buf._payload('reply'); payload['input_item_id'] = None
        info = self.plan(payload=payload); info['raw'] = RAW_CALL
        self.plugin._finish_reply('capture_request', completed=True)
        doc = self.finish(info)
        self.assertIsNone(info['input_item_id'])
        self.assertTrue(info['input_suppressed'])
        self.assertEqual(self.published, [])
        self.assertTrue(any(e.get('pre_filter_count') == 1 and e.get('post_filter_count') == 0 for e in doc['events']))

    def test_actual_nonempty_cache_and_publication_keep_uuid_identity(self):
        info = self.plan(); info['raw'] = RAW_CALL
        with patch.object(TOOLS.uuid, 'uuid4', return_value=SimpleNamespace(hex='b'*32)) as uuid:
            self.plugin._announce(info)
            self.plugin._announce(info)
            self.plugin._finish_reply('capture_request', completed=True)
        doc = self.finish(info)
        self.assertEqual(uuid.call_count, 1)
        self.assertEqual(len(self.published), 1)
        cached = [e for e in doc['events'] if e['event'] == 'cached_calls'][0]
        self.assertEqual(cached['calls'], info['calls'])
        self.assertEqual(cached['calls'][0]['id'], self.published[0][1]['call_id'])
        self.assertTrue(any(e.get('reason') == 'bridge_push_returned' for e in doc['events']))
        self.assertEqual([e for e in doc['events'] if e['event'] == 'calls_selection'][-1]['source'], 'announced_cache')

    def test_superseded_and_held_requests_keep_explicit_terminal_status(self):
        info = self.plan(); info.update(raw=RAW_CALL, spec=True, released=False)
        self.plugin._announce(info)
        self.assertNotIn('calls', info)
        self.plan(request_id='new_request')
        self.assertEqual(info['_tool_capture'].status, 'superseded_unreleased')
        self.assertTrue(info['input_superseded'])
        self.assertEqual(self.published, [])
        current = self.plugin._reqs['new_request']; self.finish(current, 'disconnected')

    def test_request_artifacts_freeze_schema_and_terminal_raw_once(self):
        info = self.plan(); cap = info['_tool_capture']
        info['raw'] = 'before'; self.finish(info)
        cap.stage0({'raw':'after'}, 'after', 'late_stage0', True)
        cap.finish({'raw':'later'}, 'interrupted')
        self.assertEqual(cap.raw, b'before')
        self.assertEqual(cap.status, 'completed')
        self.assertEqual(len(self.plugin._tool_capture_run.futures), 2)  # request + footer

    def test_payloads_stay_out_of_stdout_stderr_and_failed_persistence(self):
        import contextlib
        import io
        info = self.plan(); info['raw'] = RAW_CALL
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with patch.object(self.plugin._tool_capture_run, '_write', side_effect=OSError('PRIVATE_PAYLOAD')):
                self.plugin._announce(info)
                self.finish(info)
        self.assertEqual(out.getvalue(), '')
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(len(self.published), 1)
        self.assertEqual(info['_tool_capture'].persistence_status, 'failed')
        self.assertNotIn('PRIVATE_PAYLOAD', json.dumps(info['_tool_capture'].document()))

    def test_original_product_finish_error_propagates_without_payload_dump(self):
        info = self.plan(); info['raw'] = RAW_CALL
        with patch.object(self.plugin, '_finish_reply_inner', side_effect=RuntimeError('synthetic')):
            with self.assertRaisesRegex(RuntimeError, '^synthetic$'):
                self.plugin._finish_reply('capture_request', completed=True)
        self.plugin._tool_capture_run.close(); self.plugin._tool_capture_run.wait(timeout=5)
        self.assertEqual(info['_tool_capture'].status, 'finish_failed')

    def test_real_posix_run_footer_or_windows_closed_failure(self):
        for n in range(65):
            info = self.plan(request_id='limited_'+str(n))
            if '_tool_capture' in info: info['_tool_capture'].finish(info, 'interrupted')
        run = self.plugin._tool_capture_run; run.close(); run.wait(timeout=5)
        self.assertEqual(run.requests_rejected, 1)
        if os.name == 'posix':
            footer = json.loads((self.root/'capture-status.json').read_bytes())
            self.assertTrue(footer['request_limit_reached'])
            self.assertEqual(footer['requests_admitted'], 64)
            self.assertEqual(footer['requests_finished'], 64)
            self.assertEqual(footer['requests_written'], 64)
            self.assertLessEqual(sum(p.stat().st_size for p in self.root.iterdir()), 6*1024*1024)
        else:
            self.assertFalse(self.root.exists())


    def test_no_schema_mock_and_startup_check_cannot_consume_capture_budget(self):
        info = self.plan(runtime={'lang':'en', 'tool_mode':'client'})
        self.assertNotIn('_tool_capture', info)
        info = self.plan(request_id='mock', runtime={'lang':'en', 'tool_mode':'mock', 'tools':SCHEMA})
        self.assertNotIn('_tool_capture', info)
        check = dict(kind='check', buf=self.buf, input_item_id='input_A')
        self.buf.tool_mode = 'client'
        DIAG.start_capture(self.plugin, check, {'tools':SCHEMA}, 'warmup', None)
        self.assertNotIn('_tool_capture', check)
        forced_say = dict(kind='reply', say='SYNTHETIC_FORCED', buf=self.buf, input_item_id=None)
        DIAG.start_capture(self.plugin, forced_say, {'tools':SCHEMA}, 'forced_say', None)
        self.assertNotIn('_tool_capture', forced_say)
        self.assertFalse(hasattr(self.plugin, '_tool_capture_run'))
        self.assertFalse(self.root.exists())

    def test_enabling_capture_does_not_retroactively_capture_old_request(self):
        os.environ.pop('SOPHON_TOOL_DIAGNOSTICS_DIR')
        old = self.plan(); old['raw'] = 'OLD_PRIVATE_TEXT'
        os.environ['SOPHON_TOOL_DIAGNOSTICS_DIR'] = str(self.root)
        new = self.plan(request_id='new')
        self.assertNotIn('_tool_capture', old)
        doc = self.finish(new, 'disconnected')
        self.assertNotIn('OLD_PRIVATE_TEXT', json.dumps(doc))
        self.assertEqual(len(self.plugin._tool_capture_run.requests), 1)

    def test_negotiated_speech_projection_uses_same_private_snapshot_boundary(self):
        info = self.plan()
        self.buf.speech_control = dict(generation=0, owner=None, request_id=None)
        info.update(speech_generation=0, speech_owner=None)
        self.ns['NATIVE_SPEECH_CONTROL_V1'] = True
        plane = __import__('test_logging_boundaries').original_classes(
            'tag/plugin/sophon_realtime/duplex.py', ['SophonDataPlane'], self.ns)['SophonDataPlane'](self.plugin, lambda *_:'')
        raw = 'SYNTHETIC_CAPTION '+RAW_CALL
        output = SimpleNamespace(request_id='capture_request', stage_id=0, finished=True,
            outputs=[SimpleNamespace(text=raw)], multimodal_output={})
        events = list(plane.project({'data_plane_outputs':[output]}))
        self.assertEqual(events[0]['text'], 'SYNTHETIC_CAPTION ')
        self.assertEqual(len(self.published), 1)
        doc = self.finish(info)
        self.assertEqual(info['_tool_capture'].raw, raw.encode())
        self.assertTrue(any(e['event'] == 'caption_projection' for e in doc['events']))


    def test_failed_footer_submission_still_shuts_down_owned_writer(self):
        info = self.plan(); cap = info['_tool_capture']
        cap.finish(info, 'completed')
        run = self.plugin._tool_capture_run
        with patch.object(run.executor, 'submit', side_effect=RuntimeError('synthetic')):
            run.close()
        run.wait(timeout=5)
        self.assertTrue(run.closed)
        self.assertTrue(run.failed)
        self.assertIn('writer_close_failure', cap.limitations)
        self.assertTrue(run.executor._shutdown)


class CaptureBudgetR5Tests(unittest.TestCase):
    def inventory(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return DIAG.CaptureInventory(str(Path(tmp.name) / 'capture'))

    def admit(self, inventory, session='session'):
        return inventory.admit(self, inventory.directory, 'request',
            SimpleNamespace(session_id=session, epoch=0, turn_id=1), SCHEMA)

    def test_r5_request64_then65_without_new_run_or_reset(self):
        inventory = self.inventory()
        for index in range(64):
            cap, rejection = self.admit(inventory)
            self.assertIsNone(rejection, index)
            self.assertEqual(cap.index, index + 1)
            self.assertEqual(cap.document()['request_limit'], 64)
        cap, rejection = self.admit(inventory)
        self.assertIsNone(cap)
        self.assertEqual(rejection, 'process_request_limit')
        self.assertEqual((inventory.requests_admitted, len(inventory.runs)), (64, 1))
        inventory.runs[0].closed = True
        self.assertEqual(self.admit(inventory, 'fresh')[1], 'process_request_limit')
        self.assertEqual(inventory.requests_admitted, 64)

    def test_r5_run24_then25_independent_of_request64(self):
        inventory = self.inventory()
        for index in range(24):
            cap, rejection = self.admit(inventory, 'session_' + str(index))
            self.assertIsNone(rejection)
            self.assertEqual(cap.run.run_index, index + 1)
        self.assertEqual(self.admit(inventory, 'session_25')[1], 'process_run_limit')
        self.assertIsNotNone(self.admit(inventory, 'session_23')[0])
        self.assertEqual((inventory.requests_admitted, len(inventory.runs)), (25, 24))

    def test_r5_declared_payload_and_unchanged_lanes(self):
        self.assertEqual((DIAG.MAX_REQUESTS, DIAG.MAX_RUNS), (64, 24))
        self.assertEqual((DIAG.RAW_BYTES, DIAG.METADATA_BYTES, DIAG.FOOTER_BYTES), (65536, 20480, 1024))
        payload = DIAG.MAX_REQUESTS * (DIAG.RAW_BYTES + DIAG.METADATA_BYTES) + DIAG.MAX_RUNS * DIAG.FOOTER_BYTES
        self.assertEqual(payload, 5529600)
        self.assertLess(payload, 6 * 1024 * 1024)
        self.assertEqual(DIAG.MAX_EVENTS, 128)
        self.assertEqual(DIAG.LANES, {'snapshot': (2400, 32), 'critical': (9200, 92),
                                   'selection': (650, 2), 'terminal': (1800, 1)})


if __name__ == '__main__': unittest.main()
