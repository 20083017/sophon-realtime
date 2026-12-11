"""Synthetic bytes/decoder doubles only; not evidence about private M4As."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    '_prepare_multiturn_test', Path(__file__).resolve().parents[1] / 'prepare_multiturn_audio.py')
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)


class AudioPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sophon-audio-unit-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.sources = self.root / 'synthetic-sources'
        self.sources.mkdir()
        self.artifacts = self.root / 'artifacts'
        self.artifacts.mkdir()
        self.out = self.artifacts / 'prepared'
        self.selection = self.root / 'selection.json'
        self.obj = dict(schema=m.SELECTION_SCHEMA, origin=m.ORIGIN, turns=[])
        for turn, role in m.TURNS:
            path = self.sources / (turn + '.m4a')
            raw = ('SYNTHETIC-DECODER-DOUBLE:' + turn).encode()
            path.write_bytes(raw)
            self.obj['turns'].append(dict(turn_id=turn, role=role,
                source_path=str(path), source_sha256=hashlib.sha256(raw).hexdigest()))
        self.save()

    def save(self):
        self.selection.write_text(json.dumps(self.obj), encoding='utf-8')

    @staticmethod
    def pcm(path):
        yield b'\x01\x00\xfe\xff' * 100
        yield b'\x00\x00' * 20

    def run_prepare(self, decoder=None, out=None):
        return m.prepare(self.selection, self.artifacts, out or self.out,
                         decoder=self.pcm if decoder is None else decoder)

    def test_manifest_matches_actual_pcm_and_sources_unchanged(self):
        before = {p: p.read_bytes() for p in self.sources.iterdir()}
        manifest = self.run_prepare()
        self.assertEqual(set(manifest), {'schema', 'origin', 'artifact_root', 'turns'})
        self.assertEqual(manifest['origin'], 'user-provided-private')
        self.assertEqual([(t['turn_id'], t['role']) for t in manifest['turns']], list(m.TURNS))
        for turn in manifest['turns']:
            path = Path(turn['wav'])
            self.assertTrue(path.is_relative_to(self.artifacts))
            audio = m.replay.load_wav(path)
            self.assertEqual(turn['audio'], audio.info)
            self.assertEqual(audio.pcm, b''.join(self.pcm(None)))
            self.assertEqual(audio.info['samples'], 220)
            self.assertEqual(audio.info['sample_rate'], 24000)
            self.assertEqual(audio.info['sample_width'], 2)
            self.assertEqual(audio.info['channels'], 1)
            source = self.sources / turn['source']['name']
            self.assertEqual(turn['source']['sha256'], hashlib.sha256(before[source]).hexdigest())
            self.assertEqual(turn['source']['file_bytes'], len(before[source]))
        self.assertEqual(before, {p: p.read_bytes() for p in self.sources.iterdir()})
        self.assertEqual(json.loads((self.out / 'audio-manifest.json').read_text(encoding="utf-8")), manifest)
        self.assertFalse(list(self.out.glob('*.partial.wav')))

    def test_bad_source_hash_rejected_before_output_creation(self):
        self.obj['turns'][1]['source_sha256'] = '0' * 64
        self.save()
        with self.assertRaisesRegex(m.PreparationError, 'source-hash-mismatch'):
            self.run_prepare()
        self.assertFalse(self.out.exists())

    def test_source_change_during_decode_has_no_complete_manifest(self):
        def decoder(path):
            path.write_bytes(b'SYNTHETIC-CHANGED-BY-TEST')
            yield b'\x00\x00'
        with self.assertRaisesRegex(m.PreparationError, 'source-changed'):
            self.run_prepare(decoder)
        self.assertFalse((self.out / 'audio-manifest.json').exists())
        self.assertEqual(json.loads((self.out / 'failure.json').read_text(encoding="utf-8"))['error'],
                         'selected-source-changed')

    def test_earlier_source_rechecked_after_second_decode(self):
        first = Path(self.obj['turns'][0]['source_path'])
        def decoder(path):
            if path.name == 'get_car.m4a':
                first.write_bytes(b'SYNTHETIC-CHANGED-AFTER-FIRST-CONVERSION')
            yield b'\x00\x00'
        with self.assertRaisesRegex(m.PreparationError, 'source-changed'):
            self.run_prepare(decoder)
        self.assertFalse((self.out / 'audio-manifest.json').exists())

    def test_duration_bound_and_empty_odd_or_nonbyte_pcm(self):
        for name, chunks, message in (
            ('long', [b'\x00\x00' * (m.MAX_PCM_BYTES // 2 + 1)], 'over-15s'),
            ('empty', [], 'audio-empty'), ('odd', [b'\x00'], 'invalid-decoded-pcm'),
            ('nonbytes', [bytearray(2)], 'invalid-decoded-pcm')):
            with self.subTest(name=name):
                out = self.artifacts / name
                with self.assertRaisesRegex(m.PreparationError, message):
                    self.run_prepare(lambda path: iter(chunks), out)
                self.assertFalse((out / 'audio-manifest.json').exists())

    def test_existing_output_is_never_reused_or_overwritten(self):
        self.run_prepare()
        original = (self.out / 'audio-manifest.json').read_bytes()
        with self.assertRaisesRegex(m.PreparationError, 'already-exists'):
            self.run_prepare()
        self.assertEqual((self.out / 'audio-manifest.json').read_bytes(), original)
        other = self.run_prepare(out=self.artifacts / 'second')
        self.assertEqual(other['turns'][0]['audio']['pcm_sha256'],
                         json.loads(original)['turns'][0]['audio']['pcm_sha256'])

    def test_output_escape_and_root_rejected(self):
        for out in (self.root / 'escape', self.artifacts, self.artifacts / '..' / 'escape'):
            with self.subTest(path=out), self.assertRaises(m.PreparationError):
                self.run_prepare(out=out)
        self.assertFalse((self.root / 'escape').exists())

    def test_duplicate_oversize_invalid_json_rejected(self):
        for raw in ('{"schema":"a","schema":"b"}', ' ' * 65537,
                    '{', '{"x":NaN}', '[]'):
            with self.subTest(raw_type=raw[:20]):
                self.selection.write_text(raw, encoding='utf-8')
                with self.assertRaises(m.PreparationError):
                    self.run_prepare()
                self.assertFalse(self.out.exists())

    def test_wrong_origin_order_roles_extra_fields_and_hashes(self):
        original = json.dumps(self.obj)
        for mutation in (
            lambda o: o.update(origin='fictional'),
            lambda o: o['turns'].reverse(),
            lambda o: o['turns'][0].update(role='vehicle-query'),
            lambda o: o.update(nonsensitive_test=True),
            lambda o: o['turns'][0].update(source_sha256='A' * 64),
            lambda o: o['turns'][0].update(source_path='hello.m4a'),
            lambda o: o['turns'].append(dict(o['turns'][0])),
        ):
            self.obj = json.loads(original)
            mutation(self.obj)
            self.save()
            with self.assertRaises(m.PreparationError):
                self.run_prepare()
            self.assertFalse(self.out.exists())

    def test_linked_paths_rejected(self):
        # Works on Windows without requiring privilege to create real links.
        target = self.sources / 'hello.m4a'
        original = Path.is_symlink
        with patch.object(Path, 'is_symlink', lambda p: p == target or original(p)):
            with self.assertRaisesRegex(m.PreparationError, 'linked'):
                self.run_prepare()
        with patch.object(Path, 'is_symlink', lambda p: p == self.artifacts or original(p)):
            with self.assertRaisesRegex(m.PreparationError, 'linked'):
                self.run_prepare()
        self.assertFalse(self.out.exists())

    def test_decoder_exceptions_are_redacted(self):
        def decoder(path):
            raise RuntimeError('PRIVATE-CONTAINER-TAG-AND-PATH')
        with self.assertRaisesRegex(m.PreparationError, '^audio-preparation-failed$'):
            self.run_prepare(decoder)
        self.assertNotIn('PRIVATE', (self.out / 'failure.json').read_text(encoding="utf-8"))

    def test_offline_default_and_help_do_not_decode(self):
        with patch.object(m, 'decode_aac', side_effect=AssertionError('unexpected decode')):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m.main([]), 0)
            self.assertEqual(json.loads(out.getvalue())['conversions'], 0)
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as done:
                m.main(['--help'])
            self.assertEqual(done.exception.code, 0)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
