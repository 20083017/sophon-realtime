#!/usr/bin/env python3
"""Explicit S2 Live diagnostic, forced local MOCK; no business engine.

Import, --help and default invocation perform no network operations. Only the
owned listener's one POST /run opens Live. Private result retains synthetic
ASR/task evidence, never PCM. S1 remains a separate comparison entrypoint.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import copy
from dataclasses import dataclass, fields
import hashlib
import json
from pathlib import Path
import ssl
import sys
import time
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # Trusted checkout only; supports -I execution.
from live import mario_model_process as core
from live.sophon_live.mario_live_client import QueryEvidence, ClientError, identifier

Error = core.DiagnosticError
replay = core.replay
SCHEMA = 'sophon-s2-model-diagnostic-v18'
CONTRACT = Path(__file__).with_name('fixtures') / 's2_vehicle_transport_v18.json'
CONTRACT_SHA256 = '124a5aad1b7354ea53dccb7c1485aecbab73a7a30465acdaca90a9d5efc63ccb'
VERSION = 'query_evidence_v1'
MAX_METADATA = 3 * 1024 * 1024
TOOL_CONTRACT = {
    'public_delegation': {'type': 'client'},
    'native_tool_shape': {'type': 'function', 'name': 'delegate', 'parameters': {
        'type': 'object', 'properties': {'task': {'type': 'string'}}, 'required': ['task']}},
    'terminal_fields': ['type', 'delegation_id', 'content', 'event_id'],
    'terminal_type': 'session.commentary.append', 'query_evidence': VERSION,
}



def load_contract():
    raw = replay.read_bounded(CONTRACT, 65536)
    if hashlib.sha256(raw).hexdigest() != CONTRACT_SHA256:
        raise Error('s2-source-contract-hash-mismatch')
    obj = replay.parse_json(raw)
    if (obj.get('schema') != 'sophon-s2-transport-fixture-v18' or obj.get('fictional') is not True
            or obj.get('front_must_not_receive_mock_fact_before_terminal') is not True
            or not obj['mock_reply']['response'].startswith('MOCK：')):
        raise Error('invalid-s2-source-contract')
    core.parse_completion(core.mock_envelope(content=json.dumps(obj['mock_reply'], ensure_ascii=False)))
    return obj


def live_endpoint(value, test_loopback):
    try:
        p = urlsplit(value)
        valid = (type(value) is str and all(32 < ord(c) < 127 for c in value)
                 and p.hostname and p.port != 0 and '@' not in p.netloc
                 and not p.query and not p.fragment and p.path == '/v1/live/sessions'
                 and (p.scheme == 'ws' and p.hostname in ('127.0.0.1', '::1') if test_loopback
                      else p.scheme == 'wss'))
    except (ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise Error('invalid-live-url')
    return value


@dataclass(frozen=True, repr=False)
class Config:
    live_url: str
    fixture_wav: str
    fixture_receipt: str | None = None
    protocol: str = 'live'
    mario_mode: str = 'mock'
    mario_model: str = 's2-fixture-mock'
    mario_base_url: str = 'http://127.0.0.1:1/v1'  # Never contacted.
    test_loopback: bool = False
    insecure_test_tls: bool = False
    nonsensitive_test: bool = True
    lease_s: float = 180
    session_s: float = 120
    tail_s: float = 5
    post_wait_s: float = 35
    model_timeout_s: float = 30

    def validate(self):
        for name in ('test_loopback', 'insecure_test_tls', 'nonsensitive_test'):
            if type(getattr(self, name)) is not bool:
                raise Error('invalid-boolean')
        live_endpoint(self.live_url, self.test_loopback)
        if (self.protocol != 'live' or self.mario_mode != 'mock'
                or self.mario_base_url != 'http://127.0.0.1:1/v1'
                or self.mario_model != 's2-fixture-mock'):
            raise Error('s2-requires-live-and-fixed-local-mock')
        if not self.nonsensitive_test or self.test_loopback and self.insecure_test_tls:
            raise Error('fixture-only-tls-policy')
        for name, low, high in (('lease_s', 1, 180), ('session_s', 1, 120), ('tail_s', 0, 10),
                                ('post_wait_s', .05, 40), ('model_timeout_s', .01, 30)):
            value = getattr(self, name)
            if type(value) not in (int, float) or not low <= value <= high:
                raise Error('invalid-time-bound')
        if self.session_s + 5 >= self.lease_s:
            raise Error('lease-must-allow-session-cleanup')
        return self

    @classmethod
    def load(cls, path):
        obj = replay.parse_json(replay.read_bounded(core.private_path(path), 65536))
        if type(obj) is not dict or set(obj) - {f.name for f in fields(cls)}:
            raise Error('invalid-config-fields')
        try:
            return cls(**obj).validate()
        except TypeError:
            raise Error('invalid-config-fields') from None

    def audio(self):
        contract = load_contract()
        audio = replay.load_wav(core.private_path(self.fixture_wav))
        if audio.info['sample_rate'] != 24000 or not 0 < audio.info['duration_s'] <= 15:
            raise Error('fixture-requires-at-most15s-mono24k-pcm16')
        if self.test_loopback and audio.info['sha256'] == core.LOOPBACK_SILENCE_SHA256:
            return audio  # Pinned100ms only; impossible to admit to nonloopback.
        if self.fixture_receipt is None:
            raise Error('s2-owned-fixture-receipt-required')
        receipt = replay.parse_json(replay.read_bounded(core.private_path(self.fixture_receipt), 16384))
        origin = receipt.get('origin') if type(receipt) is dict else None
        if (type(receipt) is not dict or receipt.get('schema') != 'sophon-s2-owned-fixture-v18'
                or receipt.get('owner') != 'html-v18-windows-s2' or receipt.get('nonsensitive') is not True
                or receipt.get('contract_sha256') != CONTRACT_SHA256
                or receipt.get('utterance_sha256') != core.digest(contract['question'])
                or receipt.get('audio') != audio.info or type(origin) is not dict
                or origin.get('method') != 'Windows System.Speech stock voice'
                or origin.get('cloud') is not False or origin.get('human_recording') is not False):
            raise Error('invalid-s2-owned-fixture-receipt')
        core.text(origin.get('voice'), 256, 'invalid-s2-fixture-voice')
        return audio

    def connection_options(self):
        options = dict(max_size=core.MAX_MESSAGE, max_queue=4, compression=None,
                       open_timeout=15, close_timeout=5, ping_timeout=15, proxy=None)
        if not self.test_loopback:
            context = ssl.create_default_context()
            if self.insecure_test_tls:
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            options['ssl'] = context
        return options


def session_start(contract):
    return {'type': 'session.start', 'session': {
        'model': 'gpt-live-1',
        'audio': {'format': {'type': 'audio/pcm', 'rate': 24000}, 'output': {'voice': 'marin'}},
        'delegation': {'type': 'client'}, 'query_evidence': VERSION, 'store': False,
        'instructions': (contract['confirmed_context'] +
            '这是无业务效果的虚构连线诊断。需要配置事实时，可委托业务助手查询，任务只描述查询需求；'
            '不要强制调用或循环调用。不要猜测配置。业务助手是MOCK，不是完整Mario业务引擎。'
            '仅使用收到的查询结果简短回答，并明确结果是模拟，不执行预约、脚本或设备操作。')}}


def safe_id(value):
    return value if identifier(value) else None


@dataclass(frozen=True)
class Job:
    delegation_id: str
    original_asr: str
    task: str
    generation: int


class Coordinator:
    """Pure selection; public delegation IDs are never native call IDs."""
    def __init__(self, fixture_samples=None):
        if fixture_samples is not None and (type(fixture_samples) is not int or fixture_samples <= 0):
            raise Error('invalid-fixture-sample-count')
        self.fixture_samples = fixture_samples
        self.session_id = None
        self.window = None
        self.job = None
        self.signature = None
        self.reserved = False
        self.failed = False
        self.generation = 0
        self.duplicates = 0
        self.delegations = 0
        self.commentary_id = None
        self.gateway_ack = False
        self.ack_event_id = None
        self.answer = ''

    def handshake(self, event, requested):
        session = event.get('session')
        if (event.get('type') != 'session.started' or type(session) is not dict
                or not identifier(session.get('id')) or session.get('status') != 'active'
                or session.get('object') != 'live.session'
                or not core.probe.requested_subset({k: requested[k] for k in
                    ('model', 'audio', 'delegation', 'query_evidence', 'store')}, session)):
            raise Error('live-session-capability-not-acknowledged')
        self.session_id = session['id']
        self.window = QueryEvidence(self.session_id, 24000)

    def fence(self):
        self.failed = True
        self.generation += 1

    def observe(self, ev):
        try:
            return self._observe(ev)
        except (ClientError, Error, KeyError, TypeError, AttributeError, ValueError):
            self.fence()
            raise Error('invalid-or-conflicting-live-event') from None

    def _empty_fixture_tail(self, ev):
        # Called only after QueryEvidence.complete validated identity, status,
        # zero pieces/hash and source coordinates. The admitted fixture stream
        # contains only zeros after fixture_samples; this is not a general rule
        # that empty ASR means no speech or that later input cannot fence a job.
        q = ev['query_evidence']
        source = q['source']
        bound = [self.window.observations[ref['source_id']]['source'] for ref in self.window.sources]
        horizon = self.window.horizon
        return (self.fixture_samples is not None and horizon is not None and bool(bound)
                and q['status'] == 'empty'
                and source['source_id'] not in {ref['source_id'] for ref in self.window.sources}
                and source['input_epoch'] > max(item['input_epoch'] for item in bound)
                and source['accepted_ns'] >= max(item['accepted_ns'] for item in bound)
                and source['input_range'][0] >= max(self.fixture_samples, horizon['input_samples'])
                and source['frame_range'][0] >= horizon['input_frames']
                and source['asr_range'][0] >= horizon['asr_samples'])

    def _observe(self, ev):
        if self.window is None:
            raise Error('handshake-required')
        if 'session_id' in ev and ev['session_id'] != self.session_id:
            raise Error('wrong-live-session')
        kind = ev['type']
        if kind == 'session.input_transcript.delta':
            changed = self.window.add(ev)
            if changed and self.reserved:
                self.fence()
            return 'query-delta' if changed else 'duplicate-query-delta'
        if kind == 'session.input_transcript.completed':
            changed = self.window.complete(ev)
            if changed and self.reserved:
                if self._empty_fixture_tail(ev):
                    return 'post-query-empty-fixture-tail'
                self.fence()
            return 'query-completed' if changed else 'duplicate-query-completed'
        if kind == 'session.delegation.created':
            self.delegations += 1
            delegation = ev.get('delegation')
            if (type(delegation) is not dict or not identifier(delegation.get('id'))
                    or delegation.get('type') != 'delegation' or delegation.get('target') != 'client'):
                raise Error('invalid-public-delegation')
            offset = ev.get('offset_ms')
            if type(offset) not in (int, float) or not 0 <= offset <= 120000:
                raise Error('invalid-delegation-offset')
            task = core.text(delegation.get('task'), 4096)
            payload = copy.deepcopy(delegation)
            q = payload.get('query_evidence')
            if type(q) is dict:
                q.pop('event_seq', None)
                q.pop('emitted_ns', None)
            signature = core.digest(json.dumps(payload, sort_keys=True, ensure_ascii=False))
            query = self.window.bind(ev)
            if self.signature is not None:
                if signature != self.signature:
                    raise Error('conflicting-public-delegation')
                self.duplicates += 1
                return 'duplicate-public-delegation'
            self.signature = signature
            if query is None:
                return 'query-snapshot-not-ready-no-dispatch'
            if set(self.window.observations) != {ref['source_id'] for ref in self.window.sources}:
                raise Error('stale-query-snapshot')
            self.job = Job(delegation['id'], query, task, self.generation)
            return 'validated-public-delegation'
        if kind == 'session.commentary.appended':
            if self.commentary_id is not None and ev.get('client_event_id') == self.commentary_id:
                if not self.gateway_ack:
                    self.gateway_ack = True
                    self.ack_event_id = safe_id(ev.get('event_id'))
                    self.answer = ''
                return 'matched-gateway-ack-only'
            return 'unmatched-gateway-ack'
        if kind == 'session.output_transcript.delta':
            value = core.text(ev.get('delta'), 16384)
            if self.gateway_ack:
                if len((self.answer + value).encode('utf-8')) > 16384:
                    raise Error('answer-observation-limit')
                self.answer += value
                return 'post-ack-answer-observation'
            return 'pre-ack-answer-not-accepted'
        if kind in ('session.closed', 'session.cancelled', 'session.delegation.cancelled', 'error',
                    'session.started'):
            self.fence()
            raise Error('closed-cancelled-or-session-changed')
        if kind == 'session.output_audio.delta':
            return 'audio-delivery-not-playback'
        return 'unknown-or-unselected-public-event'

    def reserve(self):
        if self.failed or self.reserved or self.job is None:
            return None
        self.reserved = True
        return self.job

    def valid(self, job):
        return (not self.failed and self.reserved and self.job == job
                and job.generation == self.generation)


def observes_fixture_fact(answer, contract):
    # Conservative fixture observation, not general semantic or attachment proof.
    # Merely repeating the question's optional/standard choices is not an answer.
    if any(term in answer for term in ('不确定', '无法确认', '无法确定', '不能确认', '不知道',
                                      '可能', '是否', '还是', '？', '?', '不是选配', '并非选配')):
        return False
    feature = contract['feature_alias']
    return any(feature + claim in answer for claim in
               ('是选配', '为选配', '属于选配', '是选装', '为选装', '需要选装', '不是标配，是选配'))


def first_missing(result):
    for key, boundary in (('handshake_validated', 'session.started/capability'),
                          ('public_delegation_observed', 'public-delegation-observation'),
                          ('query_validated', 'validated-query-evidence'),
                          ('mock_http_completed', 'mock-http-completion'),
                          ('terminal_sent', 'terminal-commentary'), ('gateway_ack', 'matched-gateway-ack')):
        if not result[key]:
            return boundary
    return 'native-attachment'  # Not established by ACK or a fact-bearing answer.


async def run_diagnostic(config, audio, *, input_source=None, event_observer=None):
    """One session, one genuine delegation, one MOCK HTTP POST, one terminal."""
    config.validate()
    if config.audio().info != audio.info or hashlib.sha256(audio.pcm).hexdigest() != audio.info['pcm_sha256']:
        raise Error('s2-audio-object-mismatch')
    contract = load_contract()
    start_event = session_start(contract)
    content = json.dumps(contract['mock_reply'], ensure_ascii=False)
    coord = Coordinator(fixture_samples=len(audio.pcm) // 2)
    model = core.ModelClient(config, mock_content=content)
    started = time.monotonic()
    tasks, ws = [], None
    changed = asyncio.Event()
    lock = asyncio.Lock()
    result = dict(schema=SCHEMA, protocol='live', status='failed', error=None,
                  diagnostic_only=True, business_admission=False, full_mario_engine=False,
                  contract_sha256=CONTRACT_SHA256, fixture=dict(audio.info),
                  utterance_sha256=core.digest(contract['question']), test_loopback=config.test_loopback,
                  sophon_identity=('loopback-test' if config.test_loopback else
                                   'UNVERIFIED' if config.insecure_test_tls else 'strict-TLS'),
                  mario_mode='mock', semantic_commit='UNVERIFIED', native_attachment='UNVERIFIED',
                  device_playback='UNVERIFIED', thinker_proposal='UNKNOWN',
                  handshake_validated=False, public_delegation_observed=False, query_validated=False,
                  mock_http_completed=False, terminal_sent=False, gateway_ack=False,
                  post_ack_known_fact_answer=False, input_sent_bytes=0, tail_sent_bytes=0,
                  output_audio_bytes=0, events_received=0, metadata_bytes=0, terminal_attempts=0,
                  upstream_connections=0, cleanup_pending=0, sophon_closed=True,
                  model_http_closed=True, mock_listener_closed=True, timeline=[],
                  requested_handshake_sha256=core.digest(json.dumps(start_event, sort_keys=True, ensure_ascii=False)),
                  tool_contract_sha256=core.digest(json.dumps(TOOL_CONTRACT, sort_keys=True)),
                  tool_contract_basis='local-inspected-gateway-shape; deployed-native-tool UNVERIFIED',
                  original_asr=None, proposed_task=None, observed_asr=[], observed_tasks=[])
    if config.fixture_receipt is not None:
        result['fixture_receipt_sha256'] = hashlib.sha256(replay.read_bounded(
            core.private_path(config.fixture_receipt), 16384)).hexdigest()
    result['fixture_provenance'] = ('loopback-pinned-silence' if config.test_loopback
        and audio.info['sha256'] == core.LOOPBACK_SILENCE_SHA256 else 'owned-stock-voice-receipt-bound')


    def trace(direction, ev):
        if event_observer is not None:
            event_observer(direction, ev)
        # Capture the raw public type BEFORE selection, including unknown types.
        kind = ev.get('type')
        entry = dict(direction=direction, type=(kind if identifier(kind) else 'invalid-type'),
                     elapsed_s=round(time.monotonic() - started, 6), disposition='not-selected-yet')
        for key in ('event_id', 'session_id', 'delegation_id', 'client_event_id'):
            if safe_id(ev.get(key)):
                entry[key] = ev[key]
        for key in ('offset_ms', 'start_ms', 'end_ms', 'timestamp'):
            value = ev.get(key)
            if type(value) in (int, float) and 0 <= value < 2**63:
                entry[key] = value
        if type(ev.get('session')) is dict and safe_id(ev['session'].get('id')):
            entry['session_id'] = ev['session']['id']
        if type(ev.get('delegation')) is dict:
            if safe_id(ev['delegation'].get('id')):
                entry['delegation_id'] = ev['delegation']['id']
            evidence = ev['delegation'].get('query_evidence')
        else:
            evidence = ev.get('query_evidence')
        if type(evidence) is dict:
            for key in ('event_seq', 'emitted_ns'):
                if type(evidence.get(key)) is int:
                    entry[key] = evidence[key]
            entry['query_evidence_present'] = True
            if safe_id(evidence.get('session_id')):
                entry['query_session_id'] = evidence['session_id']
            clock = evidence.get('clock')
            if type(clock) is dict:
                entry['clock'] = {k: v for k, v in clock.items() if
                    k in ('input_domain', 'asr_domain', 'unit') and safe_id(v) or
                    k in ('input_rate', 'asr_rate', 'origin') and type(v) is int and 0 <= v < 2**63}
            horizon = evidence.get('input_horizon')
            if type(horizon) is dict:
                entry['input_horizon'] = {k: v for k, v in horizon.items() if
                    k in ('input_samples', 'input_frames', 'asr_samples') and type(v) is int and 0 <= v < 2**63}
            source = evidence.get('source')
            if type(source) is dict:
                entry['source'] = {k: v for k, v in source.items() if
                    k == 'source_id' and safe_id(v) or
                    k == 'accepted_ns' and type(v) is int and 0 <= v < 2**63 or
                    k in ('input_range', 'frame_range', 'asr_range') and type(v) is list
                    and len(v) == 2 and all(type(i) is int and 0 <= i < 2**63 for i in v)}
        if len(result['timeline']) >= 4096:
            raise Error('live-event-limit')
        result['timeline'].append(entry)
        if direction == 'incoming':
            result['last_public_event'] = entry['type']
        metadata = {k: v for k, v in ev.items() if not (k == 'audio' or
                    kind == 'session.output_audio.delta' and k == 'delta')}
        result['metadata_bytes'] += len(json.dumps(metadata, ensure_ascii=False).encode('utf-8'))
        if result['metadata_bytes'] > MAX_METADATA:
            entry['disposition'] = 'metadata-limit-rejected'
            raise Error('live-metadata-limit')
        return entry

    async def send(ev, job=None):
        async with lock:
            if job is not None and not coord.valid(job):
                raise Error('stale-live-mock-completion')
            entry = trace('outgoing', ev)
            entry['disposition'] = 'send-attempt'
            await asyncio.wait_for(ws.send(json.dumps(ev, ensure_ascii=False)), 15)
            entry['disposition'] = 'sent'

    async def receive():
        raw = await ws.recv()
        ev = core.probe.decode_event(raw)
        result['events_received'] += 1
        entry = trace('incoming', ev)
        if ev['type'] == 'session.output_audio.delta':
            try:
                pcm = base64.b64decode(ev.get('delta'), validate=True)
            except (ValueError, TypeError):
                entry['disposition'] = 'invalid-audio-rejected'
                raise Error('invalid-live-output-pcm') from None
            result['output_audio_bytes'] += len(pcm)
            if len(pcm) % 2 or result['output_audio_bytes'] > core.MAX_OUTPUT:
                raise Error('live-output-pcm-limit')
        return ev, entry

    async def sender():
        due = time.monotonic()
        async for chunk, tail in core.input_chunks(audio, config.tail_s, input_source):
            await send({'type': 'session.input_audio.append', 'audio': base64.b64encode(chunk).decode('ascii')})
            result['tail_sent_bytes' if tail else 'input_sent_bytes'] += len(chunk)
            due += len(chunk) / 48000
            await asyncio.sleep(max(0, due - time.monotonic()))
        changed.set()

    async def receiver():
        while True:
            ev, entry = await receive()
            asr_record = task_record = None
            if ev['type'] == 'session.delegation.created':
                result['public_delegation_observed'] = True
                payload = ev.get('delegation')
                task = payload.get('task') if type(payload) is dict else None
                if type(task) is str and len(result['observed_tasks']) < 2:
                    try:
                        task_record = dict(task=core.text(task, 4096),
                            delegation_id=safe_id(payload.get('id')), validated=False)
                        result['observed_tasks'].append(task_record)
                    except Error:
                        pass
            if ev['type'] == 'session.input_transcript.delta':
                value = ev.get('delta')
                if type(value) is str:
                    try:
                        bounded = core.text(value, 1536)
                        if sum(len(x['text'].encode('utf-8')) for x in result['observed_asr']) + len(bounded.encode('utf-8')) <= 16384:
                            asr_record = dict(text=bounded, event_id=safe_id(ev.get('event_id')), validated=False)
                            result['observed_asr'].append(asr_record)
                    except Error:
                        pass
            try:
                entry['disposition'] = coord.observe(ev)
                if asr_record is not None:
                    asr_record['validated'] = True
                if task_record is not None:
                    task_record['validated'] = coord.job is not None
            except Error:
                entry['disposition'] = 'rejected-and-fenced'
                raise
            result['gateway_ack'] = coord.gateway_ack
            result['ack_event_id'] = coord.ack_event_id
            if coord.gateway_ack:
                result['post_ack_known_fact_answer'] = observes_fixture_fact(coord.answer, contract)
            changed.set()

    job, model_task = None, None
    try:
        async with asyncio.timeout(config.session_s):
            await model.__aenter__()
            await model.prepare()
            result['upstream_connections'] = 1
            ws = await asyncio.wait_for(core.connect_upstream(config.live_url, **config.connection_options()), 15)
            result['sophon_closed'] = False
            await send(start_event)
            ev, entry = await asyncio.wait_for(receive(), 15)
            # Retain actual selected returned fields even when negotiation fails.
            # Do not synthesize the missing capability from the requested start.
            actual = ev.get('session')
            result['observed_handshake'] = {'type': ev['type'], 'event_id': safe_id(ev.get('event_id')),
                'session': ({k: copy.deepcopy(actual[k]) for k in
                    ('id', 'object', 'status', 'model', 'audio', 'delegation', 'query_evidence', 'store')
                    if k in actual} if type(actual) is dict else None)}
            try:
                coord.handshake(ev, start_event['session'])
            except Error:
                entry['disposition'] = 'handshake-rejected-no-audio'
                raise
            entry['disposition'] = 'handshake-capability-validated'
            result['handshake_validated'] = True
            result['public_session_id'] = coord.session_id
            result['acknowledged_handshake'] = {k: copy.deepcopy(start_event['session'][k]) for k in
                ('model', 'audio', 'delegation', 'query_evidence', 'store')}
            result['acknowledged_handshake'].update(id=coord.session_id, object='live.session', status='active')
            result['acknowledged_handshake_sha256'] = core.digest(json.dumps(
                result['acknowledged_handshake'], sort_keys=True, ensure_ascii=False))
            if event_observer is not None:
                event_observer('ready', ev)
            reader = asyncio.create_task(receiver(), name='s2-receiver')
            stream = asyncio.create_task(sender(), name='s2-audio')
            tasks.extend((reader, stream))
            deadline = time.monotonic() + audio.info['duration_s'] + config.tail_s + config.post_wait_s
            while time.monotonic() < deadline:
                if reader.done():
                    reader.result()
                if stream.done():
                    stream.result()
                if job is not None and not coord.valid(job):
                    raise Error('stale-or-cancelled-live-delegation')
                if job is None:
                    job = coord.reserve()
                    if job is not None:
                        if coord.window.horizon['input_samples'] > (result['input_sent_bytes'] + result['tail_sent_bytes']) // 2:
                            raise Error('query-horizon-exceeds-sent-audio')
                        result.update(query_validated=True, original_asr=job.original_asr, proposed_task=job.task,
                                      public_delegation_id=job.delegation_id,
                                      query_authority=coord.window.authority, query_sources=coord.window.sources,
                                      query_input_horizon=coord.window.horizon, query_clock=coord.window.clock,
                                      query_sha256=core.digest(job.original_asr), task_sha256=core.digest(job.task))
                        model_task = asyncio.create_task(model.complete(job), name='s2-mock-http')
                        tasks.append(model_task)
                if model_task is not None and model_task.done():
                    parsed = model_task.result()
                    model_task = None
                    result['mock_http_completed'] = True
                    await asyncio.sleep(0)
                    if reader.done():
                        reader.result()
                    if not coord.valid(job):
                        raise Error('stale-live-mock-completion')
                    coord.commentary_id = 's2_' + uuid.uuid4().hex
                    terminal = dict(type='session.commentary.append', delegation_id=job.delegation_id,
                                    content=parsed.response, event_id=coord.commentary_id)
                    result['commentary_event_id'] = coord.commentary_id
                    result['terminal_content_sha256'] = core.digest(parsed.response)
                    result['terminal_attempts'] += 1
                    await send(terminal, job)
                    result['terminal_sent'] = True
                if result['post_ack_known_fact_answer'] and stream.done():
                    result['status'] = 'observed-mock-roundtrip'
                    break
                changed.clear()
                wake = asyncio.create_task(changed.wait(), name='s2-event')
                try:
                    watched = [wake, reader]
                    if not stream.done():
                        watched.append(stream)
                    if model_task is not None:
                        watched.append(model_task)
                    await asyncio.wait(watched, timeout=max(0, deadline - time.monotonic()),
                                       return_when=asyncio.FIRST_COMPLETED)
                finally:
                    wake.cancel()
                    await asyncio.gather(wake, return_exceptions=True)
            if result['status'] == 'failed':
                result['status'] = ('no-public-delegation' if not coord.delegations else 'incomplete-mock-roundtrip')
    except asyncio.CancelledError:
        coord.fence()
        raise
    except Error as exc:
        result['error'] = str(exc)
    except (core.probe.ProbeError, replay.ReplayError):
        result['error'] = 'invalid-live-protocol'
    except TimeoutError:
        result['error'] = 'session-or-transport-timeout'
    except Exception:
        result['error'] = 'transport-or-process-failure'
    finally:
        coord.fence()
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 5)
            except TimeoutError:
                result['error'] = 'task-cleanup-timeout'
        if ws is not None:
            try:
                await asyncio.wait_for(ws.close(), 5)
                result['sophon_closed'] = True
            except Exception:
                result['error'] = 'transport-cleanup-failure'
        if model.session is not None:
            try:
                await asyncio.wait_for(model.__aexit__(None, None, None), 5)
            except Exception:
                result['error'] = 'model-cleanup-failure'
        result['model_http_closed'] = model.session is None or model.session.closed
        result['mock_listener_closed'] = model.runner is None or not model.runner.sites
        result['cleanup_pending'] = sum(not t.done() for t in tasks) + sum(not result[k] for k in
            ('sophon_closed', 'model_http_closed', 'mock_listener_closed'))
        result.update(model_counts=dict(model.counts), duplicate_delegations=coord.duplicates,
                      elapsed_s=round(time.monotonic() - started, 6),
                      query_binding_status=coord.window.binding_status if coord.window else None)
        result['post_ack_answer_transcript'] = coord.answer
        result['post_ack_answer_sha256'] = core.digest(coord.answer)
        result['first_unverified_boundary'] = first_missing(result)
        result['answer_observation_boundary'] = ('observed-after-matched-ack' if result['post_ack_known_fact_answer']
                                                  else 'UNVERIFIED')
        if result['error'] or result['cleanup_pending']:
            result['status'] = 'failed'
        if event_observer is not None:
            event_observer('closed', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true', help='start the explicit one-run loopback control listener')
    parser.add_argument('--config', help='private S2 JSON config outside checkout')
    parser.add_argument('--out', help='new private task-owned artifact directory; must not exist')
    args = parser.parse_args(argv)
    if not args.serve:
        if args.config or args.out:
            parser.error('--config/--out require --serve; no network action performed')
        print(json.dumps(dict(schema=SCHEMA, status='offline', network_connections=0)))
        return 0
    if not args.config or not args.out:
        parser.error('--serve requires --config and --out')
    try:
        config = Config.load(args.config)
        asyncio.run(core.serve(config, args.out, diagnostic=run_diagnostic, schema=SCHEMA))
        return 0  # Lifecycle only; private result owns roundtrip outcome.
    except KeyboardInterrupt:
        return 130
    except Exception:
        print('s2-diagnostic: invalid configuration, resource, or process failure', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
