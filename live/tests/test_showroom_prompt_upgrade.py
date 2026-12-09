"""Opt-in showroom composition only; no network, model or product execution."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'realtime_probe.py'
spec = importlib.util.spec_from_file_location('showroom_upgrade_probe_test', SOURCE)
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


def invoke(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        status = probe.main(list(args))
    return status, out.getvalue(), err.getvalue()


class CandidateComposition(unittest.TestCase):
    def test_historical_fixture_and_twelve_audio_bindings_unchanged(self):
        path = SOURCE.with_name('fixtures') / 'showroom_v13.json'
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                         '4a40406ebdc6b02cfd6692923855f63aee3bae4e22087ab8add0b724f294da7d')
        pack = probe.fixture_pack()
        self.assertEqual(len(pack['cases']), 12)
        self.assertEqual(len(pack['measurements']['audio_bindings']), 12)
        self.assertEqual(pack['measurements']['status'], 'UNMEASURED')

    def test_pack_has_closed_inactive_examples(self):
        pack = probe.candidate_pack()
        self.assertEqual(pack['schema'], 'sophon-showroom-prompt-upgrade-v1')
        self.assertIs(pack['fictional'], True)
        self.assertEqual(pack['candidates']['C2'], {'status': 'INACTIVE', 'examples': []})
        self.assertEqual(set(pack['route_instructions']), {'fixture', 's1b-direct'})

    def test_c0_fixture_exact_case_appropriate_historical_updates(self):
        pack = probe.fixture_pack()
        for case in [None, *pack['cases']]:
            case_id = case['id'] if case else None
            baseline = 'P2' if case is None or case['scene'] == 'fixture-scene-1' else 'P1'
            with self.subTest(case=case_id):
                preview = probe.candidate_preview('C0', case_id=case_id)
                expected = probe.session_update(baseline, case_id=case_id)
                self.assertEqual(json.dumps(preview['update'], ensure_ascii=False),
                                 json.dumps(expected, ensure_ascii=False))
                self.assertEqual(preview['control_source'], baseline)
                self.assertEqual(preview['network_sessions'], 0)

    def test_c1_fixture_replaces_only_showroom_preserving_case_scene(self):
        pack, candidate = probe.fixture_pack(), probe.candidate_pack()
        for case in [None, *pack['cases']]:
            case_id = case['id'] if case else None
            with self.subTest(case=case_id):
                c0 = probe.candidate_preview('C0', case_id=case_id)
                c1 = probe.candidate_preview('C1', case_id=case_id)
                a, b = copy.deepcopy(c0['update']), copy.deepcopy(c1['update'])
                a['session'].pop('instructions'); b['session'].pop('instructions')
                self.assertEqual(a, b)
                instructions = '\n'.join([pack['prompt_baseline']['instructions'],
                    candidate['common_instructions'], candidate['route_instructions']['fixture']])
                if case is None or case['scene'] == 'fixture-scene-1':
                    instructions += '\n' + pack['scene_instructions']
                self.assertEqual(c1['update']['session']['instructions'], instructions)
                for key in ('common_native_default_sha256', 'native_tool_rule_source_sha256',
                            'tools_sha256', 'scene_sha256'):
                    self.assertEqual(c0['layer_hashes'][key], c1['layer_hashes'][key])
                self.assertNotEqual(c0['layer_hashes']['showroom_sha256'],
                                    c1['layer_hashes']['showroom_sha256'])

    def test_direct_control_uses_source_policy_and_exact_flat_tools(self):
        from live.sophon_live.s1_core import ScriptCore
        from live.sophon_live.s1_policy import direct_tools
        from live.sophon_live.s1_routes import RouteSession
        session_id = 'operator-preview'
        source = RouteSession('s1_b', session_id, s1b_direct_readonly=True)
        control = probe.candidate_preview('C0', route='s1b-direct', preview_session_id=session_id)
        candidate = probe.candidate_preview('C1', route='s1b-direct', preview_session_id=session_id)
        base = probe.fixture_pack()['prompt_baseline']['instructions']
        self.assertEqual(control['update']['session']['instructions'], base + '\n' + source.instructions)
        snapshot = json.dumps(ScriptCore(session_id, direct_readonly=True).model_context(),
                              ensure_ascii=False, sort_keys=True)
        for preview in (control, candidate):
            self.assertEqual(preview['update']['session']['tools'], direct_tools())
            self.assertTrue(preview['update']['session']['instructions'].endswith(snapshot))
            self.assertNotIn('mario_request', preview['update']['session']['instructions'])
            self.assertEqual(preview['preview_identity_binding'], 'OPERATOR_SUPPLIED_SNAPSHOT_ONLY')
            self.assertNotIn('function', preview['update']['session']['tools'][0])
        for key in ('common_native_default_sha256', 'tools_sha256', 'scene_sha256'):
            self.assertEqual(control['layer_hashes'][key], candidate['layer_hashes'][key])
        self.assertNotEqual(control['layer_hashes']['tools_sha256'],
                            probe.candidate_preview('C0')['layer_hashes']['tools_sha256'])
        instructions = candidate['update']['session']['instructions']
        for fragment in ('Script_1', 'Script_4', 'vehicle_query', 'DEMO_CAR', 'invalid_skill_result',
                         'context.revision', 'outcome_unknown', '不自动重试', '四个汉字'):
            self.assertIn(fragment, instructions)

    def test_hashes_and_size_are_real_not_token_or_effective_prompt_claims(self):
        preview = probe.candidate_preview('C1')
        instructions = preview['update']['session']['instructions']
        self.assertEqual(preview['layer_hashes']['instructions_sha256'], probe.digest(instructions))
        self.assertEqual(preview['instruction_utf8_bytes'], len(instructions.encode('utf-8')))
        self.assertEqual(preview['instruction_chars'], len(instructions))
        self.assertIsNone(preview['token_count'])
        self.assertEqual(preview['runtime_effective_instructions'], 'UNVERIFIED')
        tools_json = json.dumps(preview['update']['session']['tools'], ensure_ascii=False,
                                sort_keys=True, separators=(',', ':'), allow_nan=False)
        self.assertEqual(preview['layer_hashes']['tools_sha256'], probe.digest(tools_json))
        detached = probe.candidate_preview('C1')
        detached['update']['session']['tools'][0]['parameters'].clear()
        self.assertEqual(probe.candidate_preview('C1')['update'], preview['update'])

    def test_rejects_inactive_unknown_routes_cases_and_unbound_direct_context(self):
        bad = [dict(candidate='C2'), dict(candidate='unknown'), dict(candidate='C1', route='s1_a'),
               dict(candidate='C1', route='s1b-direct'),
               dict(candidate='C1', route='s1b-direct', preview_session_id='bad/id'),
               dict(candidate='C1', route='s1b-direct', preview_session_id='x', case_id='greeting'),
               dict(candidate='C1', preview_session_id='x'), dict(candidate='C1', case_id='unknown'),
               dict(candidate=[]), dict(candidate='C1', route=[]), dict(candidate='C1', case_id=[])]
        for kwargs in bad:
            with self.subTest(kwargs=kwargs), self.assertRaises(probe.ProbeError):
                probe.candidate_preview(**kwargs)

    def test_pack_validation_real_parser_and_linked_paths(self):
        pack = probe.candidate_pack()
        invalid = [[], {}, dict(pack, schema='other'), dict(pack, fictional=1),
                   dict(pack, extra=True), dict(pack, common_instructions=''),
                   dict(pack, common_instructions=chr(0xd800)),
                   dict(pack, common_instructions='x' + chr(0)),
                   dict(pack, common_instructions='x' * 17000),
                   dict(pack, route_instructions={'fixture': 'x'}),
                   dict(pack, candidates={**pack['candidates'], 'C2': {'status': 'ACTIVE', 'examples': []}}),
                   dict(pack, candidates={**pack['candidates'], 'C2': {'status': 'INACTIVE', 'examples': ['x']}})]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'pack.json'
            for data in invalid:
                with self.subTest(data_type=type(data).__name__):
                    path.write_text(json.dumps(data, ensure_ascii=True), encoding='utf-8')
                    with self.assertRaises(probe.ProbeError):
                        probe.candidate_pack(path)
            for raw in ('{"schema":1,"schema":2}', '{"fictional":NaN}', 'not json', 'x' * 65537):
                path.write_text(raw, encoding='utf-8')
                with self.assertRaises((probe.ProbeError, probe.replay.ReplayError)):
                    probe.candidate_pack(path)
            path.write_text(json.dumps(pack), encoding='utf-8')
            self.assertEqual(probe.candidate_pack(path), pack)
            linked = Path(tmp) / 'linked.json'
            try:
                linked.symlink_to(path)
            except OSError:
                if sys.platform != 'win32':
                    self.skipTest('OS did not permit a local symlink.')
                # Windows junctions exercise the actual linked-parent escape
                # without requiring the file-symlink privilege.
                linked_dir = Path(tmp) / 'junction'
                target_dir = Path(tmp) / 'target'
                target_dir.mkdir()
                (target_dir / 'pack.json').write_text(json.dumps(pack), encoding='utf-8')
                result = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J',
                                         str(linked_dir), str(target_dir)],
                                        capture_output=True, check=False, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(linked_dir.is_junction())
                linked = linked_dir / 'pack.json'
            with self.assertRaises(probe.replay.ReplayError):
                probe.candidate_pack(linked)


class CandidateBoundaries(unittest.TestCase):
    def test_legacy_cli_defaults_and_variants_remain_historical(self):
        with tempfile.TemporaryDirectory() as tmp:
            for variant in (None, 'P0', 'P1', 'P2'):
                root = Path(tmp) / (variant or 'default')
                args = ['--out', str(root)]
                if variant:
                    args += ['--variant', variant]
                status, out, err = invoke(*args)
                self.assertEqual((status, err), (0, ''))
                data = json.loads((Path(out.strip()) / 'manifest.json').read_bytes())
                self.assertEqual(data, dict(schema=probe.SCHEMA, status='dry-run', input=None,
                    mode='fixture-preview', update=probe.session_update(variant or 'P1'),
                    case_id=None, network_sessions=0))
                self.assertFalse((root / 'budget.json').exists())

    def test_cli_preview_machine_readable_manifest_no_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            for candidate, route in (('C0', 'fixture'), ('C1', 'fixture'),
                                     ('C0', 's1b-direct'), ('C1', 's1b-direct')):
                root = Path(tmp) / (candidate + route)
                args = ['--out', str(root), '--candidate', candidate, '--candidate-route', route]
                if route == 's1b-direct':
                    args += ['--preview-session-id', 'operator-preview']
                status, out, err = invoke(*args)
                self.assertEqual((status, err), (0, ''))
                manifest_path = Path(out.strip()) / 'manifest.json'
                self.assertTrue(manifest_path.is_relative_to(root))
                data = json.loads(manifest_path.read_text(encoding='ascii'))
                self.assertEqual(data['mode'], 'candidate-preview')
                self.assertEqual(data['candidate'], candidate)
                self.assertEqual(data['route'], route)
                self.assertEqual(data['network_sessions'], 0)
                self.assertFalse((root / 'budget.json').exists())
                self.assertFalse((root / 'session.lock').exists())

    def test_cli_rejections_leave_all_outputs_and_existing_budget_untouched(self):
        bad_options = [ ['--connect'], ['--url', 'wss://example.invalid/v1/realtime'],
            ['--wav', 'not-read.wav'], ['--asr-only'], ['--black-box-fixture'],
            ['--server-receipt', 'not-read.json'], ['--proof-out', 'not-created'],
            ['--variant', 'P1'], ['--tail', '8'], ['--insecure-test-tls'], ['--nonsensitive-test'],
            ['--candidate-route', 's1b-direct'], ['--case-id', 'unknown'],
            ['--preview-session-id', 'unexpected'] ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'existing'
            root.mkdir()
            sentinel = root / 'budget.json'
            sentinel.write_bytes(b'unchanged-budget')
            for options in bad_options:
                with self.subTest(options=options):
                    status, out, err = invoke('--out', str(root), '--candidate', 'C1', *options)
                    self.assertEqual(status, 2)
                    self.assertEqual(out, '')
                    self.assertIn('Probe stopped:', err)
                    self.assertEqual(list(root.iterdir()), [sentinel])
                    self.assertEqual(sentinel.read_bytes(), b'unchanged-budget')
            for options in (['--candidate', 'C2'], ['--candidate-route', 'fixture'],
                            ['--preview-session-id', 'x'], ['--candidate', 'C1', '--connect']):
                target = Path(tmp) / 'absent'
                status, out, err = invoke('--out', str(target), *options)
                self.assertEqual(status, 2)
                self.assertEqual(out, '')
                self.assertTrue(err)
                self.assertFalse(target.exists())

    def test_run_probe_rejects_candidate_variants_before_url_and_any_writes(self):
        async def forbidden_transport(*args, **kwargs):
            self.fail('Candidate must not reach external transport')
        with tempfile.TemporaryDirectory() as tmp:
            for candidate in ('C0', 'C1', 'C2'):
                for mode in ({}, {'asr_only': True}, {'black_box_fixture': True}):
                    with self.subTest(candidate=candidate, mode=mode):
                        root = Path(tmp) / 'absent'
                        with self.assertRaisesRegex(probe.ProbeError, 'offline'):
                            asyncio.run(probe.run_probe(None, root, variant=candidate,
                                                        connector=forbidden_transport, **mode))
                        self.assertFalse(root.exists())

    def test_real_cli_preview_help_and_failure_streams(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'preview'
            common = [sys.executable, '-I', '-B', str(SOURCE)]
            result = subprocess.run(common + ['--help'], capture_output=True, check=False, timeout=15)
            self.assertEqual(result.returncode, 0)
            self.assertIn(b'--candidate', result.stdout)
            self.assertEqual(result.stderr, b'')
            result = subprocess.run(common + ['--out', str(root), '--candidate', 'C1'],
                                    capture_output=True, check=False, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, b'')
            manifest = json.loads((Path(result.stdout.decode().strip()) / 'manifest.json').read_bytes())
            self.assertEqual(manifest['candidate'], 'C1')
            target = Path(tmp) / 'denied'
            result = subprocess.run(common + ['--out', str(target), '--candidate', 'C1', '--connect'],
                                    capture_output=True, check=False, timeout=15)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b'')
            self.assertIn(b'offline', result.stderr)
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
