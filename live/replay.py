#!/usr/bin/env python3
"""Bounded Live-protocol WAV replay. Offline by default; explicit isolated Mario client opt-in."""
import argparse
import asyncio
import base64
import binascii
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import ssl
import stat
import struct
import sys
import time
from urllib.parse import urlsplit
import uuid
import wave

SCHEMA = 'sophon-live-replay-v1'
MODEL = 'gpt-live-1'
VOICE = 'marin'
MARIO_INSTRUCTIONS = ('你是汽车门店的语音接待助手。门店看车服务与车型需求由客户端的业务助手处理，'
                      '请通过delegate交给客户端，不要自行编造门店业务信息。'
                      '收到业务结果后按其内容用自己的话简短回应，不要声称已预约或执行外部操作。')
# The explicit unverified test path cannot carry arbitrary/private recordings.
TEST_TLS_SHA256 = '5f70b75914606ac02f9e7361f3e03b188ead310d239e6c6e0de9c62bac0c16ae'
TEST_TLS_PCM_SHA256 = 'f75f4b0d068368b38120a8c045570bc2ba01353c1bf287ba101476d98c5e7914'
# Generated offline stock-voice fixture. Phrase/provenance live only in the
# externally pinned receipt; adding arbitrary user recordings is not supported.
MARIO_TEST_SHA256 = 'aeb20904094c734131ae086bea8af30249830c48b7e13cc0730ec7619b153b6e'
MARIO_TEST_PCM_SHA256 = '73dfa1a1572e6c2609016b00b030b7a0a71ba859a011c35a16b3f768813bc31a'
MARIO_TEST_RECEIPT_SHA256 = 'c9719494d64359dde64ea6b63229083c6915976e5ce5a1195ce18c3a7f4693ed'
SHORT_TEST_SHA256 = 'df27e8386d89b398de64e7dd06eb8b9a32a6c728cd41008b7a12433fb5b5454f'
SHORT_TEST_PCM_SHA256 = '61c6d62f055ab05c4be1fe53708da977d229c6e09161c21e3f0d7573a0c25b4f'
SHORT_TEST_RECEIPT_SHA256 = '1d13cc2a1ed7a653b643f65cf56e9e2bdcc53bc2581264b4c1ee0e730dc063f4'
MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_INPUT_SECONDS = 60
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
MAX_MESSAGE_BYTES = 1024 * 1024
MAX_METADATA_BYTES = 2 * 1024 * 1024
MAX_EVENTS = 2048
ACK_SECONDS = 15
SESSION_SECONDS = 120
CLOSE_SECONDS = 5
CHUNK_MS = 100
QUERY_VERSION = 'query_evidence_v1'
QUERY_EVENTS = frozenset(('session.input_transcript.completed',))
EVENT_TYPES = frozenset((
    'session.started', 'session.closed', 'session.output_audio.delta',
    'session.input_transcript.delta', 'session.output_transcript.delta',
    'session.delegation.created', 'session.commentary.appended',
    'session.usage.updated', 'error',
))


class ReplayError(Exception):
    """Safe, local diagnostic; never contains server payloads or credentials."""


@dataclass(frozen=True)
class Audio:
    pcm: bytes
    info: dict


def checked_path(path):
    path = Path(path).absolute()
    if any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)()
           for p in (path, *path.parents)):
        raise ReplayError('Linked paths are not accepted; select a real local path.')
    return path.resolve()


def read_bounded(path, limit):
    path = checked_path(path)
    if not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > limit:
        raise ReplayError('Artifact is not a regular file or exceeds its byte limit.')
    with path.open('rb') as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ReplayError('Artifact exceeds its byte limit.')
    return raw


def load_wav(path, *, response=False):
    """Require RIFF PCM1, mono signed PCM16 LE; never convert sample bytes."""
    limit = MAX_OUTPUT_BYTES + 44 if response else MAX_INPUT_BYTES
    raw = read_bounded(path, limit)
    if (len(raw) < 44 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE'
            or struct.unpack_from('<I', raw, 4)[0] + 8 != len(raw)):
        raise ReplayError('Expected complete little-endian RIFF/WAVE, without trailing bytes.')
    pos, fmt, data_size = 12, None, None
    while pos < len(raw):
        if pos + 8 > len(raw):
            raise ReplayError('Truncated WAV chunk header.')
        tag, size = raw[pos:pos + 4], struct.unpack_from('<I', raw, pos + 4)[0]
        start, end = pos + 8, pos + 8 + size
        if end + (size & 1) > len(raw):
            raise ReplayError('Truncated WAV chunk data or padding.')
        if tag == b'fmt ':
            if fmt is not None or size < 16:
                raise ReplayError('Ambiguous WAV format chunk.')
            fmt = struct.unpack_from('<HHIIHH', raw, start)
        if tag == b'data':
            if data_size is not None or fmt is None:
                raise ReplayError('Expected one WAV data chunk after its format.')
            data_size = size
        pos = end + (size & 1)
    if fmt is None or data_size is None:
        raise ReplayError('WAV needs format and data chunks.')
    encoding, channels, rate, byte_rate, alignment, bits = fmt
    if (encoding != 1 or channels != 1 or bits != 16 or rate not in (16000, 24000)
            or alignment != 2 or byte_rate != rate * 2 or data_size % 2):
        raise ReplayError('Only mono PCM16 LE WAV at 16000 or 24000 Hz is supported; no resampling.')
    try:
        with wave.open(io.BytesIO(raw), 'rb') as source:
            pcm = source.readframes(source.getnframes())
    except (wave.Error, EOFError, struct.error):
        raise ReplayError('Malformed PCM WAV.') from None
    samples = len(pcm) // 2
    if len(pcm) != data_size or (not response and (not samples or samples / rate > MAX_INPUT_SECONDS)):
        raise ReplayError('Input must be complete, nonempty and at most 60 seconds.')
    return Audio(pcm, {
        'sha256': hashlib.sha256(raw).hexdigest(), 'pcm_sha256': hashlib.sha256(pcm).hexdigest(),
        'file_bytes': len(raw), 'samples': samples, 'sample_rate': rate,
        'channels': 1, 'sample_width': 2, 'duration_s': samples / rate,
    })


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ReplayError('Duplicate JSON key; unsupported or ambiguous protocol.')
            result[key] = value
        return result
    def invalid(_):
        raise ReplayError('Nonfinite JSON value is not supported.')
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise ReplayError('Expected bounded valid JSON metadata.') from None


def select_wav(wav, case):
    if bool(wav) == bool(case):
        raise ReplayError('Select exactly one --wav or --case.')
    if wav:
        return checked_path(wav)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', case):
        raise ReplayError('Case must be an exact ID from live/cases/cases.json.')
    cases = Path(__file__).resolve().parent / 'cases'
    records = parse_json(read_bounded(cases / 'cases.json', 65536))
    if not isinstance(records, list) or case not in {r.get('id') for r in records if isinstance(r, dict)}:
        raise ReplayError('Unknown case; choose an ID from live/cases/cases.json or use --wav.')
    path = checked_path(cases / (case + '.wav'))
    if path.parent != checked_path(cases):
        raise ReplayError('Case path must remain inside live/cases.')
    return path


def validate_tail(tail_s, *, mario=False):
    if type(tail_s) not in (int, float) or not 0 <= tail_s <= (30 if mario else 15):
        raise ReplayError('--tail must be finite, 0..15 seconds (0..30 for explicit Mario client).')


def new_run(out):
    parent = checked_path(out)
    parent.mkdir(parents=True, exist_ok=True)
    parent = checked_path(parent)
    run = parent / ('run-' + uuid.uuid4().hex)
    run.mkdir(exist_ok=False)
    return run


def new_manifest(audio, mode, tail_s, *, mario=False, query_evidence=False):
    validate_tail(tail_s, mario=mario)
    manifest = {
        'schema': SCHEMA, 'mode': mode, 'status': 'running', 'input': audio.info.copy(),
        'config': {'model': MODEL, 'voice': VOICE, 'chunk_ms': CHUNK_MS,
                   'tail_s': tail_s, 'delegation': 'mario-client' if mario else 'record-only', 'store': False},
        'counts': {'input_sent_samples': 0, 'tail_sent_samples': 0, 'delegations': 0,
                   'input_transcript_chars': 0, 'output_transcript_chars': 0},
        'timing': {'start_ack_s': None, 'input_eos_s': None,
                   'first_nonsilent_after_input_eos_s': None},
        'events': [], 'closed_ack': False, 'response': None, 'playback': 'unknown',
        'failure_kind': None,
    }

    if query_evidence:
        manifest['config']['query_evidence'] = QUERY_VERSION
        manifest['query_evidence'] = {'requested': QUERY_VERSION, 'negotiated': None,
                                      'sources': [], 'query_sha256': None, 'query_chars': 0, 'status': None, 'input_horizon': None}
    return manifest


def write_manifest(run, manifest):
    raw = json.dumps(manifest, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(raw) > MAX_METADATA_BYTES:
        raise ReplayError('Manifest exceeded the 2 MiB metadata limit.')
    with (run / 'manifest.json').open('xb') as output:
        output.write(raw)


def dry_run(audio, out, *, tail_s=5, mario=False, query_evidence=False):
    manifest = new_manifest(audio, 'dry-run', tail_s, mario=mario, query_evidence=query_evidence)
    run = new_run(out)
    manifest['status'] = 'dry-run'
    write_manifest(run, manifest)
    return run


def connection_options(url, token_env, ca_file, *, insecure_test_tls=False,
                       nonsensitive_test=False, allow_loopback_ws=False):
    if any(type(v) is not bool for v in (insecure_test_tls, nonsensitive_test, allow_loopback_ws)):
        raise ReplayError('TLS test options must be explicit booleans.')
    if insecure_test_tls and (not nonsensitive_test or token_env is not None or ca_file is not None):
        raise ReplayError('Unverified test TLS requires explicit nonsensitive test mode, without token-env or CA file.')
    try:
        target = urlsplit(url)
        loopback = (allow_loopback_ws and target.scheme == 'ws' and target.hostname in ('127.0.0.1', '::1'))
        valid = ((target.scheme == 'wss' and not allow_loopback_ws or loopback) and target.hostname and target.port != 0
                 and '@' not in target.netloc and not target.query
                 and not target.fragment and target.path == '/v1/live/sessions')
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ReplayError('Use an explicit wss://HOST[:PORT]/v1/live/sessions URL without credentials/query/fragment.')
    if allow_loopback_ws:
        if token_env is not None or ca_file is not None or insecure_test_tls or nonsensitive_test:
            raise ReplayError('Loopback WS forbids credentials, CA and unverified TLS options.')
        return {'ssl': None, 'additional_headers': {}, 'max_size': MAX_MESSAGE_BYTES,
                'max_queue': 4, 'compression': None, 'open_timeout': ACK_SECONDS,
                'close_timeout': CLOSE_SECONDS, 'proxy': None}
    headers = {}
    if token_env:
        token = os.environ.get(token_env, '')
        if not token or len(token) > 8192 or any(ord(c) < 33 or ord(c) > 126 for c in token):
            raise ReplayError('Token environment variable must contain a nonempty printable bearer token.')
        headers['Authorization'] = 'Bearer ' + token
    if insecure_test_tls:
        # Local to this connection: never patch global factories, trust or env.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    else:
        try:
            context = ssl.create_default_context(cafile=str(ca_file) if ca_file is not None else None)
        except (OSError, ssl.SSLError):
            raise ReplayError('Cannot load trusted CA file; provide a valid --ca-file.') from None
    return {'ssl': context, 'additional_headers': headers, 'max_size': MAX_MESSAGE_BYTES,
            'max_queue': 4, 'compression': None, 'open_timeout': ACK_SECONDS,
            'close_timeout': CLOSE_SECONDS, 'ping_timeout': ACK_SECONDS}


async def network_connect(url, **options):
    # Offline commands and --help never import optional network dependencies.
    try:
        import websockets
    except ImportError:
        raise ReplayError('Network replay needs websockets in the selected Live client environment; offline commands need only stdlib.') from None
    return await websockets.connect(url, **options)


def protocol_label(value):
    # Only bounded protocol labels, never IDs/transcripts/arbitrary payloads.
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_./+-]{1,128}', value) else None


def session_echo(event):
    session = event.get('session')
    if event.get('type') != 'session.started' or not isinstance(session, dict):
        return None
    audio = session.get('audio')
    audio = audio if isinstance(audio, dict) else {}
    fmt, output = audio.get('format'), audio.get('output')
    fmt = fmt if isinstance(fmt, dict) else {}
    output = output if isinstance(output, dict) else {}
    rate = fmt.get('rate')
    return {'model': protocol_label(session.get('model')), 'format_type': protocol_label(fmt.get('type')),
            'sample_rate': rate if type(rate) is int and 0 < rate <= 384000 else None,
            'voice': protocol_label(output.get('voice'))}


def verify_started(event, rate, *, query_evidence=False):
    session = event.get('session')
    if event.get('type') == 'error':
        raise ReplayError('Gateway rejected session.start; inspect authorized server diagnostics separately.')
    if event.get('type') != 'session.started' or not isinstance(session, dict):
        raise ReplayError('Expected session.started for the Live protocol, not a Realtime/native endpoint.')
    if any(key in obj for obj in (event, session) for key in ('version', 'protocol_version')):
        raise ReplayError('Unsupported explicit Live protocol version; update the client contract before replay.')
    if session.get('query_evidence') != (QUERY_VERSION if query_evidence else None):
        raise ReplayError('Missing or mismatched query evidence negotiation; no input sent.')
    audio = session.get('audio')
    if (session.get('object') != 'live.session' or session.get('model') != MODEL
            or session.get('status') != 'active' or session.get('store') is not False
            or not isinstance(audio, dict)
            or audio.get('format') != {'type': 'audio/pcm', 'rate': rate}
            or audio.get('output') != {'voice': VOICE}):
        raise ReplayError('Gateway session format/model/voice echo mismatch; require mono PCM16 at the input rate before sending/saving audio.')


def verify_test_fixture(audio, receipt=None):
    if (audio.info['sha256'] == TEST_TLS_SHA256 and audio.info['sample_rate'] == 24000
            and hashlib.sha256(audio.pcm).hexdigest() == TEST_TLS_PCM_SHA256):
        return
    pinned = {
        MARIO_TEST_SHA256: (MARIO_TEST_PCM_SHA256, MARIO_TEST_RECEIPT_SHA256),
        SHORT_TEST_SHA256: (SHORT_TEST_PCM_SHA256, SHORT_TEST_RECEIPT_SHA256),
    }.get(audio.info['sha256'])
    if (pinned is None or audio.info['sample_rate'] != 24000
            or hashlib.sha256(audio.pcm).hexdigest() != pinned[0] or receipt is None
            or hashlib.sha256(read_bounded(receipt, 16384)).hexdigest() != pinned[1]):
        raise ReplayError('Unverified test TLS requires a pinned nonsensitive WAV and its owned external receipt.')



async def _drain_owned(tasks, timeout, *, ignore_errors=()):
    """Bounded join of explicit owned tasks, never an all_tasks cancellation."""
    if not tasks:
        return False, 0, []
    done, pending = await asyncio.wait(tasks, timeout=timeout)
    timed_out = bool(pending)
    for task in pending:
        task.cancel()
    if pending:
        settled, pending = await asyncio.wait(pending, timeout=0.1)
        done |= settled
    errors = [task.exception() for task in done if not task.cancelled()
              and task.exception() is not None and task not in ignore_errors]
    for task in pending:
        # Observe eventual failure without claiming uncooperative work stopped.
        task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
    return timed_out or bool(errors), len(pending), errors


async def _await_cleanup(task):
    """Repeated caller cancellation cannot abandon the bounded cleanup owner."""
    interrupted = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            interrupted = True
    return task.result(), interrupted


async def run_replay(audio, out, url, *, token_env=None, ca_file=None, tail_s=5,
                     insecure_test_tls=False, nonsensitive_test=False,
                     connector=None, clock=time.monotonic, sleep=asyncio.sleep,
                     mario_factory=None, test_fixture_receipt=None, query_evidence=False, allow_loopback_ws=False):
    """One explicit session, no retry. Inject transport/time, not protocol logic."""
    if mario_factory is not None and not query_evidence:
        raise ReplayError('Mario requires explicit query_evidence_v1 negotiation.')
    manifest = new_manifest(audio, 'run', tail_s, mario=mario_factory is not None, query_evidence=query_evidence)
    if mario_factory is not None and audio.info['duration_s'] > 15:
        raise ReplayError('Mario client input must be at most 15 seconds.')
    options = connection_options(url, token_env, ca_file, insecure_test_tls=insecure_test_tls,
                                 nonsensitive_test=nonsensitive_test, allow_loopback_ws=allow_loopback_ws)
    if insecure_test_tls:
        verify_test_fixture(audio, test_fixture_receipt)
    manifest['tls'] = {'mode': 'insecure-test' if insecure_test_tls else 'strict',
                       'encryption': 'wss-requested',
                       'server_identity': 'UNVERIFIED' if insecure_test_tls else 'verification-required',
                       'version': None, 'cipher': None}
    if allow_loopback_ws:
        manifest['tls'].update(mode='loopback-test', encryption='ws-loopback-only', server_identity='loopback-literal-only')
    manifest['session_echo'] = None
    run = new_run(out)
    if insecure_test_tls:
        print('replay: TEST ONLY: TLS requested; server identity UNVERIFIED. '
              'No certificate/hostname authentication or MITM protection; no credentials/private data.',
              file=sys.stderr)
    ws = None
    output_pcm = bytearray()
    verified = False
    close_requested = False
    origin = clock()
    eos = None
    metadata_bytes = 0
    client = None
    observer = None
    last_nonsilent = None
    nonsilent_after_ack = 0
    send_lock = asyncio.Lock()
    protocol_tasks = ()

    async def send(event, *, active=None):
        async with send_lock:
            if active is not None and not active():
                return False
            await ws.send(json.dumps(event, separators=(',', ':')))
            return True

    async def receive_event():
        nonlocal metadata_bytes
        raw = await ws.recv()
        if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_MESSAGE_BYTES:
            raise ReplayError('Expected a bounded UTF-8 Live JSON text message (maximum 1 MiB).')
        event = parse_json(raw)
        if (not isinstance(event, dict) or not isinstance(event.get('type'), str)
                or event['type'] not in EVENT_TYPES | (QUERY_EVENTS if query_evidence else frozenset())):
            raise ReplayError('Unsupported Live server event; update the protocol contract before replay.')
        meta = {'type': event['type'], 'at_s': max(0, clock() - origin)}
        if len(manifest['events']) >= (4096 if mario_factory is not None else MAX_EVENTS):
            raise ReplayError('Live metadata exceeded 2048 events; stopped without retry.')
        metadata_bytes += len(json.dumps(meta).encode('utf-8'))
        if metadata_bytes > MAX_METADATA_BYTES - 16384:
            raise ReplayError('Live metadata exceeded its byte budget.')
        manifest['events'].append(meta)
        return event, meta

    async def receiver():
        nonlocal last_nonsilent, nonsilent_after_ack
        while True:
            event, meta = await receive_event()
            kind = event['type']
            if kind == 'error':
                if client is not None:
                    await client.on_event(event)
                raise ReplayError('Gateway reported a session error; client stopped without retry.')
            if kind == 'session.started':
                raise ReplayError('Unexpected duplicate session.started; stopped without replaying input.')
            if kind == 'session.closed':
                if not close_requested:
                    raise ReplayError('Gateway closed before client session.close; response may be partial.')
                manifest['closed_ack'] = True
                return
            if kind == 'session.output_audio.delta':
                delta = event.get('delta')
                if not isinstance(delta, str):
                    raise ReplayError('Output PCM delta must be a base64 string.')
                try:
                    pcm = base64.b64decode(delta, validate=True)
                except (ValueError, binascii.Error):
                    raise ReplayError('Invalid base64 PCM output.') from None
                output_limit = 30 * 1024 * 1024 if client is not None else MAX_OUTPUT_BYTES
                if len(pcm) % 2 or len(output_pcm) + len(pcm) > output_limit:
                    raise ReplayError('Output PCM is unaligned or exceeds 32 MiB.')
                output_pcm.extend(pcm)
                meta['audio_bytes'] = len(pcm)
                if any(abs(sample) > 600 for (sample,) in struct.iter_unpack('<h', pcm)):
                    last_nonsilent = clock()
                    if client is not None and client.accepted:
                        nonsilent_after_ack += len(pcm)
                timing = manifest['timing']
                if eos is not None and timing['first_nonsilent_after_input_eos_s'] is None:
                    if any(abs(sample) > 600 for (sample,) in struct.iter_unpack('<h', pcm)):
                        timing['first_nonsilent_after_input_eos_s'] = max(0, clock() - eos)
            elif kind in ('session.input_transcript.delta', 'session.output_transcript.delta'):
                text = event.get('delta')
                if not isinstance(text, str):
                    raise ReplayError('Transcript delta must be text; text is never stored by this client.')
                key = 'input_transcript_chars' if kind.startswith('session.input_') else 'output_transcript_chars'
                manifest['counts'][key] += len(text)
                meta['text_chars'] = len(text)
            elif kind == 'session.delegation.created':
                if not isinstance(event.get('delegation'), dict):
                    raise ReplayError('Malformed Live delegation metadata.')
                manifest['counts']['delegations'] += 1
                if client is not None and manifest['counts']['delegations'] > 2:
                    client.invalidate('delegation-limit')
                    raise ReplayError('Mario test received more than two delegations; stopped without retry.')
                # Default remains record-only. Client mode consumes only actual server events.
            if query_evidence and client is None and observer is not None:
                try:
                    if kind == 'session.input_transcript.delta': observer.add(event)
                    elif kind == 'session.input_transcript.completed': observer.complete(event)
                    elif kind == 'session.delegation.created': observer.bind(event)
                except mario_module('mario_live_client').ClientError as exc:
                    raise ReplayError(str(exc)) from None
            if client is not None:
                try:
                    await client.on_event(event)
                except mario_module('mario_live_client').ClientError as exc:
                    raise ReplayError(str(exc)) from None

    async def sender():
        nonlocal close_requested, eos
        rate = audio.info['sample_rate']
        started_at = clock()
        sent_samples = 0
        async def pace():
            delay = started_at + sent_samples / rate - clock()
            if delay > 0:
                await sleep(delay)
        async def segment(pcm, counter):
            nonlocal sent_samples
            for offset in range(0, len(pcm), rate // 10 * 2):
                await pace()
                chunk = pcm[offset:offset + rate // 10 * 2]
                await send({'type': 'session.input_audio.append',
                            'audio': base64.b64encode(chunk).decode('ascii')})
                sent_samples += len(chunk) // 2
                manifest['counts'][counter] += len(chunk) // 2
            await pace()
        await segment(audio.pcm, 'input_sent_samples')
        eos = clock()
        manifest['timing']['input_eos_s'] = max(0, eos - origin)
        if client is None:
            await segment(b'\0' * (round(tail_s * rate) * 2), 'tail_sent_samples')
        else:
            client.input_finished()
            for _ in range(round(tail_s * 10)):
                await segment(bytes(rate // 10 * 2), 'tail_sent_samples')
                if (clock() - eos >= 5 and client.finished and client.accepted and nonsilent_after_ack
                        and last_nonsilent is not None and clock() - last_nonsilent >= 2):
                    break
            if not client.accepted:
                client.invalidate('tail-expired-' + client.status)
        close_requested = True
        await send({'type': 'session.close'})

    async def dialogue():
        nonlocal ws, verified, client, observer, protocol_tasks
        ws = await (connector or network_connect)(url, **options)
        if not insecure_test_tls and not allow_loopback_ws:
            manifest['tls']['server_identity'] = 'verified'
        transport = getattr(ws, 'transport', None)
        tls = transport.get_extra_info('ssl_object') if transport is not None else None
        if tls is not None:
            manifest['tls']['version'] = protocol_label(tls.version())
            cipher = tls.cipher()
            manifest['tls']['cipher'] = protocol_label(cipher[0]) if cipher else None
        start = {'type': 'session.start', 'session': {
            'model': MODEL, 'audio': {'format': {'type': 'audio/pcm', 'rate': audio.info['sample_rate']},
                                     'output': {'voice': VOICE}},
            'delegation': {'type': 'client'}, 'store': False}}
        if query_evidence:
            start['session']['query_evidence'] = QUERY_VERSION
        if mario_factory is not None:
            start['session']['instructions'] = MARIO_INSTRUCTIONS
        await send(start)
        ack_task = asyncio.create_task(receive_event(), name='live-replay-start-ack')
        protocol_tasks = (ack_task,)
        done, _ = await asyncio.wait((ack_task,), timeout=ACK_SECONDS)
        if not done:
            raise ReplayError('No session.started acknowledgement within 15 seconds.')
        event, _ = await ack_task
        manifest['session_echo'] = session_echo(event)
        verify_started(event, audio.info['sample_rate'], query_evidence=query_evidence)
        verified = True
        if query_evidence:
            manifest['query_evidence']['negotiated'] = QUERY_VERSION
            observer = mario_module('mario_live_client').QueryEvidence(event['session'].get('id'), audio.info['sample_rate'])
        if mario_factory is not None:
            MarioLiveClient = mario_module('mario_live_client').MarioLiveClient
            client = await MarioLiveClient.open(mario_factory, event['session'].get('id'), send,
                                               input_duration_ms=audio.info['duration_s'] * 1000, clock=clock,
                                               query_evidence=QUERY_VERSION, input_rate=audio.info['sample_rate'])
        manifest['timing']['start_ack_s'] = max(0, clock() - origin)
        receive_task = asyncio.create_task(receiver(), name='live-replay-receiver')
        send_task = asyncio.create_task(sender(), name='live-replay-sender')
        protocol_tasks = (ack_task, send_task, receive_task)
        try:
            done, _ = await asyncio.wait((send_task, receive_task), return_when=asyncio.FIRST_COMPLETED)
            if receive_task in done:
                await receive_task
            await asyncio.shield(send_task)
            done, _ = await asyncio.wait((receive_task,), timeout=CLOSE_SECONDS)
            if not done:
                raise ReplayError('No session.closed acknowledgement within 5 seconds; run is incomplete.')
            await receive_task
        finally:
            # Fence business identity BEFORE any awaited protocol unwind. A
            # cancelled sender/receiver may suppress cancellation while closing.
            if client is not None:
                client.invalidate(client.status)
            for task in protocol_tasks:
                if not task.done():
                    task.cancel()
            # The outer, shielded cleanup owner joins these tasks with a bound.

    try:
        await asyncio.wait_for(dialogue(), SESSION_SECONDS)
        if client is not None and (not client.accepted or not nonsilent_after_ack):
            raise ReplayError('Mario acceptance incomplete: need actual ASR/delegation, settled decision, commentary ACK and subsequent nonzero audio.')
        manifest['status'] = 'complete'
    except asyncio.CancelledError:
        manifest['status'], manifest['failure_kind'] = 'cancelled', 'CancelledError'
        raise
    except ReplayError:
        manifest['status'], manifest['failure_kind'] = 'failed', 'ReplayError'
        raise
    except Exception as exc:
        manifest['status'], manifest['failure_kind'] = 'failed', type(exc).__name__
        raise ReplayError('Network/session failed (' + type(exc).__name__ + '); no retry attempted. Check TLS trust, authentication and client dependency compatibility.') from None
    finally:
        if client is not None:
            client.invalidate(client.status)
        if query_evidence and observer is not None:
            observed = client.window if client is not None else observer
            manifest['query_evidence'].update(sources=observed.sources, status=observed.binding_status,
                        input_horizon=observed.horizon,
                        query_sha256=hashlib.sha256(observed.query.encode('utf-8')).hexdigest(),
                        query_chars=len(observed.query))
        for task in protocol_tasks:
            if not task.done():
                task.cancel()

        async def close_transport():
            await ws.close()
            # Public transport completion, when provided. This is not the
            # application session.closed ACK and cannot prove peer inference stopped.
            wait_closed = getattr(ws, 'wait_closed', None)
            if wait_closed is not None:
                await wait_closed()

        owned = list(protocol_tasks)
        client_close = None
        if client is not None:
            client_close = asyncio.create_task(client.close(), name='live-replay-client-close')
            owned.append(client_close)
        if ws is not None:
            owned.append(asyncio.create_task(close_transport(), name='live-replay-transport-close'))
        cleanup = asyncio.create_task(_drain_owned(owned, CLOSE_SECONDS, ignore_errors=protocol_tasks), name='live-replay-cleanup')
        (cleanup_failed, cleanup_pending, _), interrupted = await _await_cleanup(cleanup)
        client_cleanup_error = (client_close.exception() if client_close is not None
                                and client_close.done() and not client_close.cancelled() else None)
        if client is not None:
            manifest['mario'] = client.snapshot()
            manifest['mario']['protocol_cleanup_pending'] = cleanup_pending
            manifest['mario']['nonsilent_pcm_bytes_after_ack'] = nonsilent_after_ack
        if cleanup_failed:
            if manifest['status'] != 'cancelled':
                manifest['status'] = 'failed'
            manifest['failure_kind'] = 'CleanupError'
        if verified:
            with (run / 'response.wav').open('xb') as target:
                with wave.open(target, 'wb') as result:
                    result.setnchannels(1)
                    result.setsampwidth(2)
                    result.setframerate(audio.info['sample_rate'])
                    result.writeframes(output_pcm)
            manifest['response'] = {'path': 'response.wav', **load_wav(run / 'response.wav', response=True).info}
        write_manifest(run, manifest)
        if interrupted:
            raise asyncio.CancelledError
        if client_cleanup_error is not None:
            raise client_cleanup_error
        if cleanup_failed and manifest['failure_kind'] == 'CleanupError':
            raise ReplayError('Owned client/transport cleanup failed or exceeded its drain budget; run is incomplete.')
    return run


def validate_info(info, *, response=False):
    keys = {'sha256', 'pcm_sha256', 'file_bytes', 'samples', 'sample_rate',
            'channels', 'sample_width', 'duration_s'}
    if not isinstance(info, dict) or set(info) != keys:
        raise ReplayError('Manifest audio header fields are invalid.')
    for key in ('sha256', 'pcm_sha256'):
        if not isinstance(info[key], str) or not re.fullmatch('[0-9a-f]{64}', info[key]):
            raise ReplayError('Manifest requires SHA256 audio hashes.')
    if any(type(info[k]) is not int for k in ('file_bytes', 'samples', 'sample_rate', 'channels', 'sample_width')):
        raise ReplayError('Manifest audio counts must be integers.')
    rate, samples = info['sample_rate'], info['samples']
    if (rate not in (16000, 24000) or info['channels'] != 1 or info['sample_width'] != 2
            or not (0 if response else 1) <= samples <= (MAX_OUTPUT_BYTES if response else MAX_INPUT_BYTES) // 2
            or type(info['duration_s']) not in (int, float) or info['duration_s'] != samples / rate
            or info['file_bytes'] < samples * 2 + 44
            or info['file_bytes'] > (MAX_OUTPUT_BYTES + 44 if response else MAX_INPUT_BYTES)
            or (not response and samples / rate > MAX_INPUT_SECONDS)):
        raise ReplayError('Manifest audio format, size or duration is inconsistent.')


def inspect_run(run):
    """Validate local artifacts only. Hashes detect damage, not authenticity."""
    run = checked_path(run)
    manifest = parse_json(read_bounded(run / 'manifest.json', MAX_METADATA_BYTES))
    expected = {'schema', 'mode', 'status', 'input', 'config', 'counts', 'timing',
                'events', 'closed_ack', 'response', 'playback', 'failure_kind'}
    if (not isinstance(manifest, dict) or set(manifest) - {'query_evidence'} not in (expected, expected | {'tls', 'session_echo'}, expected | {'tls', 'session_echo', 'mario'}) or manifest['schema'] != SCHEMA
            or manifest['mode'] not in ('dry-run', 'run')
            or manifest['status'] not in ('dry-run', 'complete', 'failed', 'cancelled')
            or manifest['playback'] != 'unknown' or type(manifest['closed_ack']) is not bool):
        raise ReplayError('Unsupported or invalid replay manifest schema/state.')
    if (manifest['mode'] == 'run' and manifest['status'] == 'dry-run'
            or manifest['failure_kind'] is not None and
            (not isinstance(manifest['failure_kind'], str)
             or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}', manifest['failure_kind']))):
        raise ReplayError('Invalid manifest mode or failure metadata.')
    validate_info(manifest['input'])
    if 'tls' in manifest:
        tls = manifest['tls']
        if (manifest['mode'] != 'run' or not isinstance(tls, dict)
                or set(tls) != {'mode', 'encryption', 'server_identity', 'version', 'cipher'}
                or tls['mode'] not in ('strict', 'insecure-test', 'loopback-test')
                or tls['encryption'] != ('ws-loopback-only' if tls['mode'] == 'loopback-test' else 'wss-requested')
                or tls['server_identity'] not in
                (('loopback-literal-only',) if tls['mode'] == 'loopback-test' else
                 ('UNVERIFIED',) if tls['mode'] == 'insecure-test' else ('verification-required', 'verified'))
                or any(tls[k] is not None and protocol_label(tls[k]) is None for k in ('version', 'cipher'))
                or tls['mode'] == 'insecure-test' and manifest['input']['sha256'] not in (TEST_TLS_SHA256, MARIO_TEST_SHA256, SHORT_TEST_SHA256)
                or tls['mode'] == 'strict' and manifest['status'] == 'complete'
                and tls['server_identity'] != 'verified'):
            raise ReplayError('Invalid replay TLS policy/observation metadata.')
        echo = manifest['session_echo']
        if echo is not None:
            if (not isinstance(echo, dict) or set(echo) != {'model', 'format_type', 'sample_rate', 'voice'}
                    or any(echo[k] is not None and protocol_label(echo[k]) is None
                           for k in ('model', 'format_type', 'voice'))
                    or echo['sample_rate'] is not None and
                    (type(echo['sample_rate']) is not int or not 0 < echo['sample_rate'] <= 384000)):
                raise ReplayError('Invalid sanitized session echo metadata.')
    if 'mario' in manifest:
        receipt = manifest['mario']
        if (not isinstance(receipt, dict) or receipt.get('schema') != 'sophon-mario-live-client-v1'
                or receipt.get('authority') not in ('inferred-single-fixture; not semantic-commit', 'asr-only; not semantic-commit')
                or not isinstance(receipt.get('delegations'), list)):
            raise ReplayError('Invalid Mario client receipt.')
    config = manifest['config']
    if not isinstance(config, dict):
        raise ReplayError('Manifest configuration is invalid.')
    tail = config.get('tail_s')
    mario = config.get('delegation') == 'mario-client'
    validate_tail(tail, mario=mario)
    query_evidence = 'query_evidence' in manifest
    if query_evidence:
        evidence = manifest['query_evidence']
        if (not isinstance(evidence, dict) or set(evidence) != {'requested', 'negotiated', 'sources', 'query_sha256', 'query_chars', 'status', 'input_horizon'}
                or evidence['requested'] != QUERY_VERSION or evidence['negotiated'] not in (None, QUERY_VERSION)
                or evidence['status'] not in (None,'complete-through-input-horizon','empty','failed','cancelled','timeout','unavailable')
                or type(evidence['query_chars']) is not int or not 0 <= evidence['query_chars'] <= 16384
                or evidence['query_sha256'] is not None and not re.fullmatch(r'[0-9a-f]{64}', str(evidence['query_sha256']))
                or not isinstance(evidence['sources'], list) or len(evidence['sources']) > 8):
            raise ReplayError('Invalid bounded query evidence receipt.')
        horizon = evidence['input_horizon']
        if horizon is not None and (not isinstance(horizon, dict)
                or set(horizon) != {'input_samples','input_frames','asr_samples'}
                or any(type(v) is not int or not 0 <= v < 2**63 for v in horizon.values())):
            raise ReplayError('Invalid query horizon receipt.')
        for source in evidence['sources']:
            if (not isinstance(source, dict) or set(source) != {'source_id', 'revision', 'input_range', 'asr_range', 'text_sha256', 'piece_count'}
                    or not isinstance(source['source_id'], str) or not re.fullmatch(r'[A-Za-z0-9_:-]{1,128}', source['source_id'])
                    or type(source['revision']) is not int or source['revision'] != 1
                    or not re.fullmatch(r'[0-9a-f]{64}', str(source['text_sha256']))
                    or type(source['piece_count']) is not int or not 0 <= source['piece_count'] <= 16):
                raise ReplayError('Invalid source evidence receipt.')
            for key in ('input_range', 'asr_range'):
                value = source[key]
                if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int or v < 0 for v in value) or value[0] > value[1]:
                    raise ReplayError('Invalid source range receipt.')
    if config != new_manifest(Audio(b'', manifest['input']), manifest['mode'], tail, mario=mario, query_evidence=query_evidence)['config']:
        raise ReplayError('Unsupported replay configuration/version.')
    for group, names in (('counts', {'input_sent_samples', 'tail_sent_samples', 'delegations',
                                   'input_transcript_chars', 'output_transcript_chars'}),
                         ('timing', {'start_ack_s', 'input_eos_s', 'first_nonsilent_after_input_eos_s'})):
        values = manifest[group]
        if not isinstance(values, dict) or set(values) != names:
            raise ReplayError('Invalid manifest count/timing fields.')
        for value in values.values():
            if group == 'timing' and value is None:
                continue
            limit = SESSION_SECONDS + CLOSE_SECONDS if group == 'timing' else MAX_MESSAGE_BYTES * MAX_EVENTS
            if type(value) not in (int, float) or not 0 <= value <= limit:
                raise ReplayError('Invalid manifest numeric metadata.')
            if group == 'counts' and type(value) is not int:
                raise ReplayError('Manifest counts must be integers.')
    counts = manifest['counts']
    if (counts['input_sent_samples'] > manifest['input']['samples']
            or counts['tail_sent_samples'] > round(tail * manifest['input']['sample_rate'])):
        raise ReplayError('Sent sample counts exceed selected input/tail bounds.')
    events = manifest['events']
    if not isinstance(events, list) or len(events) > (4096 if mario else MAX_EVENTS):
        raise ReplayError('Invalid or excessive event metadata.')
    previous = 0
    for event in events:
        if (not isinstance(event, dict) or set(event) - {'type', 'at_s', 'audio_bytes', 'text_chars'}
                or not isinstance(event.get('type'), str) or event['type'] not in EVENT_TYPES | (QUERY_EVENTS if query_evidence else frozenset())
                or type(event.get('at_s')) not in (int, float)
                or not previous <= event['at_s'] <= SESSION_SECONDS + CLOSE_SECONDS):
            raise ReplayError('Invalid event metadata/order.')
        previous = event['at_s']
        for key in ('audio_bytes', 'text_chars'):
            if key in event and (type(event[key]) is not int or event[key] < 0):
                raise ReplayError('Invalid event payload length metadata.')
    response = manifest['response']
    names = {'manifest.json'}
    if response is not None:
        if not isinstance(response, dict) or response.get('path') != 'response.wav':
            raise ReplayError('Only the contained response.wav artifact is accepted.')
        info = {key: value for key, value in response.items() if key != 'path'}
        validate_info(info, response=True)
        actual = load_wav(run / 'response.wav', response=True).info
        if actual != info or actual['sample_rate'] != manifest['input']['sample_rate']:
            raise ReplayError('Response WAV hash, size or format does not match the manifest.')
        names.add('response.wav')
    actual_names = set()
    for entry in run.iterdir():
        if len(actual_names) >= 2 or entry.name not in names:
            raise ReplayError('Run directory must contain only its declared replay artifacts.')
        actual_names.add(entry.name)
    if actual_names != names:
        raise ReplayError('Run directory is missing a declared artifact.')
    if manifest['status'] == 'complete' and (not manifest['closed_ack'] or response is None):
        raise ReplayError('Complete replay requires session.closed and verified response WAV.')
    if manifest['mode'] == 'dry-run' and (events or response is not None or manifest['status'] != 'dry-run'):
        raise ReplayError('Offline dry-run cannot contain session artifacts.')
    return manifest


def summary(run, manifest):
    return {'run_dir': str(run), 'mode': manifest['mode'], 'status': manifest['status'],
            'sample_rate': manifest['input']['sample_rate'], 'samples': manifest['input']['samples'],
            'duration_s': manifest['input']['duration_s'], 'input_sha256': manifest['input']['sha256'],
            'response_samples': manifest['response']['samples'] if manifest['response'] else None,
            'events': len(manifest['events']), 'counts': manifest['counts'], 'playback': 'unknown',
            'tls': manifest.get('tls')}


def mario_module(name):
    """Load only this trusted sibling package, even under isolated Python -I."""
    import importlib
    import importlib.util
    root = Path(__file__).resolve().parent / 'sophon_live'
    package = 'live.sophon_live' if 'live.sophon_live' in sys.modules else 'sophon_live'
    if package not in sys.modules:
        spec = importlib.util.spec_from_file_location(package, root / '__init__.py', submodule_search_locations=[str(root)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[package] = module
        spec.loader.exec_module(module)
    if Path(sys.modules[package].__file__).resolve() != root / '__init__.py':
        raise ReplayError('Live client package name is bound to a different source.')
    return importlib.import_module(package + '.' + name)


async def run_mario_replay(audio, out, url, config_path, **kwargs):
    if not kwargs.get('query_evidence'):
        raise ReplayError('Mario requires --query-evidence-v1; legacy is record-only.')
    bridge = mario_module('mario_bridge')
    bindings = bridge.DevBindings.from_config(parse_json(read_bounded(config_path, 65536)))
    factory = await bridge.MarioFactory.open(bindings)
    try:
        return await run_replay(audio, out, url, mario_factory=factory, **kwargs)
    finally:
        close = asyncio.create_task(factory.close(), name='live-replay-factory-close')
        cleanup = asyncio.create_task(_drain_owned((close,), CLOSE_SECONDS), name='live-replay-factory-cleanup')
        (failed, _, _), interrupted = await _await_cleanup(cleanup)
        if interrupted:
            raise asyncio.CancelledError
        if failed:
            raise ReplayError('Mario factory cleanup failed or exceeded its drain budget; resources may remain pending.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', nargs='?', choices=('dry-run', 'run', 'inspect'), default='dry-run')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--wav', help='Explicit local mono PCM16 WAV at 16/24 kHz (no resampling)')
    inputs.add_argument('--case', help='Exact fixture ID from live/cases/cases.json')
    parser.add_argument('--out', help='Output parent; every invocation creates an exclusive run-UUID directory')
    parser.add_argument('--run-dir', help='Existing replay directory for offline inspect only')
    parser.add_argument('--url', help='Explicit wss://HOST[:PORT]/v1/live/sessions for run only')
    parser.add_argument('--allow-loopback-ws', action='store_true', help='TEST ONLY: credential-free ws on literal 127.0.0.1/[::1], never remote hosts')
    parser.add_argument('--token-env', help='Read a real optional bearer token from this environment variable')
    parser.add_argument('--ca-file', help='Trusted CA file; certificate/hostname checks stay enabled')
    parser.add_argument('--insecure-test-tls', action='store_true',
                        help='TEST ONLY, run with pinned nonsensitive fixture: TLS without server identity verification; no token/CA/private payload')
    parser.add_argument('--query-evidence-v1', action='store_true', help='Explicit default-off versioned ASR query evidence; no deployment authorization')
    parser.add_argument('--mario-config', help='Explicit isolated Mario client opt-in; external development bindings JSON')
    parser.add_argument('--test-fixture-receipt', help='Pinned external ownership receipt for generated test WAV (no arbitrary recordings)')
    parser.add_argument('--tail', type=float, default=5, help='Silence tail seconds, 0..15; Mario adaptive maximum 0..30 (default 5)')
    args = parser.parse_args(argv)
    try:
        if args.mode == 'inspect':
            if not args.run_dir or any((args.wav, args.case, args.out, args.url, args.token_env, args.ca_file, args.insecure_test_tls, args.mario_config, args.test_fixture_receipt, args.query_evidence_v1, args.allow_loopback_ws)):
                raise ReplayError('inspect requires only --run-dir; it never uses a server or credentials.')
            run = checked_path(args.run_dir)
            manifest = inspect_run(run)
        else:
            if not args.out or args.run_dir:
                raise ReplayError('dry-run/run require --out and a selected --wav or --case, not --run-dir.')
            if args.mode == 'dry-run' and (args.allow_loopback_ws or args.insecure_test_tls or any((args.url, args.token_env, args.ca_file))):
                raise ReplayError('Network options require explicit run mode; default mode is offline.')
            if args.mode == 'run' and not args.url:
                raise ReplayError('run requires an explicit --url; no endpoint or credentials are assumed.')
            path = select_wav(args.wav, args.case)
            audio = load_wav(path)
            if args.test_fixture_receipt and not args.insecure_test_tls:
                raise ReplayError('Fixture receipt is only for the explicit unverified test TLS mode.')
            if args.insecure_test_tls:
                verify_test_fixture(audio, args.test_fixture_receipt)
                if (audio.info['sha256'] == TEST_TLS_SHA256 and path != checked_path(Path(__file__).resolve().parent / 'cases/zh_chat1.wav')
                        or args.token_env is not None or args.ca_file is not None):
                    raise ReplayError('Test TLS requires exact pinned fixture and no credentials/CA.')
            if args.mario_config and not args.query_evidence_v1:
                raise ReplayError('Mario requires --query-evidence-v1; legacy is record-only.')
            if args.mode == 'run':
                runner = run_replay if not args.mario_config else run_mario_replay
                extra = {'config_path': args.mario_config} if args.mario_config else {}
                run = asyncio.run(runner(audio, args.out, args.url, **extra, token_env=args.token_env,
                                            ca_file=args.ca_file, tail_s=args.tail,
                                            insecure_test_tls=args.insecure_test_tls,
                                            nonsensitive_test=args.insecure_test_tls,
                                            test_fixture_receipt=args.test_fixture_receipt, query_evidence=args.query_evidence_v1,
                                            allow_loopback_ws=args.allow_loopback_ws))
            else:
                run = dry_run(audio, args.out, tail_s=args.tail, mario=bool(args.mario_config), query_evidence=args.query_evidence_v1)
            manifest = inspect_run(run)
        print(json.dumps(summary(run, manifest), ensure_ascii=True))
        return 0
    except (ReplayError, OSError) as exc:
        message = str(exc) if isinstance(exc, ReplayError) else 'Local file operation failed (' + type(exc).__name__ + ').'
        print('replay: ' + message, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('replay: cancelled; owned cleanup awaited, no retry attempted.', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
