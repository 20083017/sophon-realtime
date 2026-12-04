#!/usr/bin/env python3
"""Opt-in two-input native-gateway diagnostic with a CLOSED MOCK Mario owner.

Import/default/--help allocate no network or model. S2 requires the explicit
private producer witness; it never invents public response.done or attachment.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import copy
from dataclasses import dataclass, field, fields
import hashlib
import json
import logging
from pathlib import Path
import platform
import sys
import time
from urllib.parse import urlsplit
import uuid
from typing import Awaitable, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # Trusted checkout only; also supports -I.
from live import realtime_probe as probe
from live.sophon_live.mario_live_client import ClientError, QueryEvidence, QUERY_VERSION
from live.sophon_live import observation as obs
from live.sophon_live.mario_mock import Admission, MockError, MockMario, bounded_text, digest, token
from live.sophon_live.mario_pending import (
    Clock, ClosedSpeechSink, MockWork, PendingError, PendingMockOperation,
)

replay = probe.replay
SCHEMA = 'sophon-mario-multiturn-v1'
CONFIG_SCHEMA = 'sophon-mario-multiturn-config-v1'
MANIFEST_SCHEMA = 'sophon-multiturn-audio-v1'
MAX_JSON = 65536
MAX_EVENTS = 4096
MAX_OUTPUT = 32 * 1024 * 1024
TURN_IDS = ('hello', 'get_car')
ROLES = ('greeting', 'vehicle-query')


class Error(ValueError):
    """Fixed safe codes, never private paths, transcripts or remote payloads."""


def require(value, code):
    if not value:
        raise Error(code)


def sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def private_path(value, root=None):
    require(isinstance(value, (str, Path)), 'invalid-private-path')
    path = Path(value)
    require(path.is_absolute(), 'absolute-private-path-required')
    try:
        path = replay.checked_path(path)
    except (OSError, replay.ReplayError):
        raise Error('linked-or-invalid-private-path') from None
    require(not path.is_relative_to(ROOT), 'private-artifacts-outside-checkout-required')
    if root is not None:
        require(path != root and path.is_relative_to(root), 'private-artifact-root-escape')
    return path


def read_json(path, *, expected_sha=None):
    try:
        raw = replay.read_bounded(path, MAX_JSON)
        require(expected_sha is None or hashlib.sha256(raw).hexdigest() == expected_sha, 'metadata-hash-mismatch')
        obj = replay.parse_json(raw)
    except (OSError, replay.ReplayError):
        raise Error('invalid-or-oversize-json') from None
    require(type(obj) is dict, 'json-object-required')
    return obj


def endpoint(value, protocol):
    try:
        p = urlsplit(value)
        valid = (type(value) is str and all(33 <= ord(c) <= 126 for c in value)
                 and p.scheme == 'ws' and p.hostname in ('127.0.0.1', '::1')
                 and p.port is not None and 1 <= p.port <= 65535
                 and '@' not in p.netloc and '?' not in value and '#' not in value
                 and p.path == ('/v1/realtime' if protocol == 's1' else '/v1/live/sessions'))
    except (ValueError, TypeError, AttributeError):
        valid = False
    require(valid, 'literal-loopback-protocol-url-required')
    return value


@dataclass(frozen=True, repr=False)
class TurnAudio:
    turn_id: str
    role: str
    audio: object
    source_sha256: str
    wav: Path


@dataclass(frozen=True, repr=False)
class Config:
    protocol: str
    ws_url: str
    artifact_root: str
    audio_manifest: str
    audio_manifest_sha256: str
    deployment_binding: str
    deployment_binding_sha256: str
    schema: str = CONFIG_SCHEMA
    session_s: float = 120
    first_wait_s: float = 30
    tail_s: float = 5
    post_wait_s: float = 40
    observation_config: str | None = None
    observation_config_sha256: str | None = None
    pending_mock: bool = False

    @classmethod
    def from_file(cls, path):
        obj = read_json(private_path(path))
        require(set(obj) <= {f.name for f in fields(cls)}, 'unknown-config-field')
        require(obj.get('schema') == CONFIG_SCHEMA, 'explicit-config-schema-required')
        try:
            config = cls(**obj)
        except TypeError:
            raise Error('invalid-config-fields') from None
        config.validate()
        return config

    def check_bounds(self):
        require(type(self.pending_mock) is bool, 'invalid-pending-opt-in')
        require(self.schema == CONFIG_SCHEMA and self.protocol in ('s1', 's2'), 'invalid-config-schema-or-protocol')
        endpoint(self.ws_url, self.protocol)
        for key, lo, hi in (('session_s', 1, 120), ('first_wait_s', .1, 30),
                            ('tail_s', 0, 10), ('post_wait_s', .1, 40)):
            value = getattr(self, key)
            require(type(value) in (int, float) and lo <= value <= hi, 'invalid-time-budget')
        require(abs(self.tail_s * 10 - round(self.tail_s * 10)) < 1e-6, 'tail-must-use-100ms-frames')
        return self

    def validate(self):
        self.check_bounds()
        root = private_path(self.artifact_root)
        require(root.is_dir(), 'artifact-root-required')
        require((self.observation_config is None) == (self.observation_config_sha256 is None)
                and (self.observation_config is None or self.protocol == 's2'), 'invalid-witness-config-selection')
        require(sha(self.audio_manifest_sha256) and sha(self.deployment_binding_sha256), 'metadata-pin-required')
        private_path(self.audio_manifest, root)
        binding = read_json(private_path(self.deployment_binding), expected_sha=self.deployment_binding_sha256)
        key = 'realtime_ws_url' if self.protocol == 's1' else 'live_ws_url'
        require(binding.get('role') == 'sophon-deployment' and binding.get(key) == self.ws_url,
                'selected-deployment-binding-mismatch')
        return self

    def load_audio(self):
        self.validate()
        root = private_path(self.artifact_root)
        manifest = read_json(private_path(self.audio_manifest, root), expected_sha=self.audio_manifest_sha256)
        require(set(manifest) == {'schema', 'origin', 'artifact_root', 'turns'}
                and manifest['schema'] == MANIFEST_SCHEMA and manifest['origin'] == 'user-provided-private'
                and manifest['artifact_root'] == str(root), 'invalid-audio-manifest')
        turns = manifest['turns']
        require(type(turns) is list and len(turns) == 2, 'exactly-two-ordered-turns-required')
        loaded = []
        for row, turn_id, role in zip(turns, TURN_IDS, ROLES):
            require(type(row) is dict and set(row) == {'turn_id','role','source','wav','audio'}
                    and row['turn_id'] == turn_id and row['role'] == role, 'invalid-turn-order-or-shape')
            source = row['source']
            require(type(source) is dict and set(source) == {'name','sha256','file_bytes'}, 'invalid-source-shape')
            name = source['name']
            require(bounded_text(name, 256), 'invalid-source-name')
            require(type(name) is str and 0 < len(name.encode('utf-8')) <= 256
                    and name not in ('.','..') and not any(c in name for c in '/\\:\x00')
                    and all(ord(c) >= 32 for c in name) and sha(source['sha256'])
                    and type(source['file_bytes']) is int and 1 <= source['file_bytes'] <= 32*1024*1024,
                    'invalid-source-provenance')
            wav = private_path(row['wav'], root)
            try:
                audio = replay.load_wav(wav)
            except (OSError, replay.ReplayError):
                raise Error('invalid-derived-wav') from None
            info = row['audio']
            require(type(info) is dict and set(info) == set(audio.info)
                    and all(type(info[k]) is type(v) and info[k] == v for k,v in audio.info.items())
                    and info['sample_rate'] == 24000 and 0 < info['duration_s'] <= 15,
                    'derived-audio-metadata-mismatch')
            loaded.append(TurnAudio(turn_id, role, audio, source['sha256'], wav))
        require(loaded[0].wav != loaded[1].wav, 'distinct-turn-artifacts-required')
        return tuple(loaded)


    def load_witness(self):
        if self.protocol != 's2' or self.observation_config is None:
            return None
        require(sha(self.observation_config_sha256), 'witness-config-pin-required')
        config = obs.Config.from_file(private_path(self.observation_config, private_path(self.artifact_root)),
                                     self.observation_config_sha256)
        require(config.artifact_root == str(private_path(self.artifact_root)), 'witness-root-mismatch')
        return obs.Reader(config)

    def prepare(self):
        """Bounded disk validation belongs outside the async transport lifetime."""
        return PreparedRun(self, self.load_audio(), self.load_witness())


@dataclass(frozen=True, repr=False)
class PreparedRun:
    config: Config
    turns: tuple[TurnAudio, ...]
    witness: obs.Reader | None = None


@dataclass(frozen=True, repr=False)
class PendingHooks:
    """Explicit SYNTHETIC offline injection; never sourced from wire/config text.

    Stage callbacks run in the diagnostic owner, while its receiver stays live.
    They may drive trusted dispositions/gates, not launch unowned tasks. The
    work callback receives only the admitted request and CLOSED commit closure.
    """
    work: MockWork | None = None
    clock: Clock | None = None
    speech_sink: ClosedSpeechSink | None = None
    on_stage: Callable[[str, PendingMockOperation], Awaitable[None]] | None = None


def start_event(protocol):
    instructions = ('用中文简短回应。问候不需要业务助手。仅当当前用户确实请求车辆查询或业务帮助时，'
                    '才可提交简短task给业务助手，不要强制调用或循环调用。业务助手是MOCK，'
                    '返回结果必须明确说明模拟；不得声称查询真实车辆或执行了真实车辆、预约、设备操作。')
    if protocol == 's1':
        ev = probe.asr_session_update()
        ev['session'].update(instructions=instructions, tools=[{
            'type':'function', 'name':'mario_request', 'description':'无外部效果的MOCK车辆查询工作流。',
            'parameters':{'type':'object','properties':{'task':{'type':'string','maxLength':4096}},
                          'required':['task'],'additionalProperties':False}}], tool_choice='auto')
        return ev
    return {'type':'session.start','session':{
        'model':'gpt-live-1', 'audio':{'format':{'type':'audio/pcm','rate':24000},'output':{'voice':'marin'}},
        'delegation':{'type':'client'},'query_evidence':QUERY_VERSION,'store':False,'instructions':instructions}}


@dataclass(repr=False)
class TurnState:
    audio: TurnAudio
    input_start: int
    input_end: int
    stream_end: int
    frame_start: int
    frame_end: int
    generation: int
    source_ids: list = field(default_factory=list)
    user_item: str | None = None
    stopped: bool = False
    original: str | None = None
    response_ids: list = field(default_factory=list)
    response_observed: bool = False
    response_completed: bool = False
    sent: bool = False
    sent_samples: int = 0
    sent_frames: int = 0
    vad_start_ms: int | None = None
    vad_end_ms: int | None = None
    proposals_observed: int = 0


@dataclass(frozen=True, repr=False)
class Job:
    admission: Admission
    response_id: str | None
    function_item_id: str | None
    signature: str


class Conversation:
    """Explicit input ranges, never latest-ASR selection.

    Starting an input is not response finality. S1 uses its public response
    owner; opt-in S2 uses separate actual-producer metadata, never a time join.
    """
    def __init__(self, protocol, session_id, turns, tail_s):
        require(protocol in ('s1','s2') and token(session_id), 'invalid-conversation')
        require(tuple(t.turn_id for t in turns) == TURN_IDS, 'invalid-conversation-turns')
        self.protocol, self.session_id, self.turns, self.tail_s = protocol, session_id, turns, tail_s
        self.states = []
        self.generation, self.failed, self.job = 0, False, None
        self.responses = {}
        self.user_owners, self.source_owners = {}, {}
        self.window = QueryEvidence(session_id, 24000) if protocol == 's2' else None
        self.mock = MockMario(session_id)
        self.duplicates = 0
        self.terminal_sent, self.ack, self.answer_observed = False, False, False
        self.commentary_id = None
        self.continuation_id = None
        self.marker = {'multiturn_correlation':uuid.uuid4().hex}
        self.s2_unjoined_output = False
        self.output_text_bytes = 0
        self.witness = None
        self.public_observations = {}

    @property
    def current(self):
        require(bool(self.states), 'turn-not-started')
        return self.states[-1]

    def begin_turn(self):
        require(not self.failed and len(self.states) < 2, 'cannot-start-turn')
        if self.states:
            require(self.current.sent and self.current.original is not None, 'previous-input-incomplete')
        offset = self.states[-1].stream_end if self.states else 0
        frame = self.states[-1].frame_end if self.states else 0
        audio = self.turns[len(self.states)]
        size = audio.audio.info['samples']
        tail_samples = round(self.tail_s * 24000)
        count = (size + 2399)//2400 + round(self.tail_s*10)
        self.generation += 1
        state = TurnState(audio, offset, offset+size, offset+size+tail_samples, frame, frame+count, self.generation)
        self.states.append(state)
        return state

    def fence(self):
        self.failed = True
        self.generation += 1

    def valid(self, job):
        return (not self.failed and self.job is job and job.admission.generation == self.generation
                and self.current.audio.turn_id == job.admission.turn_id)

    def observe(self, ev):
        try:
            require(not self.failed, 'conversation-invalidated')
            require('session_id' not in ev or ev['session_id'] == self.session_id, 'wrong-session')
            kind = ev['type']
            if kind in ('error','response.cancelled','conversation.item.deleted','input_audio_buffer.cleared',
                        'session.cancelled','session.closed','session.delegation.cancelled',
                        'session.started','session.created','session.updated'):
                raise Error('cancelled-closed-or-session-changed')
            return self._s1(ev) if self.protocol == 's1' else self._s2(ev)
        except (Error, ClientError, replay.ReplayError, KeyError, TypeError, AttributeError, ValueError):
            self.fence()
            raise Error('invalid-conflicting-or-stale-event') from None

    def _s1(self, ev):
        kind, state = ev['type'], self.current
        if kind == 'input_audio_buffer.speech_started':
            item, ms = ev.get('item_id'), ev.get('audio_start_ms')
            require(token(item) and item not in self.user_owners and state.user_item is None,
                    'ambiguous-user-item')
            require(type(ms) is int and state.input_start*1000//24000 <= ms
                    < (state.input_end*1000+23999)//24000, 'speech-outside-input')
            state.user_item = item
            state.vad_start_ms = ms
            self.user_owners[item] = state
        elif kind == 'input_audio_buffer.speech_stopped':
            ms = ev.get('audio_end_ms')
            require(ev.get('item_id') == state.user_item and not state.stopped
                    and type(ms) is int and state.input_start*1000//24000 < ms
                    <= (state.stream_end*1000+23999)//24000, 'invalid-speech-stop')
            state.stopped = True
            state.vad_end_ms = ms
        elif kind == 'conversation.item.input_audio_transcription.completed':
            require(ev.get('item_id') == state.user_item and type(ev.get('content_index')) is int
                    and ev['content_index'] == 0 and bounded_text(ev.get('transcript'), 16384), 'invalid-asr')
            require(state.original in (None, ev['transcript']), 'conflicting-asr')
            state.original = ev['transcript']
            state.source_ids = [state.user_item]
        elif kind == 'response.created':
            response = ev['response']; rid = response.get('id')
            require(token(rid) and rid not in self.responses and len(self.responses) < 64, 'invalid-response-id')
            require(state.user_item is not None, 'unsourced-response')
            matched = self.terminal_sent and response.get('metadata') == self.marker
            if matched:
                require(self.continuation_id is None and rid != self.job.response_id, 'ambiguous-continuation')
                self.continuation_id = rid
            self.responses[rid] = {'owner':state, 'done':False, 'text':False, 'audio':False, 'continuation':matched}
            state.response_ids.append(rid)
        elif kind in ('response.output_audio_transcript.delta','response.output_audio.delta'):
            rid = ev.get('response_id'); owner = self.responses.get(rid)
            require(owner is not None and not owner['done'], 'unowned-or-late-response-output')
            require(owner['owner'] is state, 'late-prior-turn-output')
            if kind.endswith('transcript.delta'):
                require(bounded_text(ev.get('delta'), 16384), 'invalid-output-text')
                self.output_text_bytes += len(ev['delta'].encode('utf-8'))
                require(self.output_text_bytes <= 65536, 'output-text-limit')
                owner['text'] = True
                if owner['continuation']:
                    self.answer_observed = True
            else:
                owner['audio'] = True
            state.response_observed = True
        elif kind == 'response.done':
            response = ev['response']; owner = self.responses.get(response.get('id'))
            require(owner is not None and not owner['done'] and response.get('status') == 'completed',
                    'unowned-or-failed-response-completion')
            owner['done'] = True
            if owner['owner'] is state and owner['text']:
                state.response_completed = True
        elif kind == 'response.function_call_arguments.done':
            state.proposals_observed += 1
            rid, cid, item = (ev.get(k) for k in ('response_id','call_id','item_id'))
            require(all(token(v) for v in (rid,cid,item)) and ev.get('name') == 'mario_request', 'invalid-call')
            require(rid in self.responses and self.responses[rid]['owner'] is state
                    and item not in self.user_owners, 'unowned-call')
            require(type(ev.get('arguments')) is str and len(ev['arguments'].encode('utf-8')) <= 16384,
                    'invalid-call-arguments')
            args = replay.parse_json(ev['arguments'])
            require(type(args) is dict and set(args) == {'task'} and bounded_text(args['task'],4096), 'invalid-task')
            signature = digest(json.dumps([cid,rid,item,args],sort_keys=True))
            require(not self.responses[rid]['done'] or self.job is not None and self.job.signature == signature,
                    'new-call-after-response-completion')
            return self._admit(cid, args['task'], rid, item, signature)
        return kind

    def _source_owner(self, source):
        lo, hi = source['input_range']
        f, g = source['frame_range']
        sid = source['source_id']
        owners = []
        for i, s in enumerate(self.states):
            floor = self.states[i-1].input_end if i else s.input_start
            frame_floor = (self.states[i-1].frame_start +
                           (self.states[i-1].audio.audio.info['samples']+2399)//2400) if i else s.frame_start
            if (floor <= lo <= hi <= s.stream_end and frame_floor <= f <= g <= s.frame_end
                    and (hi > s.input_start or lo == hi == s.stream_end)):
                owners.append(s)
        require(len(owners) == 1, 'source-crosses-inputs-or-outside-stream')
        state = owners[0]
        require(self.source_owners.get(sid, state) is state, 'source-owner-changed')
        require(state.sent or (hi <= state.input_start + state.sent_samples
                               and g <= state.frame_start + state.sent_frames), 'source-ahead-of-sent-input')
        self.source_owners[sid] = state
        return state

    def _s2(self, ev):
        kind = ev['type']
        if kind in ('session.input_transcript.delta','session.input_transcript.completed','session.delegation.created'):
            require(ev.get('event_id') not in self.public_observations, 'public-event-id-collision')
        if kind in ('session.input_transcript.delta','session.input_transcript.completed'):
            changed = self.window.add(ev) if kind.endswith('.delta') else self.window.complete(ev)
            q = ev['query_evidence']; source = q['source']
            owner = self._source_owner(source)
            record = self.window.observations[source['source_id']]
            if not changed:
                return 'duplicate-source-event'
            # Only exact owned, generated zero-tail ranges may arrive late.
            zero_tail = (owner.input_end <= source['input_range'][0] <= source['input_range'][1] <= owner.stream_end)
            if owner is not self.current and not (kind.endswith('.completed') and q['status'] == 'empty' and zero_tail):
                raise Error('late-prior-turn-source')
            if kind.endswith('.completed'):
                status = q['status']
                require(status in ('complete','empty'), 'asr-source-not-complete')
                if status == 'empty':
                    require(zero_tail and (owner.sent or source['input_range'][1] <= owner.input_start+owner.sent_samples),
                            'empty-source-not-owned-zero-tail')
                    return 'validated-empty-zero-tail'
                require(source['input_range'][0] < owner.input_end
                        and source['input_range'][1] > owner.input_start, 'query-not-in-input')
                require(owner.original is None, 'multiple-nonempty-sources-in-turn')
                owner.original = ''.join(record['pieces'])
                owner.source_ids.append(source['source_id'])
                owner.stopped = True
            elif self.job is not None:
                raise Error('new-source-after-admission')
        elif kind == 'session.delegation.created':
            self.current.proposals_observed += 1
            delegation = ev.get('delegation')
            require(type(delegation) is dict and token(delegation.get('id'))
                    and delegation.get('type') == 'delegation' and delegation.get('target') == 'client'
                    and bounded_text(delegation.get('task'),4096), 'invalid-delegation')
            require(type(ev.get('offset_ms')) in (int,float) and 0 <= ev['offset_ms'] <= 120000,
                    'invalid-delegation-offset')
            query = self.window.bind(ev)
            require(query is not None, 'query-snapshot-incomplete')
            refs = delegation['query_evidence']['sources']
            for ref in refs:
                owner = self._source_owner(ref['source'])
                require(owner is self.current or (ref['status'] == 'empty'
                        and owner.input_end <= ref['source']['input_range'][0]),
                        'greeting-or-stale-source-in-query')
            require(query == self.current.original and any(r['status']=='complete' for r in refs), 'query-source-mismatch')
            require(set(self.current.source_ids) <= {r['source']['source_id'] for r in refs}, 'query-source-omission')
            payload = copy.deepcopy(delegation)
            payload['query_evidence'].pop('event_seq',None)
            payload['query_evidence'].pop('emitted_ns',None)
            signature = digest(json.dumps(payload, sort_keys=True, ensure_ascii=False))
            return self._admit(delegation['id'], delegation['task'], None, None, signature)
        elif kind == 'session.commentary.appended':
            self._public_observation(ev, {'kind':'public_ack','client_event_id':ev.get('client_event_id')})
            if self.commentary_id is not None and ev.get('client_event_id') == self.commentary_id:
                require(token(ev.get('event_id')), 'invalid-commentary-ack')
                self.ack = True
                return 'exact-commentary-ack'
            return 'unmatched-commentary-ack'
        elif kind == 'session.output_transcript.delta':
            require(bounded_text(ev.get('delta'),16384), 'invalid-output-transcript')
            self.output_text_bytes += len(ev['delta'].encode('utf-8'))
            require(self.output_text_bytes <= 65536, 'output-text-limit')
            if self.witness is not None:
                self._public_observation(ev, {'kind':'public_text','text_chars':len(ev['delta'])})
            self.s2_unjoined_output = True
            return 'unjoined-public-transcript-not-finality'
        return kind

    def _public_observation(self, ev, metadata):
        eid = ev.get('event_id')
        require(token(eid) and len(self.public_observations) < MAX_EVENTS, 'invalid-public-observation-id')
        require(eid not in self.public_observations and eid not in self.window.events, 'duplicate-public-output-or-ack')
        self.public_observations[eid] = metadata

    def _admit(self, public_id, task, rid, item, signature):
        state = self.current
        require(state.audio.turn_id == 'get_car' and state.original is not None and state.stopped,
                'greeting-or-incomplete-input-cannot-admit')
        if self.job is not None:
            require(self.job.signature == signature and self.job.admission.public_owner_id == public_id,
                    'conflicting-or-additional-call')
            self.duplicates += 1
            return 'duplicate-operation'
        admission = Admission(self.session_id, state.audio.turn_id, public_id, state.generation, 0,
                              state.audio.audio.info['sha256'], tuple(state.source_ids), state.original,
                              task, public_id, None)  # Public protocols do not expose native mapping.
        self.job = Job(admission, rid, item, signature)
        return 'admitted-current-input-mock-only'

    def first_boundary(self):
        first = self.states[0]
        if self.protocol == 's2':
            return self.witness is not None and self.witness.first_boundary()
        return (first.sent and first.stopped and first.original is not None and first.response_completed
                and all(self.responses[r]['done'] for r in first.response_ids) and self.job is None)

    def _source_metadata(self, state):
        if self.window is None:
            return []
        return [dict(source_id_sha256=digest(sid), **{
            k:copy.deepcopy(value) for k,value in record['source'].items() if k != 'source_id'},
            status=(record['result'] or {}).get('status'), text_sha256=record['hash'])
            for sid,record in self.window.observations.items() if self.source_owners.get(sid) is state]

    def metadata(self):
        return [{'turn_id':s.audio.turn_id,'role':s.audio.role,'generation':s.generation,
                 'input_range':[s.input_start,s.input_end], 'stream_range':[s.input_start,s.stream_end],
                 'frame_range':[s.frame_start,s.frame_end],
                 'generation_domain':'runner-input-generation',
                 'vad_range_ms':[s.vad_start_ms,s.vad_end_ms],
                 'query_evidence_sources':self._source_metadata(s), 'wav_sha256':s.audio.audio.info['sha256'],
                 'source_media_sha256':s.audio.source_sha256, 'input_sent_complete':s.sent,
                 'completed_asr':s.original is not None,
                 'public_proposals_observed':s.proposals_observed,
                 'mock_applications':int(self.mock.receipt is not None and self.job is not None
                                         and self.job.admission.turn_id == s.audio.turn_id),
                 'asr_sha256':digest(s.original) if s.original is not None else None,
                 'asr_chars':len(s.original) if s.original is not None else 0,
                 'source_ids_sha256':[digest(v) for v in s.source_ids],
                 'public_user_item_sha256':digest(s.user_item) if s.user_item else None,
                 'response_ids_sha256':[digest(v) for v in s.response_ids],
                 'response_observed':s.response_observed, 'response_completed':s.response_completed,
                 'native_identity':None, 'semantic_commit':False} for s in self.states]


class S2Witness:
    """Exact private/public identities, never a native attachment claim.

    Post-ACK output is serialized after earlier output drained. An empty source
    snapshot is not evidence of native result attachment or semantic commitment.
    """
    def __init__(self, coord, reader):
        self.coord, self.reader = coord, reader
        self.rows, self.responses, self.joined = [], {}, set()
        self.ack_seq = None
        self.coord.witness = self

    def add(self, rows):
        require(len(self.rows)+len(rows) <= obs.MAX_ROWS, 'internal-witness-limit')
        self.rows.extend(rows)
        try:
            while self.rows and self._apply(self.rows[0]):
                self.rows.pop(0)
        except (Error, ClientError, KeyError, TypeError, ValueError):
            self.coord.fence()
            raise Error('invalid-conflicting-or-stale-internal-witness') from None

    def _sources(self, row):
        refs, horizon = row['sources'], row['input_horizon']
        states, ids, previous = [], set(), None
        for source in refs:
            sid = source.get('source_id')
            require(token(sid) and sid not in ids, 'invalid-witness-source-id')
            ids.add(sid)
            record = self.coord.window.observations.get(sid)
            if record is None or record['result'] is None:
                return None
            require(record['source'] == source and record['result']['status'] in ('complete','empty'),
                    'witness-source-conflict')
            owner = self.coord.source_owners[sid]
            if record['result']['status'] == 'complete':
                states.append(owner)
            else:
                require(owner.input_end <= source['input_range'][0], 'witness-non-tail-empty')
            if previous is not None:
                require(source['input_epoch'] > previous['input_epoch'], 'witness-source-order')
                for key in ('input_range','asr_range','frame_range'):
                    require(previous[key][1] == source[key][0], 'witness-source-gap')
            previous = source
        if previous:
            for key, name in (('input_samples','input_range'),('input_frames','frame_range'),('asr_samples','asr_range')):
                require(previous[name][1] == horizon[key], 'witness-horizon-mismatch')
        else:
            state = self.coord.current
            require(horizon['input_samples'] <= state.input_start+state.sent_samples
                    and horizon['input_frames'] <= state.frame_start+state.sent_frames, 'witness-future-horizon')
        require(not states or all(s is states[0] for s in states), 'mixed-turn-witness')
        state = states[0] if states else None
        if state is not None:
            require(set(state.source_ids) <= ids, 'witness-query-omission')
        return state, ids

    def _apply(self, row):
        c = self.coord
        require(not c.failed and row['session_id'] == c.session_id, 'wrong-witness-session')
        kind = row['kind']
        if kind == 'cancel':
            raise Error('native-cancel-witness')
        if kind == 'response_open':
            rid = row['response_id']
            require(rid not in self.responses and len(self.responses) < 64, 'reused-witness-response')
            source = self._sources(row)
            if source is None: return False
            owner, ids = source
            continuation = self.ack_seq is not None and row['seq'] > self.ack_seq
            if continuation:
                require(c.terminal_sent and c.ack and c.continuation_id is None
                        and all(r['drained'] for r in self.responses.values()), 'unserialized-answer-witness')
                require(owner is None or owner is c.current, 'stale-answer-source')
                c.continuation_id = rid
                owner = c.current
            else:
                require(owner is c.current, 'unowned-or-late-response-witness')
            require(owner is not None, 'unsourced-response-witness')
            self.responses[rid] = dict(owner=owner, done=False, drained=False, text=False,
                                       continuation=continuation, source_ids=ids, open_seq=row['seq'])
            owner.response_ids.append(rid)
        elif kind in ('native_done','local_drained','public_text'):
            r = self.responses.get(row['response_id'])
            require(r is not None and r['owner'] is c.current and not r['drained'], 'late-or-unknown-response-witness')
            if kind == 'native_done':
                require(not r['done'] and row['native_status'] in ('completed','unknown'), 'failed-or-duplicate-native-done-witness')
                r['done'] = True
                r['native_status'] = row['native_status']
            elif kind == 'local_drained':
                require(r['done'], 'drained-without-native-done')
                r['drained'] = True
                if r['text']: r['owner'].response_completed = True
            else:
                if not self._public(row): return False
                r['text'] = True
                r['owner'].response_observed = True
                if r['continuation']:
                    c.answer_observed = True
        elif kind == 'public_ack':
            if not self._public(row): return False
            if row['client_event_id'] == c.commentary_id and c.commentary_id is not None:
                require(c.terminal_sent and c.ack and self.ack_seq is None, 'invalid-terminal-ack-witness')
                self.ack_seq = row['seq']
        else:
            raise Error('unknown-witness-kind')
        return True

    def _public(self, row):
        eid = row['event_id']
        public = self.coord.public_observations.get(eid)
        if public is None: return False
        require(eid not in self.joined, 'reused-witness-event')
        keys = ('kind','text_chars') if row['kind']=='public_text' else ('kind','client_event_id')
        require(public == {key:row[key] for key in keys}, 'public-witness-conflict')
        self.joined.add(eid)
        return True

    def quiet(self):
        return not self.rows and not self.reader.partial and set(self.coord.public_observations) == self.joined

    def first_boundary(self):
        c, first = self.coord, self.coord.states[0]
        return (first.sent and first.stopped and first.original is not None and first.response_completed
                and bool(self.responses) and all(r['owner'] is first and r['done'] and r['drained']
                                                for r in self.responses.values())
                and self.quiet() and c.job is None)

    def terminal_ready(self):
        return (self.coord.job is not None and self.coord.current.sent and self.quiet()
                and all(r['done'] and r['drained'] for r in self.responses.values()))

    def answer_done(self):
        rid = self.coord.continuation_id
        return (rid is not None and self.responses[rid]['done'] and self.responses[rid]['drained']
                and self.quiet())


def terminal_events(coord, receipt):
    """Only the final mock result uses the original public result owner.

    S2 sends one labelled terminal only after its exact internal source/output
    witness. The subsequent ACK and answer remain separate observations.
    """
    require(coord.job is not None and coord.valid(coord.job) and coord.mock.receipt is receipt,
            'invalid-terminal-owner')
    if coord.protocol == 's2':
        if coord.commentary_id is None:
            coord.commentary_id = 'mt_' + uuid.uuid4().hex
        return ({'type':'session.commentary.append',
                 'delegation_id':coord.job.admission.public_owner_id,
                 'content':receipt.terminal_response, 'event_id':coord.commentary_id},)
    output = {'mock':True,'diagnostic_only':True,'response':receipt.terminal_response,
              'actions':[], 'operation_receipt_id':receipt.receipt_id}
    return ({'type':'conversation.item.create','item':{'type':'function_call_output',
             'call_id':coord.job.admission.public_owner_id,'output':json.dumps(output,ensure_ascii=False)}},
            {'type':'response.create','response':{'metadata':coord.marker}})


async def connect_upstream(url):
    from websockets.asyncio.client import connect
    class ExactTargetConnect(connect):
        def process_redirect(self, exc):
            return exc
    logger = logging.Logger('multiturn-private-transport')
    logger.addHandler(logging.NullHandler())
    return await ExactTargetConnect(url, open_timeout=15, close_timeout=5, max_size=probe.MAX_MESSAGE,
                                    max_queue=16, proxy=None, logger=logger)


async def run(prepared, *, event_observer=None, pending_hooks: PendingHooks | None = None):
    """One connection, separate inputs; no retry/reconnect. Observer is metadata-only.

    Cancellation propagates after owned tasks/socket drain. Transcripts are kept
    in memory for binding only. Budget claims remain the external operator's job.
    """
    require(type(prepared) is PreparedRun, 'prepared-run-required')
    config, turns = prepared.config, prepared.turns
    require(tuple(t.turn_id for t in turns) == TURN_IDS, 'invalid-prepared-turns')
    config.check_bounds()
    require(pending_hooks is None or config.pending_mock, 'pending-opt-in-required')
    require(pending_hooks is None or type(pending_hooks) is PendingHooks, 'invalid-pending-hooks')
    hooks = pending_hooks or PendingHooks()
    for turn in turns:
        info, pcm = turn.audio.info, turn.audio.pcm
        require(type(pcm) is bytes and info['sample_rate'] == 24000
                and info['channels'] == 1 and info['sample_width'] == 2
                and len(pcm) == info['samples']*2 and 0 < info['samples'] <= 360000
                and hashlib.sha256(pcm).hexdigest() == info['pcm_sha256'], 'prepared-pcm-mismatch')
    ws = None
    coord = None
    pending = None
    cleanup_cancelled = False
    tasks = []
    result = {'schema':SCHEMA,'producer':'mario_multiturn_process','producer_version':2,
              'protocol':config.protocol,'status':'failed','error':None,'diagnostic_only':True,
              'mock_only':True,'normal_business_admission':False,'native_attachment':False,
              'semantic_commit':False,'playback_verified':False,'connections':0,
              'events_received':0,'wire_received_bytes':0,'output_audio_bytes':0,
              'input_sent_bytes':0,'tail_sent_bytes':0,'terminal_results_sent':0,
              'response_create_sent':0,'after_result_answer_observed':False,
              'after_result_response_completed':False,'gateway_ack':False,
              'cleanup_pending':0,'socket_closed':True,'turns':[], 'mock_receipt':None,
              'source_join':'serialized-single-input-window; not native attachment' if config.protocol=='s1'
                            else 'exact-private-producer-event/source; serialized-post-ACK-not-attachment',
              'public_native_identity_mapping':None}
    if config.pending_mock:
        result.update(producer_version=3, pending_operation=None,
                      synthetic_injection=pending_hooks is not None,
                      disposition_source='explicit-synthetic-injection' if pending_hooks else 'none')
    lock = asyncio.Lock()
    started = time.monotonic()

    def notify(stage):
        if event_observer:
            metadata = {'events_received':result['events_received'],
                        'terminal_results_sent':result['terminal_results_sent']}
            if stage == 'closed':
                metadata = copy.deepcopy(result)  # Safe report fields only, no ASR/task/audio payload.
                metadata['receipt_id'] = (result['mock_receipt'] or {}).get('receipt_id')
            event_observer(stage, metadata)

    async def send(ev, job=None, eligible=None):
        async with lock:
            require(job is None or coord.valid(job), 'stale-result-delivery-owner')
            require(eligible is None or eligible(), 'retired-result-delivery-lease')
            await asyncio.wait_for(ws.send(json.dumps(ev, ensure_ascii=False)), 15)

    async def receive():
        raw = await ws.recv()
        ev = probe.decode_event(raw)
        result['events_received'] += 1
        result['wire_received_bytes'] += len(raw.encode('utf-8'))
        require(result['events_received'] <= MAX_EVENTS and result['wire_received_bytes'] <= MAX_OUTPUT,
                'public-output-limit')
        if ev['type'] in ('response.output_audio.delta','session.output_audio.delta'):
            try:
                pcm = base64.b64decode(ev.get('delta'), validate=True)
            except (ValueError,TypeError):
                raise Error('invalid-output-audio') from None
            require(len(pcm)%2 == 0, 'unaligned-output-audio')
            result['output_audio_bytes'] += len(pcm)
            require(result['output_audio_bytes'] <= MAX_OUTPUT,'output-audio-limit')
        return ev

    async def stream(state):
        due = time.monotonic()
        pcm = state.audio.audio.pcm
        pairs = [(pcm[i:i+4800],False) for i in range(0,len(pcm),4800)]
        pairs.extend((bytes(4800),True) for _ in range(round(config.tail_s*10)))
        for chunk, tail in pairs:
            kind = 'input_audio_buffer.append' if config.protocol=='s1' else 'session.input_audio.append'
            await send({'type':kind,'audio':base64.b64encode(chunk).decode('ascii')})
            state.sent_samples += len(chunk)//2
            state.sent_frames += 1
            result['tail_sent_bytes' if tail else 'input_sent_bytes'] += len(chunk)
            due += len(chunk)/48000
            await asyncio.sleep(max(0,due-time.monotonic()))
        state.sent = True

    async def receiver():
        try:
            while True:
                coord.observe(await receive())
                notify('event')
        finally:
            if pending is not None:
                pending.fence()  # Before the runner can resume a queued terminal send.

    async def pending_stage(stage):
        if hooks.on_stage is not None:
            try:
                await hooks.on_stage(stage, pending)
            except asyncio.CancelledError:
                raise
            except Exception:
                raise Error('pending-hook-failure') from None

    async def witness_reader(witness):
        while True:
            witness.add(await witness.reader.poll())
            await asyncio.sleep(.02)

    async def wait_condition(predicate, deadline, reader, sender):
        # No idle/silence timer creates a boundary. Receiver fences before sends.
        while not predicate():
            for owned in tasks:
                if owned.done(): owned.result()
            if reader.done():
                reader.result()
                raise Error('receiver-ended')
            if sender.done():
                sender.result()
            require(time.monotonic() < deadline, 'turn-observation-deadline')
            await asyncio.wait((reader,sender) if not sender.done() else (reader,),
                               timeout=min(.02,max(0,deadline-time.monotonic())),
                               return_when=asyncio.FIRST_COMPLETED)
        for owned in tasks:
            if owned.done(): owned.result()

    try:
        if config.protocol == 's2' and prepared.witness is None:
            result.update(status='supported-gap', error='s2-required-internal-witness-unavailable',
                          source_join='required-internal-witness-unavailable')
            return result
        if config.protocol == 's2':
            require(not await prepared.witness.poll() and not prepared.witness.partial, 'fresh-ready-witness-required')
        async with asyncio.timeout(config.session_s):
            result['connections'] = 1
            ws = await connect_upstream(config.ws_url)
            result['socket_closed'] = False
            update = start_event(config.protocol)
            if config.protocol == 's1':
                first = await asyncio.wait_for(receive(),15)
                require(first['type']=='session.created' and type(first.get('session')) is dict
                        and token(first['session'].get('id')), 'session-created-required')
                sid = first['session']['id']
                await send(update)
                async with asyncio.timeout(15):
                    while True:
                        ack = await receive()
                        if ack['type']=='session.updated':
                            require(probe.requested_subset(update['session'],ack.get('session')), 'config-not-acknowledged')
                            require(ack['session'].get('id',sid)==sid,'session-generation-changed')
                            break
                        require(ack['type']=='rate_limits.updated','unexpected-pre-input-event')
            else:
                await send(update)
                ack = await asyncio.wait_for(receive(),15)
                session = ack.get('session')
                require(ack['type']=='session.started' and type(session) is dict
                        and token(session.get('id')) and session.get('status')=='active'
                        and session.get('object')=='live.session'
                        and probe.requested_subset({k:update['session'][k] for k in
                            ('model','audio','delegation','query_evidence','store')}, session),
                        'live-capability-not-acknowledged')
                sid = session['id']
            coord = Conversation(config.protocol, sid, turns, config.tail_s)
            witness = S2Witness(coord, prepared.witness) if config.protocol == 's2' else None
            state = coord.begin_turn()
            if witness is not None:
                tasks.append(asyncio.create_task(witness_reader(witness),name='multiturn-internal-witness'))
            sender = asyncio.create_task(stream(state),name='multiturn-audio-hello'); tasks.append(sender)
            reader = asyncio.create_task(receiver(),name='multiturn-receiver'); tasks.append(reader)
            notify('ready')
            first_deadline = time.monotonic()+state.audio.audio.info['duration_s']+config.tail_s+config.first_wait_s
            await wait_condition(coord.first_boundary,first_deadline,reader,sender)
            state = coord.begin_turn()
            sender = asyncio.create_task(stream(state),name='multiturn-audio-get-car'); tasks.append(sender)
            deadline = time.monotonic()+state.audio.audio.info['duration_s']+config.tail_s+config.post_wait_s
            ready = witness.terminal_ready if witness and not config.pending_mock else lambda: coord.job is not None
            await wait_condition(ready,deadline,reader,sender)
            job = coord.job
            require(coord.valid(job), 'invalid-result-owner')
            if config.pending_mock:
                pending = PendingMockOperation(coord.mock, clock=hooks.clock, speech_sink=hooks.speech_sink,
                        is_current=lambda a: a is job.admission and coord.valid(job))
                pending.admit(job.admission, deadline=pending.clock.now()+max(0,deadline-time.monotonic()))
                await pending_stage('admitted')
                if not pending.dispatch(hooks.work):
                    result['status'] = 'mock-not-started'
                    return result
                await pending_stage('dispatched')
                await wait_condition(lambda: pending.work_done,deadline,reader,sender)
                receipt = await pending.wait()
                if receipt is None:
                    result['status'] = 'held-mock-operation'
                    return result
            else:
                receipt = coord.mock.execute(job.admission)
            result['mock_receipt'] = receipt.metadata()
            notify('mock-applied')
            await asyncio.sleep(0)
            for owned in tasks:
                if owned.done(): owned.result()
            if pending is not None:
                await pending_stage('terminal')
                if witness is not None:
                    await wait_condition(witness.terminal_ready,deadline,reader,sender)

            async def handoff(final_receipt, delivery=None, eligible=None):
                events = terminal_events(coord, final_receipt)
                await send(events[0],job,eligible)
                result['terminal_results_sent'] += 1
                coord.terminal_sent = True
                if config.protocol == 's1':
                    await send(events[1],job,eligible)
                    result['response_create_sent'] += 1

            if pending is not None:
                if not await pending.release(handoff):
                    result['status'] = 'held-mock-delivery'
                    return result
            else:
                await handoff(receipt)
            if config.protocol == 's1':
                complete = lambda: sender.done() and coord.continuation_id is not None and coord.responses[coord.continuation_id]['done']
            else:
                complete = witness.answer_done
            await wait_condition(complete,deadline,reader,sender)
            sender.result()
            result['after_result_answer_observed'] = coord.answer_observed
            result['after_result_response_completed'] = True
            result['status'] = 'observed-mock-roundtrip' if coord.answer_observed else 'no-after-result-answer'
    except asyncio.CancelledError:
        result['error'] = 'cancelled'
        raise
    except (Error,MockError,PendingError,obs.ObservationError) as exc:
        result['error'] = str(exc)
    except (probe.ProbeError,replay.ReplayError,ClientError):
        result['error'] = 'invalid-public-protocol'
    except TimeoutError:
        result['error'] = 'session-or-transport-timeout'
    except Exception:
        result['error'] = 'transport-or-process-failure'
    finally:
        if coord:
            coord.fence()
        if pending is not None:
            try:
                await pending.close()
            except asyncio.CancelledError:
                cleanup_cancelled = True
            except Exception:
                result['error'] = 'pending-cleanup-failure'
            result['pending_operation'] = pending.metadata()
        if coord:
            result['turns'] = coord.metadata()
            result['mock_receipt'] = coord.mock.receipt.metadata() if coord.mock.receipt else None
            result['duplicate_operations'] = coord.duplicates
            result['gateway_ack'] = coord.ack
            result['session_id_sha256'] = digest(coord.session_id)
            result['s2_unjoined_output_observed'] = coord.s2_unjoined_output
            if coord.witness is not None:
                w = coord.witness
                result['internal_observation'] = {
                    'schema':obs.SCHEMA,'producer':obs.PRODUCER,'producer_version':obs.VERSION,
                    'rows_read':w.reader.seq-1,'rows_pending':len(w.rows),'partial_line':w.reader.partial,
                    'public_events_joined':len(w.joined),'exact_ack_joined':w.ack_seq is not None,
                    'responses':[{'local_response_id_sha256':digest(rid),'open_seq':r['open_seq'],
                                  'source_ids_sha256':[digest(sid) for sid in sorted(r['source_ids'])],
                                  'native_done':r['done'],'native_status':r.get('native_status'),
                                  'local_output_drained':r['drained'],
                                  'post_ack_serialized':r['continuation'],'public_text_observed':r['text']}
                                 for rid,r in w.responses.items()] }
            result['after_result_answer_observed'] = coord.answer_observed
            if coord.job is not None:
                result['result_owner'] = {
                    'turn_id':coord.job.admission.turn_id,'generation':coord.job.admission.generation,
                    'generation_domain':'runner-input-generation',
                    'public_kind':'call_id' if config.protocol=='s1' else 'delegation_id',
                    'public_id_sha256':digest(coord.job.admission.public_owner_id),
                    'public_response_id_sha256':digest(coord.job.response_id) if coord.job.response_id else None,
                    'function_item_id_sha256':digest(coord.job.function_item_id) if coord.job.function_item_id else None,
                    'native_identity':None}
            result['business_outcome'] = ('mock-applied' if coord.mock.receipt else
                                           pending.operation if pending is not None else 'not-admitted')
            result['speech_outcome'] = ('separately-observed-text-not-playback' if coord.answer_observed
                                        else 'not-verified')
        for task in tasks:
            if not task.done(): task.cancel()
        if tasks:
            try:
                await asyncio.wait_for(asyncio.gather(*tasks,return_exceptions=True),5)
            except TimeoutError:
                result['error'] = 'task-cleanup-timeout'
        if ws:
            try:
                await asyncio.wait_for(ws.close(),5)
                result['socket_closed'] = True
            except Exception:
                result['error'] = 'socket-cleanup-failure'
        result['cleanup_pending'] = (sum(not t.done() for t in tasks)+int(not result['socket_closed'])
                                     + (pending.metadata()['cleanup_pending'] if pending else 0))
        result['elapsed_s'] = round(time.monotonic()-started,4)
        if (result['error'] and result['status'] != 'supported-gap') or result['cleanup_pending']:
            result['status'] = 'failed'
        notify('closed')
        if cleanup_cancelled:
            raise asyncio.CancelledError
    return result


def write_report(path, result, root):
    path = private_path(path, private_path(root))
    require(path.parent.is_dir(), 'report-parent-required')
    with path.open('x',encoding='utf-8') as target:
        json.dump(result,target,ensure_ascii=False,allow_nan=False,indent=2)
        target.write('\n')


def execute(config, report_path, *, event_observer=None, pending_hooks: PendingHooks | None = None):
    """Synchronous CLI owner of prepared disk inputs and the report handle.

    No disk I/O blocks the transport event loop. Cancellation propagates only
    after run's cleanup; its metadata snapshot is then written outside that loop.
    This is an exit receipt, not crash-durable transaction storage.
    """
    prepared = config.prepare()
    path = private_path(report_path, private_path(config.artifact_root))
    require(path.parent.is_dir(), 'report-parent-required')
    closed = None

    def observe(stage, metadata):
        nonlocal closed
        if stage == 'closed':
            closed = metadata
        if event_observer is not None:
            event_observer(stage, copy.deepcopy(metadata))

    # Exclusive reservation before the first socket; output survives cancellation.
    with path.open('x',encoding='utf-8') as target:
        try:
            return asyncio.run(run(prepared,event_observer=observe,pending_hooks=pending_hooks))
        finally:
            if closed is not None:
                json.dump(closed,target,ensure_ascii=False,allow_nan=False,indent=2)
                target.write(chr(10))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',help='Private pinned config; offline validation unless --run')
    parser.add_argument('--run',action='store_true',help='One Linux loopback session; operator must claim budget first')
    parser.add_argument('--report',help='New contained private metadata-only report (required for --run)')
    args = parser.parse_args(argv)
    if not args.config:
        if args.run or args.report: parser.error('--config is required')
        print('offline; no session opened')
        return 0
    try:
        config = Config.from_file(args.config)
        turns = config.load_audio()
        if not args.run:
            require(args.report is None,'report-requires-run')
            supported = config.protocol == 's1'
            if config.protocol == 's2':
                try:
                    supported = config.load_witness() is not None
                except (Error,obs.ObservationError,OSError):
                    supported = False
            print(json.dumps({'schema':SCHEMA,'status':'offline-validated','protocol':config.protocol,
                              'runtime_supported':supported,
                              'turns':[{'turn_id':t.turn_id,'sha256':t.audio.info['sha256'],
                                        'samples':t.audio.info['samples']} for t in turns]}))
            return 0
        require(platform.system()=='Linux','private-recording-run-requires-selected-linux-owner')
        require(args.report is not None,'run-report-required')
        path = private_path(args.report, private_path(config.artifact_root))
        require(not path.exists() and path.parent.is_dir(),'new-report-path-required')
        try:
            result = execute(config,path)
        except (Error,obs.ObservationError,OSError):
            if config.protocol != 's2': raise
            result = {'schema':SCHEMA,'producer':'mario_multiturn_process',
                      'producer_version':3 if config.pending_mock else 2,
                      'protocol':'s2','status':'supported-gap','error':'s2-required-internal-witness-unavailable',
                      'connections':0,'cleanup_pending':0}
            if path.exists(): raise
            write_report(path,result,config.artifact_root)
        print(json.dumps({k:result[k] for k in ('schema','protocol','status','error','cleanup_pending')}))
        return 0 if result['status']=='observed-mock-roundtrip' else 2
    except (Error,obs.ObservationError,OSError,UnicodeError,replay.ReplayError):
        print('multiturn: invalid private configuration/resource; no payload disclosed',file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
