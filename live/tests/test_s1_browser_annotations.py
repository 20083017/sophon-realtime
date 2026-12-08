"""Approved energy estimates through real manifest/WAV loaders, without transport."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from live import s1_browser_direct as direct
from live import s1_browser_latency as latency
from live import s1_browser_scenario as scenario
from live import s1_browser_smoke as tool
from live.tests import test_s1_browser_latency as latency_tests


class ApprovedAnnotationTests(unittest.TestCase):
    def setUp(self):
        self.manifest = tool.parse_json(tool.bounded_file(
            tool.ROOT / 'cases/s1b-tool-flow-v1/manifest.json', 16384))

    def test_reviewed_estimates_are_explicit_not_linguistic_ground_truth(self):
        self.assertIs(scenario.validate_manifest(self.manifest), self.manifest)
        provenance = self.manifest['speech_end_annotation_provenance']
        self.assertEqual(provenance['annotation_kind'], 'user_approved_energy_estimate_v1')
        self.assertEqual(provenance['review_status'], 'user_reviewed_energy_proposals')
        self.assertIs(provenance['linguistic_ground_truth'], False)
        self.assertEqual((provenance['window_samples'], provenance['guard_samples'],
                          provenance['threshold_dbfs']), (120, 120, -60))
        self.assertEqual(provenance['endpoint_convention'], 'half_open_exclusive')
        self.assertEqual(provenance['sample_domain'], 'fixture_source_pcm16le')
        self.assertEqual([e['speech_end_sample'] for e in self.manifest['turns']],
                         [14760, 135840, 78480])
        self.assertEqual([e['speech_end_sensitivity_samples'] for e in self.manifest['turns']],
                         [[13800, 14760], [135360, 135960], [77760, 78720]])

    def test_malformed_or_out_of_bounds_annotations_reject(self):
        for value in (None, True, False, -1, 32749, 14760.0, '14760'):
            with self.subTest(value=value):
                manifest = deepcopy(self.manifest)
                manifest['turns'][0]['speech_end_sample'] = value
                with self.assertRaises(tool.SmokeError) as caught:
                    scenario.validate_manifest(manifest)
                self.assertEqual((caught.exception.code, caught.exception.exit_code),
                                 ('scenario_annotation_invalid', 5))

    def test_rate_mismatch_and_noninteger_rate_reject(self):
        for value in (16000, 24000.0, True, None):
            with self.subTest(value=value):
                manifest = deepcopy(self.manifest)
                manifest['turns'][0]['sample_rate_hz'] = value
                with self.assertRaises(tool.SmokeError):
                    scenario.validate_manifest(manifest)

    def test_missing_or_malformed_provenance_and_sensitivity_reject(self):
        for value in (None, {}, {'annotation_kind': 'linguistic_ground_truth'}):
            manifest = deepcopy(self.manifest)
            manifest['speech_end_annotation_provenance'] = value
            with self.subTest(provenance=value), self.assertRaises(tool.SmokeError):
                scenario.validate_manifest(manifest)
        for value in ([False, 14760], [-1, 14760], [14761, 32748], [13800, 32749],
                      [14760, 13800], [13800], '13800-14760'):
            manifest = deepcopy(self.manifest)
            manifest['turns'][0]['speech_end_sensitivity_samples'] = value
            with self.subTest(sensitivity=value), self.assertRaises(tool.SmokeError):
                scenario.validate_manifest(manifest)

    def test_malformed_manifest_rejects_without_key_or_index_errors(self):
        for value in (None, [], {}, dict(self.manifest, turns=[]),
                      dict(self.manifest, turns=[{}] * 4)):
            with self.subTest(value=type(value).__name__), self.assertRaises(tool.SmokeError):
                scenario.validate_manifest(value)

    def test_half_open_endpoint_allows_zero_and_eof_when_explicit(self):
        for value in (0, 32748):
            manifest = deepcopy(self.manifest)
            manifest['turns'][0].update(speech_end_sample=value,
                speech_end_sensitivity_samples=[0, 32748])
            self.assertIs(scenario.validate_manifest(manifest), manifest)

    def test_direct_metadata_binds_each_actual_pinned_clip(self):
        seq = direct.DirectSequence()
        for turn, audio in enumerate(scenario.load_scenario(tool.ROOT), 1):
            seq.turn = turn
            metadata = seq.source_metadata(audio)
            self.assertEqual(metadata, dict(scenario_turn=turn,
                fixture_id='fixture_' + audio.info['sha256'][:32],
                speech_end_sample=(14760, 135840, 78480)[turn-1],
                annotation_kind='user_approved_energy_estimate_v1'))
            self.assertLess(metadata['speech_end_sample'], len(audio.pcm)//2)
            self.assertEqual(seq.source_specs[turn]['speech_end_sample'], metadata['speech_end_sample'])

    def test_wrong_turn_rate_hash_or_pcm_reject_before_source_state_changes(self):
        audio = scenario.load_scenario(tool.ROOT)[0]
        variants = [replace(audio, info=dict(audio.info, sample_rate=16000)),
                    replace(audio, info=dict(audio.info, sha256='0'*64)),
                    replace(audio, info=dict(audio.info, pcm_sha256='0'*64)),
                    replace(audio, pcm=audio.pcm[:-1] + bytes([audio.pcm[-1] ^ 1])),
                    replace(audio, pcm=audio.pcm[:-2]),
                    scenario.load_scenario(tool.ROOT)[1]]
        for wrong in variants:
            seq = direct.DirectSequence(); seq.turn = 1
            with self.subTest(info=wrong.info['sha256'][:8]), self.assertRaises(tool.SmokeError):
                seq.source_metadata(wrong)
            self.assertEqual(seq.source_specs, {})
        for turn in (0, 4, True):
            seq = direct.DirectSequence(); seq.turn = turn
            with self.subTest(turn=turn), self.assertRaises(tool.SmokeError):
                seq.source_metadata(audio)
            self.assertEqual(seq.source_specs, {})

    def fixture_trace(self):
        events, owners, finals = latency_tests.FullReportTests().fixture_events()
        seq = direct.DirectSequence()
        for turn, audio in enumerate(scenario.load_scenario(tool.ROOT), 1):
            seq.turn = turn
            meta = seq.source_metadata(audio)
            for row in events:
                if row.get('scenario_turn') != turn:
                    continue
                row.update(meta, sample_end=len(audio.pcm)//2)
                row['scheduled_source_end_frame'] = row['scheduled_source_start_frame'] + len(audio.pcm)
                row['annotated_speech_end_frame'] = row['scheduled_source_start_frame'] + meta['speech_end_sample']*2
                if row['event'] == 'fixture_source_completed':
                    row.update(consumed_samples=len(audio.pcm)//2,
                        render_frame=row['scheduled_source_end_frame']+128,
                        render_clock_ms=round((row['scheduled_source_end_frame']+128)/48, 3))
        return seq, events, owners, finals

    def test_direct_markers_reach_real_same_clock_consumer(self):
        seq, events, owners, finals = self.fixture_trace()
        seq.observe_latency(events)
        self.assertFalse(getattr(seq, 'latency_invalid', False))
        report = latency.build_report(seq.latency_events, owners, finals,
                                      session_id='session_1', source_specs=seq.source_specs)
        self.assertEqual(report['measurement_status'], 'complete', report)
        self.assertEqual(report['budget_status'], 'unconfigured')
        self.assertEqual(report['turns'][1]['first_any_audio']['source_speech_end_to_first_render_ms'], -4160.0)
        self.assertEqual(report['turns'][1]['first_final_audio']['source_speech_end_to_first_render_ms'], -3660.0)

    def test_direct_source_observations_cannot_claim_another_annotation(self):
        for field, value in (('speech_end_sample', 12000), ('annotation_kind', 'linguistic_truth'),
                             ('fixture_id', 'another_fixture'), ('sample_rate_hz', 16000),
                             ('sample_end', 24000)):
            seq, events, _, _ = self.fixture_trace()
            events[0][field] = value
            if field == 'speech_end_sample':
                events[0]['annotated_speech_end_frame'] = events[0]['scheduled_source_start_frame'] + value*2
            seq.observe_latency(events[:1])
            with self.subTest(field=field):
                self.assertTrue(seq.latency_invalid)
                self.assertEqual(seq.latency_events, [])

    def test_historical_unannotated_markers_stay_unavailable(self):
        seq, events, owners, finals = self.fixture_trace()
        for row in events:
            if row['event'] in latency.SOURCE_EVENTS:
                row.update(speech_end_sample=None, annotation_kind=None, annotated_speech_end_frame=None)
        report = self.recorded_report(events, owners, finals)
        self.assertEqual(report['measurement_status'], 'incomplete')
        self.assertIsNone(report['turns'][0]['first_final_audio']['source_speech_end_to_first_render_ms'])
        self.assertFalse(hasattr(scenario.Sequence(), 'source_metadata'))

    def recorded_report(self, events, owners, finals):
        rows = []
        for turn, audio in enumerate(scenario.load_scenario(tool.ROOT), 1):
            rows.append(dict(event='input_sent', scenario_turn=turn,
                fixture_sha256=audio.info['sha256'], sample_end=len(audio.pcm)//2, sample_rate_hz=24000))
        rows.extend(dict(event='response_done', scenario_turn=turn, response_id=rid)
                    for rid, turn in owners.items())
        rows.extend(dict(event='reply_render_drained', scenario_turn=turn, response_id=rid)
                    for turn, rid in finals.items())
        base = tool.checked_path(Path(os.environ['LOCALAPPDATA']))
        with tempfile.TemporaryDirectory(prefix='recorded-annotation-', dir=base) as directory:
            path = Path(directory)
            (path/'latency-events.jsonl').write_text(
                ''.join(json.dumps(row)+chr(10) for row in events), encoding='utf-8')
            before = (path/'latency-events.jsonl').read_bytes()
            report = latency.recorded_report(path, rows, 'session_1')
            self.assertEqual((path/'latency-events.jsonl').read_bytes(), before)
            return report

    def test_recorded_estimate_markers_recompute_without_changing_schema(self):
        _, events, owners, finals = self.fixture_trace()
        report = self.recorded_report(events, owners, finals)
        self.assertEqual(report['measurement_status'], 'complete', report)
        self.assertEqual(report['budget_status'], 'unconfigured')


class ManifestFilesystemTests(unittest.TestCase):
    def setUp(self):
        base = tool.checked_path(Path(os.environ['LOCALAPPDATA']))
        self.temp = tempfile.TemporaryDirectory(prefix='annotation-', dir=base)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / 'cases/s1b-tool-flow-v1'
        shutil.copytree(tool.ROOT / 'cases/s1b-tool-flow-v1', self.folder)

    def test_real_loader_succeeds_twice_without_mutation(self):
        before = {p.name: p.read_bytes() for p in self.folder.iterdir() if p.is_file()}
        for _ in range(2):
            self.assertEqual(len(scenario.load_scenario(self.root)), 3)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir() if p.is_file()})

    def test_manifest_hash_mismatch_rejects(self):
        path = self.folder / 'manifest.json'
        path.write_bytes(path.read_bytes() + b'\n')
        with self.assertRaises(tool.SmokeError) as caught:
            scenario.load_scenario(self.root)
        self.assertEqual(caught.exception.code, 'scenario_manifest_pin_invalid')

    def test_actual_wav_hash_and_header_rate_mismatches_reject(self):
        path = self.folder / 'turn1.wav'
        original = path.read_bytes()
        changed_pcm = bytearray(original); changed_pcm[-1] ^= 1
        changed_rate = bytearray(original)
        changed_rate[24:28] = (16000).to_bytes(4, 'little')
        changed_rate[28:32] = (32000).to_bytes(4, 'little')
        for raw in (changed_pcm, changed_rate):
            path.write_bytes(raw)
            with self.subTest(rate_changed=raw is changed_rate), self.assertRaises(tool.SmokeError) as caught:
                scenario.load_scenario(self.root)
            self.assertEqual(caught.exception.code, 'scenario_fixture_pin_invalid')

    def test_malformed_pinned_json_uses_payload_free_rejection(self):
        path = self.folder / 'manifest.json'
        for value in ([], {}, {'turns': [{}]*4}):
            raw = json.dumps(value).encode('utf-8'); path.write_bytes(raw)
            with patch.object(scenario, 'MANIFEST_SHA256', hashlib.sha256(raw).hexdigest()):
                with self.assertRaises(tool.SmokeError) as caught:
                    scenario.load_scenario(self.root)
                self.assertEqual(caught.exception.code, 'scenario_manifest_invalid')

    def test_manifest_cannot_select_traversal_or_an_unpinned_file(self):
        path = self.folder / 'manifest.json'
        value = json.loads(path.read_bytes()); value['turns'][0]['file'] = '../turn1.wav'
        raw = json.dumps(value).encode('utf-8'); path.write_bytes(raw)
        with patch.object(scenario, 'MANIFEST_SHA256', hashlib.sha256(raw).hexdigest()):
            with self.assertRaises(tool.SmokeError) as caught:
                scenario.load_scenario(self.root)
            self.assertEqual(caught.exception.code, 'scenario_manifest_invalid')

    def test_linked_fixture_tree_is_rejected_before_file_reads(self):
        outside = self.root / 'outside_cases'
        (self.root / 'cases').rename(outside)
        link = self.root / 'cases'
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(tool.SmokeError) as caught:
            scenario.load_scenario(self.root)
        self.assertEqual(caught.exception.code, 'linked_path_refused')
