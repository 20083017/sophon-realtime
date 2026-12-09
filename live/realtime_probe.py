#!/usr/bin/env python3
"""Bounded S1 diagnostics, not a business admission or speaker controller.

Default is offline. --connect opens one capability-only session, without
session.update/audio. --asr-only requests transcription with no client tools,
results or business dispatch; it does not qualify the server. Full fixture turns require an external pinned
server receipt proving Tag32B and BackOffice OFF. --black-box-fixture instead
allows one manifest-bound fictional STANDIN roundtrip, without qualification.
Existing server ASR is used;
this tool never imports torch, loads a model or dispatches Mario/business work.
"""
import argparse
import asyncio
import base64
import binascii
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import ssl
import sys
import time
from urllib.parse import urlsplit


def _replay_helpers():
    spec = importlib.util.spec_from_file_location('_sophon_probe_replay', Path(__file__).with_name('replay.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


replay = _replay_helpers()  # stdlib only; no product or network dependency import
SCHEMA = 'sophon-realtime-probe-v1'
OPEN_SECONDS = 15
CLOSE_SECONDS = 5
SESSION_SECONDS = 120
MAX_EVENTS = 4096
MAX_METADATA = 3 * 1024 * 1024
MAX_OUTPUT = 32 * 1024 * 1024
MAX_ARTIFACTS = 16 * 1024 * 1024
MAX_MESSAGE = 1024 * 1024
DIAGNOSTIC_CASE_ID = 'resolved_rear'
ALLOWED_WAV_SHA256 = (replay.TEST_TLS_SHA256, replay.MARIO_TEST_SHA256, replay.SHORT_TEST_SHA256)
STANDIN = json.dumps({'fixture': True, 'text': '这是虚构的连接测试结果，不代表真实车辆配置。'}, ensure_ascii=False)


class ProbeError(Exception):
    """Bounded local message; upstream exception payloads are never reported."""


class UnexpectedProtocol(ProbeError):
    pass


def requested_subset(requested, acknowledged):
    if isinstance(requested, dict):
        return (isinstance(acknowledged, dict)
                and all(k in acknowledged and requested_subset(v, acknowledged[k])
                        for k, v in requested.items()))
    return type(requested) is type(acknowledged) and requested == acknowledged


def transcription_enabled(config):
    audio = config.get('audio') if isinstance(config, dict) else None
    entry = audio.get('input') if isinstance(audio, dict) else None
    return bool(entry.get('transcription')) if isinstance(entry, dict) else False


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def label(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}', value):
        raise ProbeError('Invalid protocol identity.')
    return value


def decode_event(raw):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_MESSAGE:
        raise ProbeError('Expected bounded text JSON event.')
    try:
        value = replay.parse_json(raw)
    except replay.ReplayError:
        raise ProbeError('Malformed or ambiguous JSON event.') from None
    if not isinstance(value, dict) or not isinstance(value.get('type'), str):
        raise ProbeError('Expected event object with a type.')
    return value


def connection_options(url, *, insecure_test_tls=False, nonsensitive_test=False):
    if type(insecure_test_tls) is not bool or type(nonsensitive_test) is not bool:
        raise ProbeError('TLS test flags must be explicit booleans.')
    try:
        parsed = urlsplit(url)
        valid = (isinstance(url, str) and all(ord(c) > 32 and ord(c) < 127 for c in url)
                 and parsed.scheme == 'wss' and parsed.hostname and parsed.port != 0
                 and '@' not in parsed.netloc and not parsed.query and not parsed.fragment
                 and parsed.path == '/v1/realtime')
    except (ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise ProbeError('Use explicit credential-free wss://HOST[:PORT]/v1/realtime without query/fragment.')
    if insecure_test_tls and not nonsensitive_test:
        raise ProbeError('Unverified TLS requires explicit nonsensitive test mode.')
    if insecure_test_tls:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    else:
        context = ssl.create_default_context()
    return dict(ssl=context, max_size=MAX_MESSAGE, max_queue=4, compression=None,
                open_timeout=OPEN_SECONDS, close_timeout=CLOSE_SECONDS,
                ping_timeout=OPEN_SECONDS, proxy=None)


class SessionBudget:
    """One durable three-session budget; retain uncertainty rather than reset it.

    Lock is held through transport cleanup. A crash leaves a fail-closed lock.
    Output path must be reused across invocations; a new directory is NOT a
    renewal of the task's authority. No retry/reset/force option exists.
    """
    def __init__(self, out):
        self.root = replay.checked_path(out)
        self.attempt = None
        self.lock = self.root / 'session.lock'
        self.token = None
        self.release_allowed = True

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=True)
        replay.checked_path(self.root)
        path = self.root / 'budget.json'
        self.token = digest(str(time.time_ns()))
        try:
            with self.lock.open('x', encoding='ascii') as stream:
                stream.write(self.token)
        except FileExistsError:
            self.token = None
            raise ProbeError('Session active or previous attempt uncertain; do not reconnect.') from None
        try:
            if path.exists():
                data = replay.parse_json(replay.read_bounded(path, 4096))
                if (not isinstance(data, dict) or set(data) != {'schema', 'limit', 'used'}
                        or data['schema'] != SCHEMA or type(data['limit']) is not int or data['limit'] != 3
                        or type(data['used']) is not int or not 0 <= data['used'] <= 3):
                    raise ProbeError('Budget state uncertain; do not reset it.')
            else:
                # A run without a ledger is uncertain, not permission for a new budget.
                if any(self.root.glob('run-*/manifest.json')):
                    raise ProbeError('Missing budget with existing evidence; do not reset it.')
                data = {'schema': SCHEMA, 'limit': 3, 'used': 0}
            if data['used'] >= data['limit']:
                raise ProbeError('Three-session budget exhausted; no additional connection authorized.')
            self.attempt = data['used'] + 1
            data['used'] = self.attempt
            temp = self.root / ('budget-' + self.token + '.tmp')
            with temp.open('x', encoding='ascii') as stream:
                json.dump(data, stream)
                stream.flush()
                import os
                os.fsync(stream.fileno())
            temp.replace(path)  # reservation is durable before connector is called
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        if self.release_allowed and self.token is not None and self.lock.read_text(encoding='ascii') == self.token:
            self.lock.unlink()  # exact current-task lock only
        self.token = None


class Recorder:
    """Original completed ASR and native arguments remain separate sources.

    A single-user observational candidate permits only a fictional fixture
    result. No standard response event here proves semantic commitment or
    binds its function item_id to the user audio item_id. Business stays denied.
    """
    def __init__(self, *, max_events=MAX_EVENTS, max_output=MAX_OUTPUT, asr_only=False, black_box_fixture=False):
        self.asr_only = asr_only
        self.black_box_fixture = black_box_fixture
        self.rejected_function_events = 0
        self.max_events, self.max_output = max_events, max_output
        self.events = []
        self.users, self.calls = {}, {}
        self.current = None
        self.offered = self.requested = self.acknowledged = None
        self.output_bytes = 0
        self.audio_hash = hashlib.sha256()
        self.output_text_hash = hashlib.sha256()
        self.output_text_chars = 0
        self.metadata_bytes = 0
        self.started = time.monotonic()

    def set_requested(self, config):
        self.requested = config

    def observe(self, ev):
        if len(self.events) >= self.max_events:
            raise ProbeError('Event budget exceeded.')
        kind = label(ev.get('type'))
        for key in ('audio_start_ms', 'audio_end_ms'):
            if key in ev and (type(ev[key]) is not int or not 0 <= ev[key] <= 86400000):
                raise ProbeError('Invalid audio window timestamp.')
        entry = {'type': kind, 'elapsed_s': round(time.monotonic() - self.started, 6)}
        if isinstance(ev.get('response'), dict) and 'id' in ev['response']:
            entry['response_id'] = label(ev['response']['id'])
        item = ev.get('item')
        response = ev.get('response')
        outputs = response.get('output', []) if isinstance(response, dict) else []
        if self.black_box_fixture:
            for value in [item] + (outputs if isinstance(outputs, list) else []):
                if isinstance(value, dict) and value.get('type') == 'function_call' and value.get('name') != 'mario_request':
                    raise ProbeError('Unexpected diagnostic function name.')
        if self.black_box_fixture and isinstance(item, dict):
            if item.get('type') == 'function_call_output':
                cid = label(item.get('call_id'))
                entry['function_output_ack'] = bool(cid in self.calls and self.calls[cid]['sent']
                                                    and item.get('output') == STANDIN)
                entry['call_id'] = cid
        if kind == 'response.done' and isinstance(ev.get('response'), dict):
            status = ev['response'].get('status')
            entry['response_status'] = status if status in ('completed', 'failed', 'cancelled', 'incomplete', 'in_progress') else 'UNKNOWN'
        for key in ('item_id', 'call_id', 'response_id'):
            if key in ev:
                entry[key] = label(ev[key])
        self.metadata_bytes += len(json.dumps(entry))
        if self.metadata_bytes > MAX_METADATA // 2:
            raise ProbeError('Event metadata budget exceeded.')
        self.events.append(entry)
        if self.asr_only:
            item = ev.get('item')
            response = ev.get('response')
            outputs = response.get('output', []) if isinstance(response, dict) else []
            function_item = lambda value: isinstance(value, dict) and value.get('type') in ('function_call', 'function_call_output')
            if (kind.startswith('response.function_call') or function_item(item)
                    or (isinstance(outputs, list) and any(function_item(value) for value in outputs))):
                self.rejected_function_events += 1
                raise ProbeError('Unexpected function event in ASR-only mode; no execution or response.')
            if kind == 'response.done' and isinstance(response, dict) and response.get('status') in ('failed', 'cancelled', 'incomplete'):
                raise ProbeError('Server response did not complete; ASR availability is not established by this status.')
            if kind == 'conversation.item.input_audio_transcription.failed':
                raise ProbeError('Server reported input transcription failure.')
        if kind == 'input_audio_buffer.speech_started':
            item = label(ev.get('item_id'))
            if item in self.users:
                raise ProbeError('Repeated input identity; ownership uncertain.')
            if len(self.users) >= 32:
                raise ProbeError('Input identity capacity exceeded.')
            self.users[item] = {'stopped': False, 'text': None, 'started_s': entry['elapsed_s'],
                                'stopped_s': None, 'completed_s': None,
                                'audio_start_ms': ev.get('audio_start_ms'), 'audio_end_ms': None}
            self.current = item
        elif kind == 'input_audio_buffer.speech_stopped':
            item = label(ev.get('item_id'))
            if item not in self.users:
                raise ProbeError('Unknown stopped input item.')
            if (self.asr_only or self.black_box_fixture) and (item != self.current or self.users[item]['stopped']):
                raise ProbeError('Stopped item is not the active input window.')
            self.users[item]['stopped'] = True
            self.users[item]['stopped_s'] = entry['elapsed_s']
            self.users[item]['audio_end_ms'] = ev.get('audio_end_ms')
        elif kind == 'conversation.item.input_audio_transcription.completed':
            item = label(ev.get('item_id'))
            text = ev.get('transcript')
            if (item not in self.users or type(ev.get('content_index')) is not int
                    or ev['content_index'] != 0 or not isinstance(text, str)
                    or len(text.encode('utf-8')) > 16384):
                raise ProbeError('Unowned or invalid completed transcript.')
            record = self.users[item]
            if record['text'] is not None and record['text'] != text:
                raise ProbeError('Conflicting completed transcript; no substitution permitted.')
            record['text'] = text
            record['completed_s'] = entry['elapsed_s']
        elif kind == 'response.function_call_arguments.done':
            cid, rid, item = (label(ev.get(k)) for k in ('call_id', 'response_id', 'item_id'))
            args = ev.get('arguments')
            if (ev.get('name') != 'mario_request' or not isinstance(args, str)
                    or len(args.encode('utf-8')) > 16384 or item in self.users):
                raise ProbeError('Only the fixture function with a distinct function item is accepted.')
            try:
                value = replay.parse_json(args)
            except replay.ReplayError:
                raise ProbeError('Ambiguous function arguments.') from None
            if (not isinstance(value, dict) or set(value) != {'task'} or not isinstance(value['task'], str)
                    or not value['task'].strip() or len(value['task'].encode('utf-8')) > 4096):
                raise ProbeError('Fixture function expects only a bounded nonempty task string.')
            signature = digest(json.dumps([rid, item, ev['name'], value], sort_keys=True, ensure_ascii=True))
            if cid in self.calls:
                if self.calls[cid]['signature'] != signature:
                    raise ProbeError('Changed duplicate call; reject instead of executing again.')
                return
            if len(self.calls) >= (1 if self.black_box_fixture else 32):
                raise ProbeError('Call identity capacity exceeded.')
            self.calls[cid] = dict(signature=signature, response_id=rid, function_item_id=item,
                                   arguments_sha256=digest(args), candidate_user_item_id=self.current,
                                   sent=False)
        elif kind == 'response.output_audio.delta':
            try:
                raw = base64.b64decode(ev.get('delta'), validate=True)
            except (ValueError, TypeError, binascii.Error):
                raise ProbeError('Invalid audio delta.') from None
            if len(raw) % 2 or self.output_bytes + len(raw) > self.max_output:
                raise ProbeError('Invalid PCM16 or output audio byte budget exceeded.')
            entry['audio_bytes'] = len(raw)
            self.output_bytes += len(raw)
            self.audio_hash.update(raw)
        elif kind == 'response.output_audio_transcript.delta':
            text = ev.get('delta')
            if not isinstance(text, str) or len(text.encode('utf-8')) > 16384:
                raise ProbeError('Invalid output transcript delta.')
            self.output_text_hash.update(text.encode('utf-8'))
            self.output_text_chars += len(text)
        elif kind == 'session.created':
            if not isinstance(ev.get('session'), dict):
                raise ProbeError('Missing offered session configuration.')
            if (self.asr_only or self.black_box_fixture) and self.offered is not None:
                raise ProbeError('Repeated session.created; session generation changed or uncertain.')
            self.offered = ev['session']
        elif kind == 'session.updated':
            value = ev.get('session')
            if not isinstance(value, dict):
                raise ProbeError('Missing acknowledged session configuration.')
            self.acknowledged = value
            if self.asr_only or self.black_box_fixture:
                offered_id = (self.offered or {}).get('id')
                if offered_id is not None and value.get('id') != offered_id:
                    raise ProbeError('Acknowledged session generation differs from session.created.')
                if self.requested is None or not requested_subset(self.requested, value):
                    raise ProbeError('Requested tool-less transcription configuration not acknowledged; stop before further audio.')
        elif kind == 'error':
            raise ProbeError('Server returned a protocol error; raw payload withheld.')

    def ready_outputs(self):
        outputs = []
        if self.asr_only:
            return outputs
        # Deliberately do not guess across correction, repeated VAD items or reconnect.
        if len(self.users) != 1:
            return outputs
        record = self.users[self.current]
        if not record['stopped'] or not record['text'] or not record['text'].strip():
            return outputs
        for cid, call in self.calls.items():
            if call['sent'] or call['candidate_user_item_id'] != self.current:
                continue
            call['sent'] = True  # reserve before the sender can yield; never retry uncertain output
            outputs.append({'type': 'conversation.item.create', 'item': {
                'type': 'function_call_output', 'call_id': cid, 'output': STANDIN}})
        return outputs

    def summary(self):
        config = {'requested_sha256': None, 'acknowledged_sha256': None,
                  'requested_equals_acknowledged': None, 'backoffice': 'UNKNOWN', 'model_build': 'UNKNOWN',
                  'offered_sha256': None, 'transcription_requested': False, 'transcription_acknowledged': False}
        for name, value in (('offered', self.offered), ('requested', self.requested), ('acknowledged', self.acknowledged)):
            if value is not None:
                config[name + '_sha256'] = digest(json.dumps(value, sort_keys=True, ensure_ascii=True))
        if self.requested is not None and self.acknowledged is not None:
            # Server adds defaults/session identity; compare each requested field, not whole envelopes.
            config['transcription_requested'] = transcription_enabled(self.requested)
            config['transcription_acknowledged'] = transcription_enabled(self.acknowledged)
            config['requested_equals_acknowledged'] = requested_subset(self.requested, self.acknowledged)
        config['tool_choice_none_acknowledged'] = bool(self.acknowledged is not None
                                                      and self.acknowledged.get('tool_choice') == 'none')
        config['empty_client_tools_acknowledged'] = bool(self.acknowledged is not None
                                                        and self.acknowledged.get('tools') == [])
        config['session_generation_matches'] = (None if self.offered is None or self.acknowledged is None or self.offered.get('id') is None
                                                else self.offered.get('id') == self.acknowledged.get('id'))
        return dict(queries=[{'item_id': item, 'stopped': value['stopped'],
                               'completed': value['text'] is not None, 'current_window': item == self.current,
                               'started_s': value['started_s'], 'stopped_s': value['stopped_s'],
                               'completed_s': value['completed_s'],
                               'audio_start_ms': value['audio_start_ms'], 'audio_end_ms': value['audio_end_ms'],
                               'text_chars': len(value['text'] or ''),
                               'text_sha256': digest(value['text']) if value['text'] is not None else None}
                              for item, value in self.users.items()],
                    calls=[dict(call_id=cid, **value) for cid, value in self.calls.items()], config=config,
                    event_counts={kind: sum(e['type'] == kind for e in self.events) for kind in sorted({e['type'] for e in self.events})},
                    output_audio_bytes=self.output_bytes, output_audio_sha256=self.audio_hash.hexdigest(),
                    output_text_chars=self.output_text_chars, output_text_sha256=self.output_text_hash.hexdigest(),
                    turn_binding=('AMBIGUOUS' if len(self.users) > 1 else ('SINGLE_FIXTURE_CANDIDATE_ONLY' if self.users else 'NO_INPUT_CANDIDATE')),
                    business_admission='DENIED_ASR_ONLY' if self.asr_only else 'NOT_PROVEN',
                    rejected_function_events=self.rejected_function_events, semantic_commit='NOT_PROVEN',
                    exact_speech_ownership='NOT_PROVEN', playback='NOT_OBSERVED', result_binding='NOT_PROVEN')


def fixture_pack():
    path = Path(__file__).with_name('fixtures') / 'showroom_v13.json'
    data = replay.parse_json(replay.read_bounded(path, 65536))
    if data.get('schema') != 'sophon-showroom-fixture-v13' or data.get('fictional') is not True:
        raise ProbeError('Expected the versioned fictional showroom fixture.')
    return data


def session_update(variant='P1', *, case_id=None):
    pack = fixture_pack()
    if variant not in ('P0', 'P1', 'P2'):
        raise ProbeError('Unknown prompt variant.')
    case = None
    if case_id is not None:
        case = next((c for c in pack['cases'] if c['id'] == case_id), None)
        if case is None:
            raise ProbeError('Unknown fixture case identity.')
    # Explicit source Chinese default, NOT untouched stock-effective instructions.
    instructions = pack['prompt_baseline']['instructions']
    if variant != 'P0':
        instructions += '\n' + pack['showroom_instructions']
    if variant == 'P2' and (case is None or case['scene'] == 'fixture-scene-1'):
        instructions += '\n' + pack['scene_instructions']
    return {'type': 'session.update', 'session': {
        'instructions': instructions, 'tools': [pack['tool']], 'tool_choice': 'auto',
        'output_modalities': ['audio'],
        'audio': {'input': {'format': {'type': 'audio/pcm', 'rate': 24000},
                            'transcription': {'enabled': True}},
                  'output': {'format': {'type': 'audio/pcm', 'rate': 24000}}}}}


def validate_candidate_pack(data):
    """Validate the closed offline pack before composing or creating output."""
    expected = {'C0': {'status': 'CONTROL'}, 'C1': {'status': 'PREVIEW_ONLY'},
                'C2': {'status': 'INACTIVE', 'examples': []}}
    if (type(data) is not dict or set(data) != {
            'schema', 'fictional', 'candidates', 'common_instructions', 'route_instructions'}
            or data['schema'] != 'sophon-showroom-prompt-upgrade-v1'
            or data['fictional'] is not True or data['candidates'] != expected
            or type(data['route_instructions']) is not dict
            or set(data['route_instructions']) != {'fixture', 's1b-direct'}):
        raise ProbeError('Invalid closed showroom candidate pack; C2 must remain INACTIVE without examples.')
    for value in (data['common_instructions'], *data['route_instructions'].values()):
        try:
            valid = (type(value) is str and bool(value.strip())
                     and len(value.encode('utf-8')) <= 16384
                     and not any(ord(c) < 32 and ord(c) not in (9, 10, 13) or ord(c) == 127 for c in value))
        except UnicodeError:
            valid = False
        if not valid:
            raise ProbeError('Candidate instructions must be nonempty bounded UTF-8 text.')
    return data


def candidate_pack(path=None):
    """Read only the opt-in pack; a path is accepted for offline parser checks."""
    if path is None:
        path = Path(__file__).with_name('fixtures') / 'showroom_prompt_upgrade_v1.json'
    return validate_candidate_pack(replay.parse_json(replay.read_bounded(path, 65536)))


def _direct_preview_sources():
    # The actual stdlib-only policy/constructor, not a copied schema or a live
    # gateway import. Construction allocates in-memory state only; never execute.
    name = '_sophon_probe_direct_preview'
    root = Path(__file__).with_name('sophon_live')
    for leaf in ('__init__.py', 's1_core.py', 's1_policy.py', 's1_routes.py'):
        replay.checked_path(root / leaf)
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, root / '__init__.py',
                                                     submodule_search_locations=[str(root)])
        package = importlib.util.module_from_spec(spec)
        sys.modules[name] = package
        spec.loader.exec_module(package)
    routes = importlib.import_module(name + '.s1_routes')
    core = importlib.import_module(name + '.s1_core')
    return routes, core


def candidate_preview(candidate, *, route='fixture', case_id=None, preview_session_id=None):
    """Compose an offline manifest; no socket, operation, budget or output write.

    Fixture C0 is byte-equivalent to case-appropriate P1/P2. Direct C0 uses
    the source S1B direct policy plus the same explicit Chinese baseline as C1.
    Direct snapshot identity is supplied by the caller, never runtime-bound.
    """
    if type(candidate) is not str or candidate not in ('C0', 'C1', 'C2'):
        raise ProbeError('Unknown offline candidate.')
    if candidate == 'C2':
        raise ProbeError('C2 is INACTIVE; examples and activation are not authorized.')
    if type(route) is not str or route not in ('fixture', 's1b-direct'):
        raise ProbeError('Unknown offline candidate route.')
    if route == 'fixture' and preview_session_id is not None:
        raise ProbeError('Fixture preview has no session snapshot identity.')
    if route == 's1b-direct' and (case_id is not None or type(preview_session_id) is not str
            or re.fullmatch(r'[A-Za-z0-9_-]{1,128}', preview_session_id) is None):
        raise ProbeError('S1B direct preview requires an explicit --preview-session-id and no historical --case-id.')
    pack, candidate_data = fixture_pack(), candidate_pack()
    base = pack['prompt_baseline']['instructions']
    scene = ''
    control_source = 'P1'
    source_hashes = {}
    if route == 'fixture':
        if case_id is not None and (type(case_id) is not str
                or not any(c['id'] == case_id for c in pack['cases'])):
            raise ProbeError('Unknown fixture case identity.')
        case = next((c for c in pack['cases'] if c['id'] == case_id), None)
        if case is None or case['scene'] == 'fixture-scene-1':
            scene, control_source = pack['scene_instructions'], 'P2'
        update = session_update(control_source, case_id=case_id)
        showroom = pack['showroom_instructions']
    else:
        routes, core = _direct_preview_sources()
        source = routes.RouteSession('s1_b', preview_session_id, s1b_direct_readonly=True)
        snapshot = core.ScriptCore(preview_session_id, direct_readonly=True).model_context()
        scene = ('Initial context snapshot (not current after tool results):\n'
                 + json.dumps(snapshot, ensure_ascii=False, sort_keys=True))
        if not source.instructions.endswith(scene):
            raise ProbeError('Source direct policy snapshot changed; review the offline control.')
        showroom = source.instructions[:-len(scene)].rstrip('\n')
        update = session_update('P1')
        update['session']['tools'] = source.tools  # exact flat direct_tools(), descriptions included
        update['session']['instructions'] = base + '\n' + source.instructions
        control_source = 'EXPLICIT_ZH_PLUS_SOURCE_S1B_DIRECT_POLICY'
        for leaf in ('s1_policy.py', 's1_routes.py', 's1_core.py'):
            source_hashes[leaf.replace('.py', '') + '_source_sha256'] = hashlib.sha256(
                replay.read_bounded(Path(__file__).with_name('sophon_live') / leaf, 262144)).hexdigest()
    if candidate == 'C1':
        showroom = candidate_data['common_instructions'] + '\n' + candidate_data['route_instructions'][route]
        update['session']['instructions'] = base + '\n' + showroom + ('\n' + scene if scene else '')
    instructions = update['session']['instructions']

    def canonical(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False)

    hashes = dict(common_native_default_sha256=digest(base), tools_sha256=digest(canonical(update['session']['tools'])),
                  scene_sha256=digest(scene), showroom_sha256=digest(showroom), instructions_sha256=digest(instructions),
                  candidate_pack_sha256=digest(canonical(candidate_data)),
                  native_tool_rule_source_sha256=hashlib.sha256(replay.read_bounded(
                      Path(__file__).resolve().parents[1] / 'tag/plugin/sophon_realtime/tools.py', 262144)).hexdigest(),
                  **source_hashes)
    return dict(schema=SCHEMA, status='dry-run', mode='candidate-preview', candidate=candidate, route=route,
                control_source=control_source, case_id=case_id, update=update, network_sessions=0,
                preview_identity_binding='OPERATOR_SUPPLIED_SNAPSHOT_ONLY' if route == 's1b-direct' else 'UNBOUND',
                layer_hashes=hashes, hash_scope='LOCAL_SOURCE_ONLY_NOT_SERVER_EFFECTIVE',
                runtime_effective_instructions='UNVERIFIED', instruction_chars=len(instructions),
                instruction_utf8_bytes=len(instructions.encode('utf-8')), token_count=None,
                token_count_status='NOT_MEASURED_NO_TOKENIZER_USED', comparison_scope='SAME_ROUTE_ONLY')


def asr_session_update():
    # Same source gateway transcription contract, no fixture/business function.
    # Empty effective tools do NOT establish server-internal BackOffice OFF.
    return {'type': 'session.update', 'session': {
        'instructions': '这是非敏感的语音识别连接测试。请用中文简短回应问候，不执行任何业务或工具。',
        'tools': [], 'tool_choice': 'none', 'output_modalities': ['audio'],
        'audio': {'input': {'format': {'type': 'audio/pcm', 'rate': 24000},
                            'transcription': {'enabled': True}},
                  'output': {'format': {'type': 'audio/pcm', 'rate': 24000}}}}}


def fixture_audio(audio, *, black_box_fixture=False, case_id=None):
    if type(black_box_fixture) is not bool:
        raise ProbeError('Diagnostic mode must be an explicit boolean.')
    allowed = audio.info['sha256'] in ALLOWED_WAV_SHA256
    if black_box_fixture:
        pack = fixture_pack()
        rows = [r for r in pack['measurements']['audio_bindings'] if r['case_id'] == case_id]
        if case_id != DIAGNOSTIC_CASE_ID or len(rows) != 1:
            raise ProbeError('Diagnostic audio requires the selected checked-in resolved_rear binding.')
        row = rows[0]
        allowed = (row.get('fictional') is True
                   and audio.info.get('sha256') == row['wav_sha256']
                   and audio.info.get('pcm_sha256') == row['pcm_sha256']
                   and hashlib.sha256(audio.pcm).hexdigest() == row['pcm_sha256']
                   and all(audio.info.get(k) == row[v] for k, v in (
                       ('sample_rate', 'sample_rate'), ('channels', 'channels'),
                       ('sample_width', 'sample_width'), ('duration_s', 'duration_s'), ('file_bytes', 'wav_bytes'))))
    if (not allowed or audio.info['sample_rate'] != 24000
            or not 0 < audio.info['duration_s'] <= 15 or len(audio.pcm) > 8 * 1024 * 1024):
        raise ProbeError('Fixture requires allowlisted nonsensitive PCM16 mono 24k WAV, at most15s.')


def validate_server_receipt(path, url):
    """An operator-supplied binding, never inferred from session.updated/ASR.

    The operator must independently verify this process/configuration. A JSON
    file alone is not attestation; retain its source evidence outside the repo.
    """
    data = replay.parse_json(replay.read_bounded(path, 16384))
    if (not isinstance(data, dict) or data.get('schema') != 'sophon-s1-fixture-server-v1'
            or data.get('url_sha256') != digest(url) or data.get('build') != '32B-Tag'
            or data.get('stock_backoffice_enabled') is not False
            or data.get('fixture_only_tools') is not True
            or not isinstance(data.get('evidence_sha256'), str)
            or not re.fullmatch('[0-9a-f]{64}', data['evidence_sha256'])):
        raise ProbeError('Fixture turn requires independently verified32BTag/BackOffice-OFF server binding.')
    return digest(json.dumps(data, sort_keys=True))


def _write_manifest(run, manifest):
    raw = json.dumps(manifest, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
    if len(raw) > MAX_METADATA:
        raise ProbeError('Manifest metadata byte budget exceeded.')
    with (run / 'manifest.json').open('xb') as stream:
        stream.write(raw)


def _artifact_bytes(root):
    total = 0
    for path in root.rglob('*'):
        replay.checked_path(path)
        if path.is_file():
            total += path.stat().st_size
            if total > MAX_ARTIFACTS:
                raise ProbeError('Task artifact byte budget exceeded.')
    return total


async def run_probe(url, out, *, connector=None, insecure_test_tls=False, nonsensitive_test=False,
                    audio=None, variant='P1', server_receipt=None, tail_s=8, asr_only=False, case_id=None,
                    black_box_fixture=False, proof_out=None):
    if type(variant) is not str or variant not in ('P0', 'P1', 'P2'):
        raise ProbeError('Candidate variants are offline-only; run_probe accepts only P0/P1/P2.')
    options = connection_options(url, insecure_test_tls=insecure_test_tls, nonsensitive_test=nonsensitive_test)
    if type(tail_s) not in (int, float) or not 0 <= tail_s <= 15:
        raise ProbeError('Tail must be finite,0..15s.')
    if type(asr_only) is not bool or (asr_only and (audio is None or server_receipt is not None or case_id is not None)):
        raise ProbeError('ASR-only requires a fixture WAV and cannot qualify a server receipt.')
    if (type(black_box_fixture) is not bool or (black_box_fixture and
            (asr_only or server_receipt is not None or audio is None or case_id != DIAGNOSTIC_CASE_ID))):
        raise ProbeError('Black-box fixture requires selected WAV/case and rejects ASR-only/server receipt.')
    receipt = None
    if audio is not None:
        fixture_audio(audio, black_box_fixture=black_box_fixture, case_id=case_id)
        if server_receipt is None and not asr_only and not black_box_fixture:
            raise ProbeError('Fixture turn requires verified server receipt; handshake needs none.')
        if not asr_only and not black_box_fixture:
            receipt = validate_server_receipt(server_receipt, url)
    if case_id is not None:
        bindings = fixture_pack()['measurements']['audio_bindings']
        bound = next((row for row in bindings if row['case_id'] == case_id), None)
        if audio is None or bound is None or audio.info['sha256'] != bound['wav_sha256']:
            raise ProbeError('A network case label requires its actual manifest-bound audio; never relabel a different WAV.')
    update = (asr_session_update() if asr_only else session_update(variant, case_id=case_id)) if audio else None
    root = replay.checked_path(out)
    root.mkdir(parents=True, exist_ok=True)
    if _artifact_bytes(root) > MAX_ARTIFACTS - MAX_METADATA:
        raise ProbeError('Insufficient remaining artifact budget.')
    recorder = Recorder(asr_only=asr_only, black_box_fixture=black_box_fixture)
    proof_root = replay.checked_path(proof_out) if proof_out is not None else root
    proof_root.mkdir(parents=True, exist_ok=True)
    if proof_root != root and _artifact_bytes(proof_root) > MAX_ARTIFACTS - MAX_METADATA:
        raise ProbeError('Insufficient remaining proof artifact budget.')
    ws, cancelled, failure = None, False, None
    protocol_tasks = []
    active = True
    start = time.monotonic()
    manifest = dict(schema=SCHEMA, status='running', url_sha256=digest(url),
                    mode='black-box-fixture' if black_box_fixture else ('asr-only' if asr_only else ('fixture-turn' if audio else 'capability-only')),
                    tls_server_identity='UNVERIFIED' if insecure_test_tls else 'NOT_ESTABLISHED',
                    tls_encrypted=False, tls_version=None, tls_cipher=None, server_receipt_sha256=receipt, native_internal_model_steps='UNKNOWN',
                    mario_requests=0, qwen_requests=0, client_business_requests=0, client_function_results=0,
                    server_internal_requests='UNKNOWN', client_function_results_sent=0, function_results=[],
                    client_event_counts={}, input_sent_bytes=0, tail_sent_bytes=0, phase='pre-connect',
                    wire_received_bytes=0, close_completed=False, input=audio.info if audio else None,
                    events=[], failure_kind=None, http_status=None)
    with SessionBudget(root) as budget:
        manifest['attempt'] = budget.attempt
        run = replay.new_run(proof_root)
        async def send(ev):
            if not active:
                raise ProbeError('Session ended; no further client messages permitted.')
            if asr_only and ev.get('type') not in ('session.update', 'input_audio_buffer.append'):
                raise ProbeError('ASR-only outbound event denied.')
            if black_box_fixture:
                kind = ev.get('type')
                if kind not in ('session.update', 'input_audio_buffer.append', 'conversation.item.create', 'response.create'):
                    raise ProbeError('Diagnostic outbound event denied.')
                if kind == 'conversation.item.create':
                    item = ev.get('item', {})
                    cid = item.get('call_id')
                    if (manifest['client_function_results'] or cid not in recorder.calls
                            or not recorder.calls[cid]['sent'] or item != {
                                'type': 'function_call_output', 'call_id': cid, 'output': STANDIN}):
                        raise ProbeError('Diagnostic result is not the single reserved owned STANDIN.')
                if kind == 'response.create' and (manifest['client_function_results_sent'] != 1
                        or manifest['client_event_counts'].get(kind)):
                    raise ProbeError('Diagnostic flush requires one sent result and is never retried.')
            counts = manifest['client_event_counts']
            counts[ev['type']] = counts.get(ev['type'], 0) + 1  # attempts; never retry uncertain sends
            if ev['type'] == 'conversation.item.create':
                manifest['client_function_results'] += 1
            await ws.send(json.dumps(ev, ensure_ascii=True))
            if ev['type'] == 'conversation.item.create':
                manifest['client_function_results_sent'] += 1
                manifest['function_results'].append({'call_id': ev['item']['call_id'],
                    'sent_s': round(time.monotonic() - recorder.started, 6)})
        async def receive():
            raw = await ws.recv()
            if not isinstance(raw, str):
                raise ProbeError('Expected text events.')
            manifest['wire_received_bytes'] += len(raw.encode('utf-8'))
            if manifest['wire_received_bytes'] > MAX_OUTPUT:
                raise ProbeError('Total incoming wire byte budget exceeded.')
            ev = decode_event(raw)
            if ((asr_only or black_box_fixture) and ev['type'] in ('input_audio_buffer.speech_started', 'input_audio_buffer.speech_stopped',
                    'conversation.item.input_audio_transcription.completed')
                    and not manifest['client_event_counts'].get('input_audio_buffer.append')):
                raise ProbeError('Input event arrived before this session fixture stream; source ownership uncertain.')
            recorder.observe(ev)
            return ev
        async def dialogue():
            nonlocal ws
            connect = connector or replay.network_connect
            manifest['phase'] = 'connecting'
            ws = await asyncio.wait_for(connect(url, **options), OPEN_SECONDS)
            manifest['tls_encrypted'] = True
            manifest['tls_server_identity'] = 'UNVERIFIED' if insecure_test_tls else 'verified-by-default-context'
            transport = getattr(ws, 'transport', None)
            tls = transport.get_extra_info('ssl_object') if transport is not None else None
            if tls is not None:
                manifest['tls_version'] = tls.version()
                manifest['tls_cipher'] = tls.cipher()
            manifest['phase'] = 'await-created'
            first = await asyncio.wait_for(receive(), OPEN_SECONDS)
            if first['type'] != 'session.created':
                raise UnexpectedProtocol('Candidate did not expose Realtime session.created.')
            manifest['handshake_s'] = round(time.monotonic() - start, 6)
            if audio is None:
                manifest['status'] = 'capability-observed'
                return
            manifest['phase'] = 'await-config'
            recorder.set_requested(update['session'])
            await send(update)
            deadline = time.monotonic() + OPEN_SECONDS
            while True:
                ev = await asyncio.wait_for(receive(), max(0, deadline - time.monotonic()))
                if ev['type'] == 'session.updated':
                    if recorder.summary()['config']['requested_equals_acknowledged'] is not True:
                        raise ProbeError('Requested session configuration not acknowledged; no audio sent.')
                    break
            manifest['phase'] = 'streaming'
            # Concurrent receive/send so native output cannot deadlock paced input.
            async def sender():
                step = 2400 * 2
                due = time.monotonic()
                for offset in range(0, len(audio.pcm), step):
                    raw = audio.pcm[offset:offset + step]
                    await send({'type': 'input_audio_buffer.append', 'audio': base64.b64encode(raw).decode('ascii')})
                    manifest['input_sent_bytes'] += len(raw)
                    due += len(raw) / 48000
                    await asyncio.sleep(max(0, due - time.monotonic()))
                # Existing gateway feeds idle silence; explicit tail also gives the client
                # a defined end horizon. No manual commit: it can duplicate native turns.
                for _ in range(int(tail_s * 10)):
                    await send({'type': 'input_audio_buffer.append', 'audio': base64.b64encode(bytes(step)).decode('ascii')})
                    manifest['tail_sent_bytes'] += step
                    # Keep tail pacing on the fixture clock; relative sleeps
                    # accumulate send/timer delay against the fixed horizon.
                    due += step / 48000
                    await asyncio.sleep(max(0, due - time.monotonic()))
            task = asyncio.create_task(sender())
            protocol_tasks.append(task)
            try:
                end = time.monotonic() + audio.info['duration_s'] + tail_s + 1
                while time.monotonic() < end:
                    try:
                        await asyncio.wait_for(receive(), end - time.monotonic())
                    except TimeoutError:
                        break
                    for output in recorder.ready_outputs():
                        await send(output)
                        await send({'type': 'response.create'})
                if not task.done():
                    raise ProbeError('Fixture sender exceeded its bounded stream horizon.')
                task.result()
            finally:
                if not task.done():
                    task.cancel()
            if asr_only:
                completed = any(q['completed'] and q['stopped'] and q['text_chars']
                                for q in recorder.summary()['queries'])
                manifest['status'] = 'asr-completed-not-qualified' if completed else 'asr-not-observed'
            elif black_box_fixture:
                if not recorder.calls:
                    status = 'diagnostic-no-call'
                elif not manifest['client_function_results_sent']:
                    status = 'diagnostic-missing-asr'
                else:
                    sent_s = manifest['function_results'][0]['sent_s']
                    post = any(e['elapsed_s'] > sent_s and e.get('response_id')
                               and e['type'] in ('response.created', 'response.output_audio.delta', 'response.done')
                               for e in recorder.events)
                    status = 'diagnostic-roundtrip-observed' if post else 'diagnostic-no-post-result-response'
                manifest['status'] = status
            else:
                manifest['status'] = 'fixture-observed-not-qualified'
        try:
            await asyncio.wait_for(dialogue(), SESSION_SECONDS)
        except asyncio.CancelledError:
            cancelled = True
            failure = 'CancelledError'
        except Exception as exc:
            failure = type(exc).__name__
            if isinstance(exc, ProbeError):
                manifest['failure_reason'] = str(exc)  # local constant, never raw server exception
            response = getattr(exc, 'response', None)
            status = getattr(response, 'status_code', None)
            if type(status) is int and 100 <= status <= 599:
                manifest['http_status'] = status
        finally:
            active = False  # invalidate before cancellation/close can yield
            for task in protocol_tasks:
                if not task.done():
                    task.cancel()
            owned = list(protocol_tasks)
            close_task = None
            if ws is not None:
                # Bound transport AND sender joins; cancellation does not prove closure.
                close_task = asyncio.create_task(ws.close(), name='s1-probe-transport-close')
                owned.append(close_task)
            cleanup = asyncio.create_task(replay._drain_owned(owned, CLOSE_SECONDS, ignore_errors=protocol_tasks),
                                          name='s1-probe-cleanup')
            (failed, pending, _), interrupted = await replay._await_cleanup(cleanup)
            manifest['cleanup_pending'] = pending
            manifest['close_completed'] = bool(close_task is not None and close_task.done()
                and not close_task.cancelled() and close_task.exception() is None)
            if failed:
                failure = failure or 'CloseFailed'
                budget.release_allowed = False  # uncertainty is not another connection allowance
            if interrupted:
                cancelled, failure = True, 'CancelledError'
            if failure:
                manifest['status'], manifest['failure_kind'] = 'failed', failure
            manifest['elapsed_s'] = round(time.monotonic() - start, 6)
            manifest['evidence'], manifest['events'] = recorder.summary(), recorder.events
            _write_manifest(run, manifest)
        if cancelled:
            raise asyncio.CancelledError
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, help='Reuse the same task output/budget directory.')
    parser.add_argument('--url', help='Explicit selected S1 candidate WSS URL; never inferred from S2.')
    parser.add_argument('--connect', action='store_true', help='Reserve one session; handshake only unless --wav supplied.')
    parser.add_argument('--wav', help='Allowlisted <=15s fixture; full fixture network mode requires --server-receipt.')
    parser.add_argument('--asr-only', action='store_true', help='Tool-less transcription diagnostic, not server qualification; offline unless --connect.')
    parser.add_argument('--black-box-fixture', action='store_true', help='One fictional STANDIN roundtrip; no build/BO qualification; requires selected case/WAV.')
    parser.add_argument('--proof-out', help='Optional proof directory; --out still owns the SAME durable session budget.')
    parser.add_argument('--server-receipt', help='External verified server/build/stock-planner evidence binding.')
    parser.add_argument('--variant', choices=('P0', 'P1', 'P2'))
    parser.add_argument('--candidate', choices=('C0', 'C1', 'C2'), help='Opt-in offline policy preview only; C2 stays INACTIVE.')
    parser.add_argument('--candidate-route', choices=('fixture', 's1b-direct'), help='Candidate schema route; default fixture. Never a live routing switch.')
    parser.add_argument('--preview-session-id', help='Operator-supplied S1B snapshot label only; not runtime-bound.')
    parser.add_argument('--case-id', help='Fixture label; P2 scene only when confirmed for this case. Playback context is not synthesized.')
    parser.add_argument('--tail', type=float, default=None, help='Tail seconds, default 8; not valid with --candidate.')
    parser.add_argument('--insecure-test-tls', action='store_true')
    parser.add_argument('--nonsensitive-test', action='store_true')
    args = parser.parse_args(argv)
    try:
        preview = None
        if args.candidate is not None:
            if (args.connect or args.asr_only or args.black_box_fixture
                    or args.insecure_test_tls or args.nonsensitive_test
                    or any(value is not None for value in (args.url, args.wav, args.proof_out,
                           args.server_receipt, args.variant, args.tail))):
                raise ProbeError('Candidates are offline preview only; network/audio/execution options are not allowed.')
            preview = candidate_preview(args.candidate, route=args.candidate_route or 'fixture',
                                        case_id=args.case_id, preview_session_id=args.preview_session_id)
        elif args.candidate_route is not None or args.preview_session_id is not None:
            raise ProbeError('Candidate route/snapshot options require explicit --candidate.')
        if args.asr_only and (not args.wav or args.server_receipt or args.variant is not None or args.case_id is not None):
            raise ProbeError('ASR-only requires --wav, without --server-receipt or --variant.')
        if args.black_box_fixture and (args.asr_only or args.server_receipt or not args.wav or args.case_id != DIAGNOSTIC_CASE_ID):
            raise ProbeError('Black-box fixture requires --wav/selected --case-id and no ASR-only/server receipt.')
        audio = replay.load_wav(args.wav) if args.wav else None
        if audio:
            fixture_audio(audio, black_box_fixture=args.black_box_fixture, case_id=args.case_id)
        if not args.connect:
            if args.url or args.insecure_test_tls or args.nonsensitive_test or args.server_receipt:
                raise ProbeError('Network options require explicit --connect.')
            root = replay.checked_path(args.proof_out or args.out)
            root.mkdir(parents=True, exist_ok=True)
            if _artifact_bytes(root) > MAX_ARTIFACTS - MAX_METADATA:
                raise ProbeError('Insufficient remaining artifact budget.')
            run = replay.new_run(root / 'offline')
            _write_manifest(run, preview if preview is not None else dict(schema=SCHEMA, status='dry-run', input=audio.info if audio else None,
                                      mode='black-box-fixture' if args.black_box_fixture else ('asr-only' if args.asr_only else 'fixture-preview'),
                                      update=asr_session_update() if args.asr_only else session_update(args.variant or 'P1', case_id=args.case_id), case_id=args.case_id, network_sessions=0))
        else:
            run = asyncio.run(run_probe(args.url, args.out, insecure_test_tls=args.insecure_test_tls,
                                         nonsensitive_test=args.nonsensitive_test, audio=audio,
                                         variant=args.variant or 'P1', server_receipt=args.server_receipt, tail_s=8 if args.tail is None else args.tail, asr_only=args.asr_only, case_id=args.case_id,
                                         black_box_fixture=args.black_box_fixture, proof_out=args.proof_out))
        # Output paths contain no endpoint/credentials/transcripts.
        print(str(run))
        status = json.loads((run / 'manifest.json').read_text(encoding='ascii'))['status']
        return 1 if status == 'failed' else 0
    except (ProbeError, replay.ReplayError, OSError) as exc:
        print('Probe stopped: ' + (str(exc) if isinstance(exc, (ProbeError, replay.ReplayError)) else type(exc).__name__), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
