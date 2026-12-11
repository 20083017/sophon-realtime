"""Offline replay contracts; only transport and monotonic time are faked."""
import asyncio
import base64
import importlib.util
import io
import json
import os
from pathlib import Path
import ssl
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

SOURCE = Path(__file__).resolve().parents[1] / 'replay.py'
spec = importlib.util.spec_from_file_location('live_replay', SOURCE)
replay = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = replay
spec.loader.exec_module(replay)
URL = 'wss://example.invalid/v1/live/sessions'


def wav_bytes(rate=24000, pcm=None, channels=1, width=2):
    if pcm is None:
        pcm = struct.pack('<hhh', -32768, 0, 32767) * (rate // 30)
    data = io.BytesIO()
    with wave.open(data, 'wb') as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(pcm)
    return data.getvalue()


def started(rate=24000):
    return {'type': 'session.started', 'session': {
        'id': 'fake-session', 'object': 'live.session', 'status': 'active',
        'model': 'gpt-live-1', 'audio': {
            'format': {'type': 'audio/pcm', 'rate': rate},
            'output': {'voice': 'marin'}}, 'store': False}}


class Clock:
    def __init__(self):
        self.now = 0.0
    def __call__(self):
        return self.now
    async def sleep(self, delay):
        self.now += delay
        await asyncio.sleep(0)


class Socket:
    def __init__(self, ack=None, after_audio=(), close_ack=True):
        self.queue = asyncio.Queue()
        self.ack = ack if ack is not None else started()
        self.after_audio = list(after_audio)
        self.close_ack = close_ack
        self.sent = []
        self.closed = False
        self.clock = None
        self.on_audio = None
    async def send(self, raw):
        event = json.loads(raw)
        self.sent.append((event, self.clock() if self.clock else 0))
        if event['type'] == 'session.start':
            if self.ack != 'timeout':
                self.queue.put_nowait(json.dumps(self.ack))
        elif event['type'] == 'session.input_audio.append':
            for item in self.after_audio:
                self.queue.put_nowait(item if isinstance(item, (str, bytes)) else json.dumps(item))
            self.after_audio.clear()
            if self.on_audio:
                self.on_audio()
        elif event['type'] == 'session.close' and self.close_ack:
            self.queue.put_nowait(json.dumps({'type': 'session.closed'}))
    async def recv(self):
        return await self.queue.get()
    async def close(self):
        self.closed = True


class Files(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wav = self.root / 'input.wav'
        self.wav.write_bytes(wav_bytes())
    def tearDown(self):
        self.temp.cleanup()
    def test_preserves_24k_pcm_little_endian_bytes_and_hashes(self):
        audio = replay.load_wav(self.wav)
        self.assertEqual(audio.info['sample_rate'], 24000)
        self.assertEqual(audio.pcm[:6], b'\x00\x80\x00\x00\xff\x7f')
        self.assertEqual(audio.info['samples'] * 2, len(audio.pcm))
        import hashlib
        self.assertEqual(audio.info['sha256'], hashlib.sha256(self.wav.read_bytes()).hexdigest())
    def test_accepts_16k_without_resampling(self):
        self.wav.write_bytes(wav_bytes(16000))
        audio = replay.load_wav(self.wav)
        self.assertEqual(audio.info['sample_rate'], 16000)
        self.assertEqual(audio.pcm[:6], struct.pack('<hhh', -32768, 0, 32767))
    def test_rejects_stereo_width_rate_empty_and_truncated(self):
        for raw in (wav_bytes(channels=2), wav_bytes(width=1), wav_bytes(rate=22050),
                    wav_bytes(pcm=b''), wav_bytes()[:-2], b'not a WAV'):
            with self.subTest(size=len(raw)):
                self.wav.write_bytes(raw)
                with self.assertRaises(replay.ReplayError):
                    replay.load_wav(self.wav)
    def test_rejects_bad_riff_and_inconsistent_header(self):
        for offset, raw in ((0, b'RIFX'), (28, struct.pack('<I', 123)),
                            (32, struct.pack('<H', 4)), (20, struct.pack('<H', 3))):
            data = bytearray(wav_bytes())
            data[offset:offset + len(raw)] = raw
            self.wav.write_bytes(data)
            with self.assertRaises(replay.ReplayError):
                replay.load_wav(self.wav)
    def test_input_byte_and_duration_limits(self):
        with patch.object(replay, 'MAX_INPUT_BYTES', 32), self.assertRaises(replay.ReplayError):
            replay.load_wav(self.wav)
        with patch.object(replay, 'MAX_INPUT_SECONDS', 0.001), self.assertRaises(replay.ReplayError):
            replay.load_wav(self.wav)
    def test_case_allowlist_and_no_path_traversal(self):
        for case in ('../zh_time', 'not-a-known-case', '/absolute', 'zh_time.wav'):
            with self.subTest(case=case), self.assertRaises(replay.ReplayError):
                replay.select_wav(None, case)
        self.assertEqual(replay.select_wav(None, 'zh_time').name, 'zh_time.wav')
    def test_default_cli_is_offline_and_import_has_no_websockets(self):
        self.assertNotIn('websockets', sys.modules)
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            self.assertEqual(replay.main(['--wav', str(self.wav), '--out', str(self.root/'out')]), 0)
    def test_dry_run_twice_and_inspect_are_offline(self):
        audio = replay.load_wav(self.wav)
        first = replay.dry_run(audio, self.root/'out', tail_s=0)
        before = (first/'manifest.json').read_bytes()
        second = replay.dry_run(audio, self.root/'out', tail_s=0)
        self.assertNotEqual(first, second)
        self.assertEqual((first/'manifest.json').read_bytes(), before)
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            self.assertEqual(replay.inspect_run(first)['status'], 'dry-run')
            self.assertEqual(replay.main(['inspect', '--run-dir', str(first)]), 0)
    def test_inspect_rejects_traversal_and_unknown_schema(self):
        run = replay.dry_run(replay.load_wav(self.wav), self.root/'out')
        manifest = json.loads((run/'manifest.json').read_text(encoding="utf-8"))
        manifest['response'] = {'path': '../input.wav'}
        (run/'manifest.json').write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
        manifest['schema'] = 'unknown-version'
        (run/'manifest.json').write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
    def test_inspect_rejects_oversize_manifest_and_extra_files(self):
        run = replay.dry_run(replay.load_wav(self.wav), self.root/'out')
        with patch.object(replay, 'MAX_METADATA_BYTES', 8), self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
        (run/'unexpected').write_bytes(b'x')
        with self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
    def test_symlink_paths_rejected_when_supported(self):
        link = self.root/'linked'
        try:
            link.symlink_to(self.wav)
        except OSError:
            original = Path.is_symlink
            with patch.object(Path, 'is_symlink', lambda p: p == self.wav or original(p)):
                with self.assertRaises(replay.ReplayError):
                    replay.load_wav(self.wav)
        else:
            with self.assertRaises(replay.ReplayError):
                replay.load_wav(link)
    def test_tls_auth_options(self):
        with patch.dict(os.environ, {'REPLAY_UNIT_TOKEN': 'unit-value-not-a-credential'}):
            options = replay.connection_options(URL, 'REPLAY_UNIT_TOKEN', None)
        self.assertEqual(options['ssl'].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(options['ssl'].check_hostname)
        self.assertEqual(options['additional_headers']['Authorization'], 'Bearer unit-value-not-a-credential')
        self.assertEqual(options['max_size'], replay.MAX_MESSAGE_BYTES)
    def test_bad_url_token_and_ca_fail_closed(self):
        for url in ('ws://example.invalid/v1/live/sessions', 'wss://u:p@example.invalid/v1/live/sessions',
                    URL+'?token=x', URL+'#fragment', 'wss://example.invalid/v1/realtime'):
            with self.subTest(url=url), self.assertRaises(replay.ReplayError):
                replay.connection_options(url, None, None)
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(replay.ReplayError):
            replay.connection_options(URL, 'MISSING', None)
        with patch.dict(os.environ, {'BAD': 'bad\r\nheader'}), self.assertRaises(replay.ReplayError):
            replay.connection_options(URL, 'BAD', None)
        with self.assertRaises(replay.ReplayError):
            replay.connection_options(URL, None, self.root/'missing-ca')
    def test_ca_file_uses_default_verification(self):
        context = ssl.create_default_context()
        with patch.object(ssl, 'create_default_context', return_value=context) as create:
            options = replay.connection_options(URL, None, 'operator-ca.pem')
        create.assert_called_once_with(cafile='operator-ca.pem')
        self.assertTrue(options['ssl'].check_hostname)
    def test_duplicate_json_keys_and_nonfinite_values_rejected(self):
        for raw in ('{"type":"session.closed","type":"error"}', '{"x":NaN}'):
            with self.assertRaises(replay.ReplayError):
                replay.parse_json(raw)


class Sessions(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wav = self.root/'input.wav'
        self.wav.write_bytes(wav_bytes())
        self.audio = replay.load_wav(self.wav)
        self.clock = Clock()
        self.socket = Socket()
        self.calls = []
    def tearDown(self):
        self.temp.cleanup()
    async def connect(self, url, **options):
        self.calls.append((url, options))
        self.socket.clock = self.clock
        return self.socket
    async def run_audio(self, tail=0):
        return await replay.run_replay(self.audio, self.root/'out', URL, tail_s=tail,
                                       connector=self.connect, clock=self.clock, sleep=self.clock.sleep)
    def manifest(self):
        paths = list((self.root/'out').glob('run-*/manifest.json'))
        self.assertEqual(len(paths), 1)
        return json.loads(paths[0].read_text(encoding="utf-8"))
    async def test_wire_start_pcm_pacing_close_and_cleanup(self):
        run = await self.run_audio(tail=0.2)
        sent = self.socket.sent
        self.assertEqual(sent[0][0]['session'], {'model': 'gpt-live-1', 'audio': {
            'format': {'type': 'audio/pcm', 'rate': 24000}, 'output': {'voice': 'marin'}},
            'delegation': {'type': 'client'}, 'store': False})
        frames = [(base64.b64decode(e['audio']), t) for e, t in sent if e['type'] == 'session.input_audio.append']
        self.assertEqual(b''.join(p for p, _ in frames), self.audio.pcm + b'\0' * 9600)
        offset = 0
        for pcm, at in frames:
            self.assertAlmostEqual(at, offset / 48000)
            self.assertLessEqual(len(pcm), 4800)
            offset += len(pcm)
        self.assertEqual(sent[-1][0]['type'], 'session.close')
        self.assertTrue(self.socket.closed)
        manifest = replay.inspect_run(run)
        self.assertEqual(manifest['status'], 'complete')
        self.assertEqual(manifest['timing']['input_eos_s'], 0.1)
        self.assertEqual(manifest['playback'], 'unknown')
    async def test_16k_request_echo_and_output_rate(self):
        self.wav.write_bytes(wav_bytes(16000))
        self.audio = replay.load_wav(self.wav)
        self.socket.ack = started(16000)
        run = await self.run_audio()
        self.assertEqual(replay.inspect_run(run)['response']['sample_rate'], 16000)
    async def test_output_wav_and_private_event_metadata(self):
        pcm = struct.pack('<hh', -1024, 1024)
        self.socket.after_audio = [
            {'type': 'session.output_audio.delta', 'delta': base64.b64encode(pcm).decode()},
            {'type': 'session.input_transcript.delta', 'delta': 'private input'},
            {'type': 'session.output_transcript.delta', 'delta': 'private output'},
            {'type': 'session.delegation.created', 'delegation': {'id': 'private-id', 'task': 'private task'}}]
        run = await self.run_audio()
        manifest = replay.inspect_run(run)
        self.assertEqual(replay.load_wav(run/'response.wav', response=True).pcm, pcm)
        self.assertEqual(manifest['counts']['delegations'], 1)
        raw = (run/'manifest.json').read_text(encoding="utf-8")
        self.assertNotIn('private', raw)
        self.assertNotIn(base64.b64encode(pcm).decode(), raw)
        self.assertFalse(any(e['type'] == 'session.commentary.append' for e, _ in self.socket.sent))
    async def test_first_nonsilent_after_eos_not_playback(self):
        count = 0
        def on_audio():
            nonlocal count
            count += 1
            if count == 2:
                self.socket.queue.put_nowait(json.dumps({'type': 'session.output_audio.delta',
                    'delta': base64.b64encode(struct.pack('<h', 601)).decode()}))
        self.socket.on_audio = on_audio
        run = await self.run_audio(tail=0.2)
        timing = replay.inspect_run(run)['timing']
        self.assertIsNotNone(timing['first_nonsilent_after_input_eos_s'])
        self.assertGreaterEqual(timing['first_nonsilent_after_input_eos_s'], 0)
    async def test_mismatch_and_unknown_version_fail_before_input(self):
        for ack in (started(16000), {**started(), 'version': 999}):
            self.socket = Socket(ack=ack)
            with self.assertRaises(replay.ReplayError):
                await self.run_audio()
            self.assertFalse(any(e['type'] == 'session.input_audio.append' for e, _ in self.socket.sent))
            self.assertTrue(self.socket.closed)
    async def test_start_error_and_ack_timeout(self):
        for ack in ({'type': 'error', 'error': {'message': 'private'}}, 'timeout'):
            self.socket = Socket(ack=ack)
            with patch.object(replay, 'ACK_SECONDS', 0.01), self.assertRaises(replay.ReplayError):
                await self.run_audio()
            self.assertTrue(self.socket.closed)
    async def test_close_timeout_is_failed_and_cleanup_awaited(self):
        self.socket.close_ack = False
        with patch.object(replay, 'CLOSE_SECONDS', 0.01), self.assertRaises(replay.ReplayError):
            await self.run_audio()
        self.assertTrue(self.socket.closed)
        self.assertEqual(self.manifest()['status'], 'failed')
        self.assertFalse(self.manifest()['closed_ack'])
    async def test_error_and_unknown_event_fail_without_leaking(self):
        for event in ({'type': 'error', 'error': {'message': 'private'}}, {'type': 'future.event'}):
            self.socket = Socket(after_audio=[event])
            with self.assertRaises(replay.ReplayError):
                await self.run_audio()
            self.assertTrue(self.socket.closed)
        for manifest in (self.root/'out').glob('run-*/manifest.json'):
            self.assertNotIn('private', manifest.read_text(encoding="utf-8"))
    async def test_message_output_event_limits_and_invalid_pcm(self):
        cases = [({'type': 'session.output_audio.delta', 'delta': '***'}, None),
                 ({'type': 'session.output_audio.delta', 'delta': base64.b64encode(b'x').decode()}, None),
                 ({'type': 'session.output_audio.delta', 'delta': base64.b64encode(b'\0'*8).decode()}, 'MAX_OUTPUT_BYTES'),
                 ('x'*100, 'MAX_MESSAGE_BYTES'), ({'type': 'session.usage.updated'}, 'MAX_EVENTS')]
        for event, limit in cases:
            self.socket = Socket(after_audio=[event])
            with self.subTest(limit=limit):
                if limit:
                    with patch.object(replay, limit, 2), self.assertRaises(replay.ReplayError):
                        await self.run_audio()
                else:
                    with self.assertRaises(replay.ReplayError):
                        await self.run_audio()
                self.assertTrue(self.socket.closed)
    async def test_cancellation_cleans_tasks_and_records_failure(self):
        self.socket.ack = 'timeout'
        task = asyncio.create_task(self.run_audio())
        for _ in range(20):
            if self.socket.sent:
                break
            await asyncio.sleep(0)
        self.assertTrue(self.socket.sent)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.socket.closed)
        self.assertEqual(self.manifest()['status'], 'cancelled')
    async def test_session_timeout_no_retry_and_connection_failure_redacted(self):
        self.socket.ack = 'timeout'
        with patch.object(replay, 'SESSION_SECONDS', 0.01), self.assertRaises(replay.ReplayError):
            await self.run_audio()
        self.assertEqual(len(self.calls), 1)
        async def fail(*args, **kwargs):
            raise OSError('private URL or credentials')
        with self.assertRaises(replay.ReplayError) as caught:
            await replay.run_replay(self.audio, self.root/'other', URL, connector=fail)
        self.assertNotIn('private', str(caught.exception))
    async def test_inspect_detects_response_tampering(self):
        run = await self.run_audio()
        with (run/'response.wav').open('ab') as out:
            out.write(b'x')
        with self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
    async def test_two_runs_use_fresh_sessions_and_never_overwrite(self):
        first = await self.run_audio()
        before = (first/'manifest.json').read_bytes()
        self.socket = Socket()
        second = await self.run_audio()
        self.assertNotEqual(first, second)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((first/'manifest.json').read_bytes(), before)
    async def test_no_owned_tasks_left_after_receive_failure(self):
        before = set(asyncio.all_tasks())
        self.socket.after_audio = [{'type': 'error'}]
        with self.assertRaises(replay.ReplayError):
            await self.run_audio()
        await asyncio.sleep(0)
        self.assertFalse(set(asyncio.all_tasks()) - before)



class EdgeCases(unittest.IsolatedAsyncioTestCase):
    setUp = Sessions.setUp
    tearDown = Sessions.tearDown
    connect = Sessions.connect
    run_audio = Sessions.run_audio
    manifest = Sessions.manifest

    async def test_inspect_malformed_metadata_fails_actionably(self):
        run = replay.dry_run(self.audio, self.root/'out')
        path = run/'manifest.json'
        original = json.loads(path.read_text(encoding="utf-8"))
        edits = ({'events': [{'type': [], 'at_s': 0}]},
                 {'failure_kind': {'untrusted': 'payload'}},
                 {'counts': {**original['counts'], 'input_sent_samples': 999999999}},
                 {'mode': 'run', 'status': 'dry-run'},
                 {'config': {**original['config'], 'tail_s': 10**500}},
                 {'input': {**original['input'], 'samples': 10**500}},
                 {'timing': {**original['timing'], 'start_ack_s': 10**500}})
        for edit in edits:
            path.write_text(json.dumps({**original, **edit}), encoding="utf-8")
            with self.subTest(edit=edit), self.assertRaises(replay.ReplayError):
                replay.inspect_run(run)

    async def test_cli_options_tail_and_exclusive_collision(self):
        for args in (['run', '--wav', str(self.wav), '--out', str(self.root/'out')],
                     ['--wav', str(self.wav), '--out', str(self.root/'out'), '--url', URL],
                     ['--wav', str(self.wav), '--out', str(self.root/'out'), '--tail', 'nan']):
            self.assertEqual(replay.main(args), 1)
        fixed = type('Fixed', (), {'hex': 'fixed'})()
        with patch.object(replay.uuid, 'uuid4', return_value=fixed):
            run = replay.dry_run(self.audio, self.root/'out')
            before = (run/'manifest.json').read_bytes()
            with self.assertRaises(FileExistsError):
                replay.dry_run(self.audio, self.root/'out')
            self.assertEqual((run/'manifest.json').read_bytes(), before)

    async def test_cleanup_timeout_and_midstream_cancellation(self):
        async def stall():
            await asyncio.Event().wait()
        self.socket.close = stall
        with patch.object(replay, 'CLOSE_SECONDS', 0.01), self.assertRaises(replay.ReplayError):
            await self.run_audio()
        self.assertEqual(self.manifest()['failure_kind'], 'CleanupError')
        self.socket = Socket()
        self.clock.sleep = lambda delay: stall()
        task = asyncio.create_task(self.run_audio())
        for _ in range(40):
            if any(e['type'] == 'session.input_audio.append' for e, _ in self.socket.sent):
                break
            await asyncio.sleep(0)
        self.assertTrue(any(e['type'] == 'session.input_audio.append' for e, _ in self.socket.sent))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.socket.closed)

    async def test_premature_close_binary_and_bad_event_type(self):
        for event in ({'type': 'session.closed'}, b'binary', {'type': []}):
            self.socket = Socket(after_audio=[event])
            with self.assertRaises(replay.ReplayError):
                await self.run_audio()
            self.assertTrue(self.socket.closed)

    async def test_auth_redaction_disconnect_and_pcm_hash_tampering(self):
        self.socket.after_audio = [{'type': 'session.output_audio.delta',
                                    'delta': base64.b64encode(b'AB').decode()}]
        with patch.dict(os.environ, {'REPLAY_UNIT_TOKEN': 'unit-value-not-a-credential'}):
            run = await replay.run_replay(self.audio, self.root/'out', URL,
                token_env='REPLAY_UNIT_TOKEN', connector=self.connect,
                clock=self.clock, sleep=self.clock.sleep, tail_s=0)
        self.assertNotIn('unit-value-not-a-credential', (run/'manifest.json').read_text(encoding="utf-8"))
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            self.assertEqual(replay.main(['inspect', '--run-dir', str(run)]), 0)
        raw = bytearray((run/'response.wav').read_bytes()); raw[-1] ^= 1
        (run/'response.wav').write_bytes(raw)
        with self.assertRaises(replay.ReplayError):
            replay.inspect_run(run)
        self.socket = Socket()
        async def disconnect():
            raise OSError('private transport diagnostic')
        self.socket.recv = disconnect
        with self.assertRaises(replay.ReplayError):
            await self.run_audio()
        self.assertTrue(self.socket.closed)


class TestTLS(unittest.IsolatedAsyncioTestCase):
    setUp = Sessions.setUp
    tearDown = Sessions.tearDown
    connect = Sessions.connect

    def fixture(self):
        return replay.load_wav(SOURCE.parent/'cases/zh_chat1.wav')

    async def test_test_tls_requires_explicit_nonsensitive_api_and_pinned_audio(self):
        for kwargs in ({'insecure_test_tls': True},
                       {'insecure_test_tls': True, 'nonsensitive_test': False},
                       {'insecure_test_tls': True, 'nonsensitive_test': True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(replay.ReplayError):
                await replay.run_replay(self.audio, self.root/'out', URL,
                                       connector=self.connect, **kwargs)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root/'out').exists())

    def test_test_context_is_per_connection_default_and_globals_unchanged(self):
        factory = ssl.create_default_context
        default_factory = ssl._create_default_https_context
        environment = dict(os.environ)
        strict_before = factory()
        first = replay.connection_options(URL, None, None,
                    insecure_test_tls=True, nonsensitive_test=True)
        second = replay.connection_options(URL, None, None,
                    insecure_test_tls=True, nonsensitive_test=True)
        self.assertIsNot(first['ssl'], second['ssl'])
        self.assertEqual(first['ssl'].verify_mode, ssl.CERT_NONE)
        self.assertFalse(first['ssl'].check_hostname)
        self.assertEqual(first['additional_headers'], {})
        self.assertIs(factory, ssl.create_default_context)
        self.assertIs(default_factory, ssl._create_default_https_context)
        self.assertEqual(dict(os.environ), environment)
        for context in (strict_before, factory(), replay.connection_options(URL, None, None)['ssl']):
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)

    def test_test_tls_rejects_credentials_ca_bad_url_and_implicit_mode(self):
        cases = [('wss://@example.invalid/v1/live/sessions', None, None),
                 (URL, 'MISSING', None), (URL, '', None), (URL, None, 'ca.pem'),
                 ('wss://name:password@example.invalid/v1/live/sessions', None, None),
                 (URL+'?token=private', None, None),
                 ('ws://example.invalid/v1/live/sessions', None, None)]
        with patch.dict(os.environ, {'MISSING': 'unit-value-not-a-credential'}):
            for url, token, ca in cases:
                with self.subTest(url=url, token=token, ca=ca), self.assertRaises(replay.ReplayError):
                    replay.connection_options(url, token, ca,
                        insecure_test_tls=True, nonsensitive_test=True)
        for kwargs in ({'insecure_test_tls': True},
                       {'insecure_test_tls': 'yes', 'nonsensitive_test': True}):
            with self.assertRaises(replay.ReplayError):
                replay.connection_options(URL, None, None, **kwargs)

    def test_cli_test_flag_rejects_offline_private_payloads_ca_and_token(self):
        common = ['--out', str(self.root/'out'), '--insecure-test-tls']
        invalid = [common+['--case', 'zh_chat1'],
                   ['inspect', '--run-dir', str(self.root), '--insecure-test-tls'],
                   ['run', *common, '--wav', str(self.wav), '--url', URL],
                   ['run', *common, '--case', 'zh_time', '--url', URL],
                   ['run', *common, '--case', 'zh_chat1', '--url', URL, '--ca-file', 'ca.pem'],
                   ['run', *common, '--case', 'zh_chat1', '--url', URL, '--token-env', 'ANY'],
                   ['run', *common, '--case', 'zh_chat1']]
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            for argv in invalid:
                with self.subTest(argv=argv): self.assertEqual(replay.main(argv), 1)
        self.assertFalse((self.root/'out').exists())
        with self.assertRaises(SystemExit) as caught:
            replay.main(['run', '--authorization', 'not-a-header-surface'])
        self.assertEqual(caught.exception.code, 2)

    def test_cli_test_flag_accepts_only_exact_fixture_path_and_hash(self):
        fixture = SOURCE.parent/'cases/zh_chat1.wav'
        with patch.object(replay, 'run_replay', side_effect=replay.ReplayError('offline sentinel')) as run:
            self.assertEqual(replay.main(['run', '--wav', str(fixture), '--out', str(self.root/'out'),
                '--url', URL, '--insecure-test-tls']), 1)
        self.assertTrue(run.call_args.kwargs['insecure_test_tls'])
        self.assertIs(run.call_args.kwargs['nonsensitive_test'], True)
        with patch.object(replay, 'TEST_TLS_SHA256', '0'*64), patch.object(replay, 'network_connect',
                side_effect=AssertionError('network')):
            self.assertEqual(replay.main(['run', '--wav', str(fixture), '--out', str(self.root/'out'),
                '--url', URL, '--insecure-test-tls']), 1)

    def test_no_custom_authorization_api_surface(self):
        with self.assertRaises(TypeError):
            replay.connection_options(URL, None, None, insecure_test_tls=True,
                nonsensitive_test=True, additional_headers={'Authorization': 'not-supported'})
        with self.assertRaises(TypeError):
            replay.run_replay(self.fixture(), self.root/'out', URL, insecure_test_tls=True,
                nonsensitive_test=True, additional_headers={'Authorization': 'not-supported'})

    async def test_api_rejects_altered_pcm_even_if_header_hash_is_claimed(self):
        fixture = self.fixture()
        changed = replay.Audio(bytes(len(fixture.pcm)), fixture.info)
        with self.assertRaises(replay.ReplayError):
            await replay.run_replay(changed, self.root/'out', URL, insecure_test_tls=True,
                nonsensitive_test=True, connector=self.connect)
        self.assertFalse(self.calls)

    async def test_warning_precedes_one_connect_and_unverified_manifest_inspects_offline(self):
        warning = io.StringIO()
        async def connect(url, **options):
            self.assertIn('UNVERIFIED', warning.getvalue())
            self.assertNotIn(URL, warning.getvalue())
            return await self.connect(url, **options)
        with patch.object(sys, 'stderr', warning):
            run = await replay.run_replay(self.fixture(), self.root/'out', URL,
                insecure_test_tls=True, nonsensitive_test=True, tail_s=0,
                connector=connect, clock=self.clock, sleep=self.clock.sleep)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][1]['ssl'].verify_mode, ssl.CERT_NONE)
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            manifest = replay.inspect_run(run)
            self.assertEqual(replay.main(['inspect', '--run-dir', str(run)]), 0)
        self.assertEqual(manifest['tls']['server_identity'], 'UNVERIFIED')
        self.assertIsNone(manifest['tls']['version'])
        self.assertIsNone(manifest['tls']['cipher'])
        self.assertEqual(replay.summary(run, manifest)['tls'], manifest['tls'])
        self.assertEqual(manifest['session_echo'], {'model': 'gpt-live-1', 'format_type': 'audio/pcm',
                                                  'sample_rate': 24000, 'voice': 'marin'})
        self.assertTrue(self.socket.closed)
        self.assertEqual({e['type'] for e, _ in self.socket.sent},
                         {'session.start', 'session.input_audio.append', 'session.close'})

    async def test_observed_tls_version_cipher_only_no_identity_upgrade(self):
        class TLS:
            def version(self): return 'TLSv1.3'
            def cipher(self): return ('TLS_AES_256_GCM_SHA384', 'TLSv1.3', 256)
        class Transport:
            def get_extra_info(self, key): return TLS() if key == 'ssl_object' else None
        self.socket.transport = Transport()
        run = await replay.run_replay(self.fixture(), self.root/'out', URL,
            insecure_test_tls=True, nonsensitive_test=True, tail_s=0,
            connector=self.connect, clock=self.clock, sleep=self.clock.sleep)
        tls = replay.inspect_run(run)['tls']
        self.assertEqual(tls['version'], 'TLSv1.3')
        self.assertEqual(tls['cipher'], 'TLS_AES_256_GCM_SHA384')
        self.assertEqual(tls['server_identity'], 'UNVERIFIED')

    async def test_no_retry_on_test_tls_failure_and_legacy_strict_failure_inspects(self):
        calls = []
        async def fail(*args, **kwargs):
            calls.append(1)
            raise ssl.SSLCertVerificationError('private diagnostic')
        with self.assertRaises(replay.ReplayError):
            await replay.run_replay(self.fixture(), self.root/'out', URL,
                insecure_test_tls=True, nonsensitive_test=True, connector=fail)
        self.assertEqual(calls, [1])
        run = next((self.root/'out').glob('run-*'))
        manifest = replay.inspect_run(run)
        self.assertEqual(manifest['status'], 'failed')
        self.assertEqual(manifest['tls']['server_identity'], 'UNVERIFIED')
        manifest.pop('tls'); manifest.pop('session_echo')
        (run/'manifest.json').write_text(json.dumps(manifest), encoding="utf-8")
        with patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            self.assertEqual(replay.inspect_run(run)['failure_kind'], 'SSLCertVerificationError')

    async def test_strict_success_legacy_success_and_tls_metadata_validation(self):
        run = await replay.run_replay(self.audio, self.root/'out', URL, tail_s=0,
            connector=self.connect, clock=self.clock, sleep=self.clock.sleep)
        manifest = replay.inspect_run(run)
        self.assertEqual(manifest['tls']['mode'], 'strict')
        self.assertEqual(manifest['tls']['server_identity'], 'verified')
        path = run/'manifest.json'
        for tls in ({**manifest['tls'], 'mode': 'automatic-fallback'},
                    {**manifest['tls'], 'server_identity': 'UNVERIFIED'},
                    {**manifest['tls'], 'cipher': 'private payload with spaces'}):
            path.write_text(json.dumps({**manifest, 'tls': tls}), encoding="utf-8")
            with self.assertRaises(replay.ReplayError): replay.inspect_run(run)
        legacy = {k: v for k, v in manifest.items() if k not in ('tls', 'session_echo')}
        path.write_text(json.dumps(legacy), encoding="utf-8")
        self.assertEqual(replay.inspect_run(run)['status'], 'complete')
        self.assertIsNone(replay.summary(run, legacy)['tls'])

    async def test_test_tls_keeps_protocol_echo_and_server_auth_failure_closed(self):
        for ack in (started(16000), {**started(), 'version': 999},
                    {'type': 'error', 'error': {'message': 'private authorization failure'}}):
            self.socket = Socket(ack=ack)
            with self.subTest(ack=ack), self.assertRaises(replay.ReplayError):
                await replay.run_replay(self.fixture(), self.root/'out', URL,
                    insecure_test_tls=True, nonsensitive_test=True, tail_s=0,
                    connector=self.connect, clock=self.clock, sleep=self.clock.sleep)
            self.assertFalse(any(e['type'] == 'session.input_audio.append' for e, _ in self.socket.sent))
            self.assertTrue(self.socket.closed)
        for path in (self.root/'out').glob('run-*/manifest.json'):
            self.assertNotIn('private', path.read_text(encoding="utf-8"))


class MarioClientOptions(unittest.TestCase):
    def test_default_unchanged_and_mario_tail_explicit(self):
        audio = replay.Audio(b'', {})
        self.assertEqual(replay.new_manifest(audio, 'run', 5)['config']['delegation'], 'record-only')
        self.assertEqual(replay.new_manifest(audio, 'run', 30, mario=True)['config']['delegation'], 'mario-client')
        with self.assertRaises(replay.ReplayError): replay.validate_tail(30)
        for value in (31, float('nan'), float('inf'), -1):
            with self.assertRaises(replay.ReplayError): replay.validate_tail(value, mario=True)

    def test_generated_fixture_requires_pinned_external_receipt(self):
        audio = replay.load_wav(SOURCE.parent/'cases/v14_car_service.wav')
        self.assertEqual(audio.info['sha256'], replay.MARIO_TEST_SHA256)
        self.assertLessEqual(audio.info['duration_s'], 15)
        with self.assertRaises(replay.ReplayError): replay.verify_test_fixture(audio)
        with tempfile.TemporaryDirectory() as d:
            receipt = Path(d)/'receipt.json'; receipt.write_text('{}', encoding="utf-8")
            with self.assertRaises(replay.ReplayError): replay.verify_test_fixture(audio, receipt)

    def test_offline_mario_dryrun_does_not_open_business_or_network(self):
        with tempfile.TemporaryDirectory() as d, patch.object(replay, 'mario_module', side_effect=AssertionError('business')), patch.object(replay, 'network_connect', side_effect=AssertionError('network')):
            self.assertEqual(replay.main(['--case', 'zh_chat1', '--out', d,
                '--mario-config', 'external-bindings.json', '--query-evidence-v1', '--tail', '30']), 0)
            run = next(Path(d).iterdir())
            self.assertEqual(replay.inspect_run(run)['config']['delegation'], 'mario-client')


if __name__ == '__main__':
    unittest.main()


class OfflineCleanup(unittest.IsolatedAsyncioTestCase):
    setUp = Sessions.setUp
    tearDown = Sessions.tearDown
    connect = Sessions.connect
    run_audio = Sessions.run_audio
    manifest = Sessions.manifest

    async def test_error_fences_client_before_cancellation_suppressing_sender_unwinds(self):
        from live.tests.test_mario_live_client import OfflineFactory, delegation
        factory = OfflineFactory()
        cancelled, release = asyncio.Event(), asyncio.Event()
        self.socket.ack['session']['query_evidence'] = replay.QUERY_VERSION
        self.socket.after_audio = [delegation(), {'type': 'unsupported-source-event'}]
        original = self.socket.send
        async def send(raw):
            await original(raw)
            if json.loads(raw)['type'] == 'session.input_audio.append':
                try: await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    await release.wait()
        self.socket.send = send
        task = asyncio.create_task(replay.run_replay(self.audio, self.root/'out', URL,
                    tail_s=0, connector=self.connect, clock=self.clock,
                    sleep=self.clock.sleep, mario_factory=factory, query_evidence=True))
        try:
            async with asyncio.timeout(3): await cancelled.wait()
            bridge = next(iter(factory.bridges))
            self.assertGreater(bridge.epoch, 0, 'Fence must precede awaited protocol drain.')
            factory.library.run.assert_not_called()
        finally:
            release.set()
            with self.assertRaises(replay.ReplayError):
                async with asyncio.timeout(3): await task
        self.assertFalse(factory.bridges)
        self.assertTrue(self.socket.closed)

    async def test_repeated_cancel_still_awaits_owned_transport_close_and_writes_manifest(self):
        entered, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original = self.socket.close
        async def close():
            entered.set()
            await release.wait()
            await original()
            finished.set()
        self.socket.close = close
        self.socket.ack = 'timeout'
        task = asyncio.create_task(self.run_audio())
        async with asyncio.timeout(3):
            while not self.socket.sent: await asyncio.sleep(0)
        task.cancel()
        async with asyncio.timeout(3): await entered.wait()
        task.cancel()
        await asyncio.sleep(0)
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            async with asyncio.timeout(3): await task
        self.assertTrue(finished.is_set())
        self.assertEqual(self.manifest()['status'], 'cancelled')
        self.assertTrue(self.socket.closed)

    async def test_actual_async_source_finalizes_and_foreign_task_is_not_cancelled(self):
        before = set(asyncio.all_tasks())
        finalized = asyncio.Event()
        async def source():
            try:
                while True: yield await self.socket.queue.get()
            finally: finalized.set()
        stream = source()
        original = self.socket.close
        self.socket.recv = stream.__anext__
        async def close():
            await stream.aclose()
            await original()
        self.socket.close = close
        foreign = asyncio.create_task(asyncio.Event().wait(), name='foreign-shared-offline')
        try:
            await self.run_audio()
            self.assertTrue(finalized.is_set())
            self.assertFalse(foreign.done())
            await asyncio.sleep(0)
            self.assertEqual(set(asyncio.all_tasks()) - before, {foreign})
        finally:
            foreign.cancel()
            await asyncio.gather(foreign, return_exceptions=True)

    async def test_public_wait_closed_joins_known_owned_handshake_task(self):
        entered, finish = asyncio.Event(), asyncio.Event()
        task = None
        original = self.socket.close
        async def handshake():
            entered.set()
            await finish.wait()
        async def close():
            nonlocal task
            task = asyncio.create_task(handshake(), name='offline-owned-transport-handshake')
            await original()
        async def wait_closed():
            await task
        self.socket.close, self.socket.wait_closed = close, wait_closed
        before = set(asyncio.all_tasks())
        run = asyncio.create_task(self.run_audio())
        try:
            async with asyncio.timeout(3): await entered.wait()
            self.assertFalse(run.done())
            # Structural trace only, no task locals, transcript or payloads.
            trace = [{'name': t.get_name(), 'stack': [f.f_code.co_name for f in t.get_stack(limit=2)]}
                     for t in (run, task)]
            self.assertLess(len(json.dumps(trace)), 4096)
            print('offline-owned-close-trace ' + json.dumps(trace))
        finally:
            finish.set()
            async with asyncio.timeout(3): await run
        self.assertTrue(task.done())
        await asyncio.sleep(0)
        self.assertEqual(set(asyncio.all_tasks()), before)

    async def test_transport_close_exception_is_failed_not_successful_cleanup(self):
        async def close(): raise OSError('private peer payload must not be logged')
        self.socket.close = close
        with self.assertRaises(replay.ReplayError): await self.run_audio()
        self.assertEqual(self.manifest()['failure_kind'], 'CleanupError')
        self.assertEqual(self.manifest()['status'], 'failed')
        self.assertNotIn('private peer', json.dumps(self.manifest()))

    async def test_bounded_join_reports_suppressing_owned_task_without_foreign_cancel(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def source():
            entered.set()
            for _ in range(32):
                try:
                    await release.wait()
                    return
                except asyncio.CancelledError: pass
        task = asyncio.create_task(source(), name='offline-owned-suppressor')
        foreign = asyncio.create_task(asyncio.Event().wait(), name='foreign-shared-offline')
        try:
            async with asyncio.timeout(3): await entered.wait()
            failed, pending, errors = await replay._drain_owned((task,), 0.01)
            self.assertTrue(failed)
            self.assertEqual(pending, 1)
            self.assertFalse(task.done())
            self.assertFalse(foreign.done())
            self.assertEqual(errors, [])
        finally:
            release.set()
            foreign.cancel()
            async with asyncio.timeout(3): await asyncio.gather(task, foreign, return_exceptions=True)

    async def test_outer_timeout_not_held_by_cancellation_suppressing_close_sender(self):
        entered, release = asyncio.Event(), asyncio.Event()
        original = self.socket.send
        async def send(raw):
            await original(raw)
            if json.loads(raw)['type'] == 'session.close':
                entered.set()
                for _ in range(32):
                    try:
                        await release.wait()
                        return
                    except asyncio.CancelledError: pass
        self.socket.send = send
        with patch.object(replay, 'SESSION_SECONDS', 0.5), patch.object(replay, 'CLOSE_SECONDS', 0.02):
            task = asyncio.create_task(self.run_audio())
            try:
                async with asyncio.timeout(3): await entered.wait()
                done, _ = await asyncio.wait((task,), timeout=1.0)
                self.assertIn(task, done, 'Outer timeout must not await a suppressing sender.')
                with self.assertRaises(replay.ReplayError): await task
                self.assertTrue(self.socket.closed)
                self.assertEqual(self.manifest()['status'], 'failed')
            finally:
                release.set()
                await asyncio.gather(task, return_exceptions=True)
                await asyncio.sleep(0)

    async def test_start_ack_timeout_not_held_by_cancellation_suppressing_receiver(self):
        entered, release = asyncio.Event(), asyncio.Event()
        owner = None
        self.socket.ack = 'timeout'
        async def recv():
            nonlocal owner
            owner = asyncio.current_task()
            entered.set()
            for _ in range(32):
                try:
                    await release.wait()
                    return json.dumps(started())
                except asyncio.CancelledError: pass
        self.socket.recv = recv
        with patch.object(replay, 'ACK_SECONDS', 0.01), patch.object(replay, 'CLOSE_SECONDS', 0.02):
            task = asyncio.create_task(self.run_audio())
            try:
                async with asyncio.timeout(3): await entered.wait()
                done, _ = await asyncio.wait((task,), timeout=0.3)
                self.assertIn(task, done, 'ACK timeout must not await a suppressing receiver.')
                with self.assertRaises(replay.ReplayError): await task
                self.assertTrue(self.socket.closed)
            finally:
                release.set()
                await asyncio.gather(task, return_exceptions=True)
                if owner is not None: await asyncio.gather(owner, return_exceptions=True)


class QueryNegotiation(unittest.IsolatedAsyncioTestCase):
    setUp = Sessions.setUp
    tearDown = Sessions.tearDown
    connect = Sessions.connect
    run_audio = Sessions.run_audio
    async def test_optin_missing_or_unknown_echo_sends_no_audio(self):
        for value in (None, 'query_evidence_v2'):
            self.socket = Socket(); self.socket.clock = self.clock
            if value is not None: self.socket.ack['session']['query_evidence'] = value
            with self.assertRaises(replay.ReplayError):
                await replay.run_replay(self.audio,self.root/'out',URL,tail_s=0,connector=self.connect,
                                       clock=self.clock,sleep=self.clock.sleep,query_evidence=True)
            self.assertFalse(any(e['type']=='session.input_audio.append' for e,_ in self.socket.sent))
            self.assertTrue(self.socket.closed)

    async def test_new_completion_event_is_only_allowed_after_explicit_optin(self):
        self.socket.after_audio=[{'type':'session.input_transcript.completed'}]
        with self.assertRaises(replay.ReplayError): await self.run_audio()

    async def test_recordonly_optin_stores_hashes_ranges_not_customer_text(self):
        from live.tests.test_live_query_contract import wire_fixture
        self.socket.ack['session']['query_evidence'] = replay.QUERY_VERSION
        self.socket.after_audio=list(wire_fixture('nonprivate fixture words',sid='fake-session'))
        run=await replay.run_replay(self.audio,self.root/'out',URL,tail_s=0,connector=self.connect,
                                   clock=self.clock,sleep=self.clock.sleep,query_evidence=True)
        receipt=replay.inspect_run(run)
        self.assertEqual(receipt['query_evidence']['negotiated'], replay.QUERY_VERSION)
        self.assertEqual(receipt['query_evidence']['sources'][0]['input_range'],[0,7200])
        self.assertNotIn('nonprivate fixture words',(run/'manifest.json').read_text(encoding="utf-8"))
        self.assertNotIn('different thinker task',(run/'manifest.json').read_text(encoding="utf-8"))
        self.assertEqual(self.socket.sent[0][0]['session']['query_evidence'], replay.QUERY_VERSION)

    async def test_mario_without_optin_opens_no_connection(self):
        with self.assertRaises(replay.ReplayError):
            await replay.run_replay(self.audio,self.root/'out',URL,mario_factory=object(),connector=self.connect)
        self.assertFalse(self.socket.sent)
