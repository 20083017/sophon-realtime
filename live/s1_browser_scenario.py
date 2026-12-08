"""Bounded scenario reduction and offline evidence verification; no transport."""
from __future__ import annotations
import hashlib
import math
import os
from pathlib import Path
import re
import sys
import uuid
import json

SCENARIO = 's1b-tool-flow'
MANIFEST_SHA256 = '82fa72a1822f856bad802873c4d601ee569ab31dca52a1a222b338c2765137c1'
ANNOTATION_KIND = 'user_approved_energy_estimate_v1'
TEXTS = ('你好。', '请查询虚构车辆 DEMO_CAR 是否可用，有几个座位。', '刚才我们查询的车辆标识是什么？')
SEQUENCE_SCHEMA = 'sophon.s1.browser-sequence.v1'
APPLICATION_SCHEMA = 'sophon.s1.application-observation.v2'
CURRENT_APPLICATION_SCHEMA = 'sophon.s1.application-observation.v3'
DIRECT_APPLICATION_SCHEMA = 'sophon.s1.application-observation.v4'
DIRECT_SCENARIO = 's1b-direct-tool-flow'
DIRECT_SEQUENCE_SCHEMA = 'sophon.s1.browser-sequence.v2'
LEGACY_APPLICATION_SCHEMA = 'sophon.s1.application-observation.v1'
MAX_TEXT = 4096
MAX_EVENTS = 1024
MAX_VIDEO_BYTES = 32 * 1024 * 1024
FACTS = {'source': 'synthetic_fixture', 'vehicle_id': 'DEMO_CAR', 'available': True, 'seats': 4, 'synthetic': True}


def api():
    # -m execution owns the driver as __main__; never import/instantiate a second driver.
    main = sys.modules.get('__main__')
    if getattr(getattr(main, '__spec__', None), 'name', None) == 'live.s1_browser_smoke':
        return main
    from live import s1_browser_smoke
    return s1_browser_smoke


def reject(code='scenario_evidence_invalid'):
    raise api().SmokeError(code, 5)


def alias(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
        reject()
    return value


def text(value):
    if (not isinstance(value, str) or not 0 < len(value) <= MAX_TEXT
            or any(ord(c) < 32 and c not in '\n\t' for c in value)):
        reject('scenario_text_invalid_or_oversize')
    return value


def tool_arguments(name, raw):
    value = api().parse_json(raw) if isinstance(raw, str) else raw
    expected = {'target_script': 'Script_4'} if name == 'switch_script' else {
        'skill': 'vehicle_query', 'params': {'vehicle_id': 'DEMO_CAR'}} if name == 'mario_skill' else None
    if expected is None or value != expected:
        reject('scenario_tool_arguments_not_closed_fixture')
    return expected



def reply_facts_qualified(turn, value):
    """Bounded scenario assertions, not a general natural-language evaluator."""
    value = text(value)
    if turn == 1:
        return True
    if not re.search(r'DEMO(?:[_ -]+)?CAR', value, re.IGNORECASE):
        return False
    if turn == 3:
        return True
    if re.search(r'不可用|无法|不知道|不确定|无库存|没有库存|暂无|unknown|unavailable|not(?:\s+\w+){0,3}\s+available', value, re.IGNORECASE):
        return False
    if not re.search(r'可用|available', value, re.IGNORECASE):
        return False
    chinese = r'[零一二三四五六七八九十百两\d]+'
    counts = re.findall('(' + chinese + r')\s*个?\s*(?:座位|座)', value)
    counts += re.findall(r'(?:座位数(?:量)?|座位)\s*[:：为是]?\s*(' + chinese + ')', value)
    counts += re.findall(r'(\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten)[ -]*(?:seats?|seater)', value, re.IGNORECASE)
    counts += re.findall(r'seats?\s*[:=]\s*(\d+|four)', value, re.IGNORECASE)
    return bool(counts) and all(count.lower() in ('4', '四', 'four') for count in counts)


def validate_manifest(manifest):
    """Validate sample-domain estimates; the file pin separately binds user approval."""
    if (not isinstance(manifest, dict) or set(manifest) != {
            'schema', 'scenario', 'version', 'provenance', 'turns',
            'speech_end_annotation_provenance'}
            or manifest['schema'] != 'sophon.s1b-scenario.v1'
            or manifest['scenario'] != SCENARIO
            or type(manifest['version']) is not int or manifest['version'] != 1
            or not isinstance(manifest['turns'], list) or len(manifest['turns']) != 3):
        reject('scenario_manifest_invalid')
    provenance = manifest['speech_end_annotation_provenance']
    expected = dict(annotation_kind=ANNOTATION_KIND,
        review_status='user_reviewed_energy_proposals', approved_utc='2026-12-08',
        method='last_rms_window_at_or_above_threshold_plus_one_guard',
        window_samples=120, threshold_dbfs=-60, guard_samples=120,
        sample_domain='fixture_source_pcm16le', endpoint_convention='half_open_exclusive',
        linguistic_ground_truth=False, uncertainty='threshold_sensitivity_not_confidence_bounds',
        sensitivity_thresholds_dbfs=[-45, -65])
    if (not isinstance(provenance, dict) or provenance != expected
            or provenance['linguistic_ground_truth'] is not False
            or any(type(provenance[k]) is not int for k in
                   ('window_samples', 'threshold_dbfs', 'guard_samples'))
            or any(type(v) is not int for v in provenance['sensitivity_thresholds_dbfs'])):
        reject('scenario_annotation_invalid')
    for i, entry in enumerate(manifest['turns']):
        if (not isinstance(entry, dict) or set(entry) != {
                'turn', 'file', 'text', 'sha256', 'pcm_sha256', 'sample_rate_hz',
                'samples', 'speech_end_sample', 'speech_end_sensitivity_samples'}
                or type(entry['turn']) is not int or entry['turn'] != i+1
                or entry['file'] != f'turn{i+1}.wav' or entry['text'] != TEXTS[i]
                or any(not isinstance(entry[k], str) or
                       re.fullmatch(r'[0-9a-f]{64}', entry[k]) is None
                       for k in ('sha256', 'pcm_sha256'))):
            reject('scenario_manifest_invalid')
        end, samples = entry['speech_end_sample'], entry['samples']
        interval = entry['speech_end_sensitivity_samples']
        if (type(entry['sample_rate_hz']) is not int or entry['sample_rate_hz'] != 24000
                or type(samples) is not int or not 0 < samples <= 24000*60
                or type(end) is not int or not 0 <= end <= samples
                or not isinstance(interval, list) or len(interval) != 2
                or any(type(v) is not int for v in interval)
                or not 0 <= interval[0] <= end <= interval[1] <= samples):
            reject('scenario_annotation_invalid')
    return manifest


def load_manifest(root):
    raw = api().bounded_file(root / 'cases/s1b-tool-flow-v1/manifest.json', 16384)
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        reject('scenario_manifest_pin_invalid')
    return validate_manifest(api().parse_json(raw))


def validate_scenario_audio(audio, entry):
    """Bind an estimate to the decoded, unresampled pinned source PCM."""
    if (audio.info['sha256'] != entry['sha256']
            or audio.info['pcm_sha256'] != entry['pcm_sha256']
            or hashlib.sha256(audio.pcm).hexdigest() != entry['pcm_sha256']
            or type(audio.info['sample_rate']) is not int
            or audio.info['sample_rate'] != entry['sample_rate_hz']
            or audio.info['channels'] != 1 or audio.info['sample_width'] != 2
            or len(audio.pcm) != entry['samples']*2):
        reject('scenario_fixture_pin_invalid')


def load_scenario(root):
    manifest = load_manifest(root)
    folder = root / 'cases/s1b-tool-flow-v1'
    audios = []
    for entry in manifest['turns']:
        audio = api().replay.load_wav(api().checked_path(folder / entry['file']))
        validate_scenario_audio(audio, entry)
        audios.append(audio)
    return tuple(audios)


class Sequence:
    """One owner for private records and three-turn reply qualification."""
    schema = SEQUENCE_SCHEMA
    scenario = SCENARIO
    required_tools = ('switch_script', 'mario_skill')

    def __init__(self, retain=False):
        self.retain, self.records = retain, []
        self.origin = 's1_sequence_' + uuid.uuid4().hex
        self.seq = self.turn = 0
        self.session = None
        self.ready = self.disconnected = self.failed = False
        self.inputs, self.responses, self.calls = {}, {}, {}
        self.completed = []
        self.tool_responses = set()

    def emit(self, event, *, owner_turn=None, **data):
        self.seq += 1
        if self.seq > MAX_EVENTS:
            reject('sequence_event_budget_exhausted')
        record = dict(schema=self.schema, seq=self.seq, event=event, scenario=self.scenario,
            scenario_turn=self.turn if owner_turn is None else owner_turn, session_id=self.session, native_session_id=None, turn_id=None,
            generation_id=None, delivery_id=None, speculative_release='unknown', trace_complete=False,
            **api().timed_record(self.origin), **data)
        if self.retain:
            self.records.append(record)
        return record

    def begin(self, audio):
        if not self.ready or self.disconnected or self.failed or len(self.completed) != self.turn or self.turn >= 3:
            reject('scenario_input_gate_refused')
        self.turn += 1
        self.emit('input_sent', fixture_text=TEXTS[self.turn-1], fixture_sha256=audio.info['sha256'],
            sample_start=0, sample_end=len(audio.pcm)//2, consumed_samples=len(audio.pcm)//2,
            sample_rate_hz=24000, sample_domain='fixture_source_pcm16le',
            boundary='before_controlled_source_start_not_asr_receipt')

    def frame(self, direction, event):
        kind = event.get('type')
        if direction != 'received':
            return
        if kind == 'session.created':
            sid = alias((event.get('session') or {}).get('id'))
            if self.session is not None:
                reject('scenario_duplicate_session')
            self.session = sid
            self.emit('session_created')
        elif kind == 'session.updated':
            if not self.session or (event.get('session') or {}).get('id') != self.session:
                reject('scenario_readiness_invalid')
            if not self.ready:
                self.ready = True
                self.emit('session_ready')
        elif kind == 'error':
            self.failed = True
            self.emit('server_error', status='failed_payload_omitted')
        elif kind == 'conversation.item.input_audio_transcription.completed':
            item = alias(event.get('item_id'))
            if self.turn == 0 or item in self.inputs or self.turn in self.inputs.values():
                reject('scenario_duplicate_or_unsolicited_input')
            self.inputs[item] = self.turn
            self.emit('input_transcription', input_id=item, text=text(event.get('transcript')))
        elif kind == 'response.function_call_arguments.done':
            call, name = alias(event.get('call_id')), event.get('name')
            args = tool_arguments(name, event.get('arguments'))
            rid = alias(event.get('response_id'))
            self.tool_responses.add(rid)
            if self.turn != 2 or call in self.calls:
                reject('scenario_duplicate_or_unexpected_tool')
            if [n for n, _ in self.calls.values()] != ([] if name == 'switch_script' else ['switch_script']):
                reject('scenario_tool_order_invalid')
            if self.turn not in self.inputs.values():
                reject('scenario_tool_input_unbound')
            self.calls[call] = (name, self.turn)
            self.emit('tool_proposal', call_id=call, tool_name=name, arguments=args, response_id=rid,
                      input_id=next(k for k, v in self.inputs.items() if v == self.turn))
        elif kind in ('response.output_audio.delta', 'response.output_audio_transcript.done', 'response.done'):
            rid = alias(event.get('response_id') or (event.get('response') or {}).get('id'))
            if not self.turn:
                reject('scenario_unsolicited_reply')
            if rid not in self.responses and len(self.responses) >= 128:
                reject('scenario_response_budget_exhausted')
            response = self.responses.setdefault(rid, dict(turn=self.turn, samples=0, nonzero=0,
                                                           text=None, done=False, item=None, final_text_tool_count=None))
            if response['turn'] != self.turn or response['done']:
                reject('scenario_response_order_invalid')
            if kind == 'response.output_audio.delta':
                count, nonzero, _ = api().pcm_summary(event.get('delta'))
                response['samples'] += count
                response['nonzero'] += nonzero
                item = alias(event.get('item_id'))
                if response['item'] not in (None, item):
                    reject('scenario_multiple_audio_items_unqualified')
                response['item'] = item
            elif kind == 'response.output_audio_transcript.done':
                if response['text'] is not None:
                    reject('scenario_duplicate_final_text')
                value = event.get('transcript')
                response['text'] = '' if value == '' else text(value)
                response['final_text_tool_count'] = len(self.calls)
                # Empty audio transcripts are valid nonverbal/interim output,
                # never a meaningful final reply. Preserve all nonempty text.
                if response['text']:
                    self.emit('assistant_transcript', response_id=rid, text=response['text'])
            else:
                status = (event.get('response') or {}).get('status')
                if status != 'completed':
                    self.failed = True
                response['done'] = True
                self.emit('response_done', response_id=rid,
                    status='completed' if status == 'completed' else 'not_completed',
                    spoken_reply=bool(response['samples'] and response['text']))

    def drained(self, snapshot):
        if self.failed or self.disconnected or not snapshot.get('has_session'):
            reject('scenario_failed_or_disconnected')
        if not self.turn or self.turn in self.completed or self.turn not in self.inputs.values():
            return False
        if self.turn == 2 and [n for n, _ in self.calls.values()] != list(self.required_tools):
            return False  # An interim reply cannot finish the required tool turn.
        replies = [(rid, r) for rid, r in self.responses.items() if r['turn'] == self.turn
                   and r['done'] and r['text'] and r['nonzero'] and rid not in self.tool_responses
                   and (self.turn != 2 or r['final_text_tool_count'] == len(self.required_tools))]
        if len(replies) > 1:
            reject('scenario_multiple_final_replies')
        if not replies:
            return False  # Tool-only response.done is not completed speech.
        rid, response = replies[0]
        drain = snapshot.get('drain')
        if (not isinstance(drain, dict) or drain.get('response_id') != rid
                or drain.get('item_id') != response['item'] or drain.get('status') != 'complete'
                or drain.get('sample_end') != response['samples']
                or drain.get('consumed_samples') != response['samples']
                or snapshot.get('player_active') is not False):
            return False
        if self.turn == 2 and [n for n, _ in self.calls.values()] != list(self.required_tools):
            reject('scenario_required_tool_proposals_missing')
        if not reply_facts_qualified(self.turn, response['text']):
            reject('scenario_reply_facts_unqualified')
        render = api().render_summary(snapshot.get('render'))
        if not render or render['sample_end'] != response['samples']:
            reject('scenario_render_unbound')
        self.completed.append(self.turn)
        self.emit('reply_render_drained', response_id=rid, item_id=response['item'],
            sample_start=0, sample_end=response['samples'], consumed_samples=response['samples'],
            sample_rate_hz=24000, sample_domain='transmitted_source_pcm', render_observation=render)
        return True

    def write(self, output):
        if not self.retain:
            return
        tool = api()
        with tool.checked_path(output / 'sequence.jsonl', exists=False).open('x', encoding='utf-8') as target:
            for record in self.records:
                target.write(json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(',', ':')) + '\n')
        lines = ['# Private S1B conversation', '', 'Recorder order only; native trace incomplete.', '']
        for record in self.records:
            value = record.get('fixture_text') or record.get('text')
            if record['event'] == 'tool_proposal':
                value = (record['tool_name'] + ' ' + json.dumps(record['arguments'], ensure_ascii=False)
                         + ' (proposal only; execution is in collected application evidence)')
            if value:
                lines.append(f"Turn {record['scenario_turn']} / {record['event']} / seq {record['seq']}")
                lines.extend('    ' + line for line in value.splitlines())
                lines.append('')
        with tool.checked_path(output / 'conversation.md', exists=False).open('x', encoding='utf-8') as target:
            target.write('\n'.join(lines))


def read_jsonl(path, schema, order_key):
    raw = api().bounded_file(path, 2 * 1024 * 1024)
    rows, origins = [], {}
    schemas = (schema,) if isinstance(schema, str) else schema
    for line in raw.splitlines():
        if len(rows) >= MAX_EVENTS:
            reject('evidence_event_budget_exhausted')
        row = api().parse_json(line)
        if (not isinstance(row, dict) or row.get('schema') not in schemas
                or (rows and row.get('schema') != rows[0]['schema'])
                or type(row.get(order_key)) is not int or row[order_key] != len(rows) + 1
                or row.get('clock_domain') != 'backend_monotonic'
                or not isinstance(row.get('clock_origin'), str) or not 1 <= len(row['clock_origin']) <= 128
                or type(row.get('mono_ms')) not in (int, float)
                or not math.isfinite(row['mono_ms']) or row['mono_ms'] < 0):
            reject()
        api().utc(row.get('ts_utc'))
        origin = row['clock_origin']
        high_water = origins.get(origin, 0)
        if row['mono_ms'] < high_water:
            # A genuine receipt inside awaited output-send may be emitted only
            # after that write succeeds. Preserve its real sample: permit this
            # one deferred observation, never unrelated clock regressions.
            previous = rows[-1] if rows else {}
            executions = [r for r in rows if r.get('event') == 'tool_execution_completed'
                          and r.get('call_id') == row.get('call_id')]
            if not (row['schema'] in (APPLICATION_SCHEMA, CURRENT_APPLICATION_SCHEMA, DIRECT_APPLICATION_SCHEMA)
                    and row.get('event') == 'tool_result_accepted'
                    and previous.get('event') == 'tool_result_submitted'
                    and previous.get('call_id') == row.get('call_id')
                    and previous.get('clock_origin') == origin
                    and len(executions) == 1
                    and executions[0].get('clock_origin') == origin
                    and executions[0]['mono_ms'] <= row['mono_ms'] <= previous['mono_ms']):
                reject('evidence_clock_order_invalid')
        origins[origin] = max(high_water, row['mono_ms'])
        rows.append(row)
    if not rows:
        reject('evidence_empty')
    return rows


def verify_recording(run_dir, application_evidence):
    """Offline read-only join; unknown/malformed evidence is incomplete, never a session."""
    tool = api()
    try:
        base = tool.checked_path(Path(os.environ['LOCALAPPDATA']) / 'Sophon/evidence')
        directory, evidence = tool.checked_path(run_dir), tool.checked_path(application_evidence)
        if not directory.is_relative_to(base) or directory == base or not evidence.is_relative_to(base):
            reject('private_evidence_path_required')
        summary = tool.parse_json(tool.bounded_file(directory / 'summary.json', 256 * 1024))
        direct_mode = summary.get('scenario') == DIRECT_SCENARIO
        selected_scenario = DIRECT_SCENARIO if direct_mode else SCENARIO
        if direct_mode and not {'ui_mode','ui_mode_verified','ui_presentation'}<=set(summary):
            reject('browser_ui_mode_unconfirmed')
        if any(k in summary for k in ('ui_mode', 'ui_mode_verified', 'ui_presentation')):
            mode, ui = summary.get('ui_mode'), summary.get('ui_presentation')
            if (mode not in ('debug', 'release') or summary.get('ui_mode_verified') is not True
                    or type(ui) is not dict or set(ui) != {'ui_mode', 'ui_asr_enabled', 'ui_mode_acknowledged', 'input_caption_count', 'asr_status_hidden'}
                    or ui['ui_mode'] != mode or ui['ui_asr_enabled'] is not (mode == 'debug')
                    or ui['ui_mode_acknowledged'] is not True or ui['asr_status_hidden'] is not (mode == 'release')
                    or type(ui['input_caption_count']) is not int
                    or (ui['input_caption_count'] < 0 or (mode == 'release' and ui['input_caption_count'] != 0)
                        or (mode == 'debug' and ui['input_caption_count'] == 0
                            and (not direct_mode or summary.get('observations', {}).get('max_input_transcript_chars', 0) > 0)))
                    or summary.get('observations', {}).get('ui_mode') != mode
                    or summary.get('observations', {}).get('ui_asr_enabled') is not (mode == 'debug')):
                reject('browser_ui_mode_unconfirmed')
        if (summary.get('schema') != 'sophon.s1-browser-smoke.v1'
                or summary.get('attempt_claimed') is not True or summary.get('record_sequence') is not True
                or summary.get('socket_attempts_observed') != 1
                or summary.get('gateway_session_created_observed') is not True
                or summary.get('reserved_human_sessions') != 1
                or summary.get('dev_ignore_session_allowance', False) is not False
                or summary.get('scenario') != selected_scenario or summary.get('scenario_turns_completed') != 3
                or summary.get('result') != 'scenario_browser_complete_application_evidence_required'
                or summary.get('human_reserve_available_after') is not True
                or not all(summary.get('cleanup', {}).get(k) is True for k in
                           ('session_stop_ack','browser_reaped','profile_removed','padded_fixture_removed','media_closed'))):
            reject('browser_recording_incomplete')
        rows = read_jsonl(directory / 'sequence.jsonl', DIRECT_SEQUENCE_SCHEMA if direct_mode else SEQUENCE_SCHEMA, 'seq')
        validate_sequence(rows, summary, direct=direct_mode)
        allowed = {'session_created','session_ready','input_sent','input_transcription','tool_proposal',
            'assistant_transcript','response_done','reply_render_drained','browser_closed','video_completed'}
        if direct_mode:
            allowed.add('input_started')
        if any(r.get('event') not in allowed or r.get('scenario') != selected_scenario for r in rows):
            reject('browser_sequence_incomplete')
        sid = alias(rows[0].get('session_id'))
        if any(r.get('session_id') != sid for r in rows):
            reject('evidence_session_mismatch')
        if [r['scenario_turn'] for r in rows if r['event'] == 'reply_render_drained'] != [1, 2, 3]:
            reject('browser_sequence_incomplete')
        for turn in (1, 2, 3):
            group = [r for r in rows if r.get('scenario_turn') == turn]
            for kind in ('input_sent','input_started' if direct_mode else 'input_transcription','reply_render_drained'):
                if len([r for r in group if r['event'] == kind]) != 1:
                    reject('browser_sequence_incomplete')
        proposals = [r for r in rows if r['event'] == 'tool_proposal']
        if [r.get('tool_name') for r in proposals] != (['mario_skill'] if direct_mode else ['switch_script','mario_skill']):
            reject('browser_tools_incomplete')
        for proposal in proposals:
            tool_arguments(proposal['tool_name'], proposal.get('arguments'))
        events = read_jsonl(evidence, (LEGACY_APPLICATION_SCHEMA, APPLICATION_SCHEMA,
                                        CURRENT_APPLICATION_SCHEMA, DIRECT_APPLICATION_SCHEMA), 'event_seq')
        if direct_mode != (events[0]['schema'] == DIRECT_APPLICATION_SCHEMA):
            reject('application_execution_contract_mismatch')
        result_delivery = events[0]['schema'] in (APPLICATION_SCHEMA, CURRENT_APPLICATION_SCHEMA, DIRECT_APPLICATION_SCHEMA)
        categorized = events[0]['schema'] in (CURRENT_APPLICATION_SCHEMA, DIRECT_APPLICATION_SCHEMA)
        event_names = {'session_configuration_completed','tool_call_proposed','tool_execution_completed','context_update_completed',
                       'tool_result_submitted','response_create_submitted','application_session_closed'}
        if result_delivery:
            event_names.remove('context_update_completed')
            event_names.add('tool_result_accepted')
        permitted = {'schema','event','event_seq','ts_utc','mono_ms','clock_domain','clock_origin',
            'session_id','input_id','call_id','tool_name','operation_state','script_after','result_status',
            'skill_result','native_session_id','turn_id','generation_id','delivery_id',
            'speculative_release','trace_complete','native_turn_id','native_generation_id','identity_scope',
            'update_kind','diagnostics_complete','diagnostics_dropped','diagnostics_errors',
            'diagnostics_error_codes','unsettled_calls'}
        if result_delivery:
            permitted.update(('context_delivery','context_revision'))
        if categorized:
            permitted.add('failure_category')
        if direct_mode:
            permitted.update(('tool_execution_policy','result_schema','asr_observation'))
            event_names.update(('asr_observation_completed','asr_observation_failed'))
        if len({e['clock_origin'] for e in events}) != 1:
            reject('application_clock_origin_changed')
        actual_results = {'tool_execution_completed','tool_result_submitted',
                          'response_create_submitted','tool_result_accepted'}
        started_inputs={r['input_id'] for r in rows if r['event']=='input_started'}
        asr_inputs=set()
        for event in events:
            if direct_mode:
                if (not {'tool_execution_policy','result_schema','asr_observation'}<=set(event)
                        or event['tool_execution_policy']!='s1b_direct_readonly_v1'
                        or event['result_schema']!=('sophon.s1.result.v2' if event['event'] in actual_results else None)):
                    reject('application_direct_contract_invalid')
                if event['event'].startswith('asr_observation_'):
                    available=event['event']=='asr_observation_completed'
                    if (event.get('input_id') not in started_inputs or event['input_id'] in asr_inputs
                            or event['asr_observation']!=('available' if available else 'unavailable')
                            or any(event.get(k) is not None for k in ('call_id','tool_name','operation_state',
                                'script_after','result_status','skill_result','update_kind'))):
                        reject('application_asr_observation_unbound')
                    asr_inputs.add(event['input_id'])
                elif event['asr_observation'] is not None:
                    reject('application_asr_observation_unbound')
            if categorized and ('failure_category' not in event or event['failure_category'] is not None):
                reject('application_failure_observed')
            if result_delivery:
                if not {'context_delivery','context_revision'} <= set(event):
                    reject('application_context_delivery_missing')
                if event['event'] in actual_results:
                    if (event['context_delivery'] != 'function_call_output'
                            or type(event['context_revision']) is not int):
                        reject('application_context_delivery_invalid')
                elif event['context_delivery'] is not None or event['context_revision'] is not None:
                    reject('application_context_delivery_unbound')
            facts = event.get('skill_result')
            if facts is not None and (facts != FACTS or type(facts.get('seats')) is not int
                    or facts.get('available') is not True or facts.get('synthetic') is not True):
                reject('application_synthetic_facts_invalid')
            if (set(event) - permitted or event.get('event') not in event_names
                    or event.get('session_id') != sid
                    or event.get('identity_scope') != 'gateway_session_input_call_aliases_not_native'
                    or any(event.get(k) is not None for k in ('native_session_id','native_turn_id',
                        'native_generation_id','turn_id','generation_id','delivery_id'))
                    or event.get('trace_complete') is not False or event.get('speculative_release') != 'unknown'):
                reject('application_evidence_schema_invalid')
        if events[-1]['event'] != 'application_session_closed' or sum(e['event']=='application_session_closed' for e in events) != 1:
            reject('application_cleanup_unconfirmed')
        terminal = events[-1]
        if any(terminal.get(k) is not None for k in ('input_id','call_id','tool_name',
                'operation_state','script_after','result_status','skill_result','update_kind')):
            reject('application_terminal_malformed')
        if (terminal.get('diagnostics_complete') is not True
                or any(type(terminal.get(k)) is not int or terminal[k] != 0 for k in
                       ('diagnostics_dropped','diagnostics_errors','unsettled_calls'))
                or terminal.get('diagnostics_error_codes') != []):
            reject('application_diagnostics_incomplete')
        configs = [e for e in events if e['event'] == 'session_configuration_completed']
        if not configs or any(e.get('operation_state') != 'completed' or e.get('call_id') is not None
                or e.get('update_kind') not in ('initial_session_config','browser_session_config') for e in configs):
            reject('application_configuration_unconfirmed')
        if result_delivery and (events[0]['event'] != 'session_configuration_completed'
                or events[0].get('update_kind') != 'initial_session_config'):
            reject('application_initial_configuration_unconfirmed')
        for config in configs:
            if any(config.get(k) is not None for k in ('input_id','tool_name','script_after','result_status','skill_result')):
                reject('application_configuration_malformed')
        if len(configs) > 2 or len({e['update_kind'] for e in configs}) != len(configs):
            reject('application_configuration_duplicated')
        tool_events = [e for e in events[:-1] if e['event'] != 'session_configuration_completed'
            and not (direct_mode and e['event'].startswith('asr_observation_'))]
        if {e.get('call_id') for e in tool_events} != {p['call_id'] for p in proposals}:
            reject('application_call_alias_mismatch')
        configuration_boundary = max(e['event_seq'] for e in configs)
        previous = configuration_boundary
        for proposal in proposals:
            call_events = [e for e in events if e.get('call_id') == proposal['call_id']]
            names = [e['event'] for e in call_events]
            if result_delivery:
                # The gateway receipt can race with awaited response.create send
                # completion. A next proposal may race ahead of the receipt,
                # but its execution must wait for both preceding boundaries.
                ordered = (names[:3] == ['tool_call_proposed','tool_execution_completed','tool_result_submitted']
                    and len(names) == 5 and set(names[3:]) == {'response_create_submitted','tool_result_accepted'})
            else:
                # Historical v1 requires BOTH real context-update ACKs. Do not
                # reinterpret old failed evidence under the v2 result contract.
                ordered = names == ['tool_call_proposed','tool_execution_completed',
                    'context_update_completed','tool_result_submitted','response_create_submitted']
            if (not ordered or call_events[0]['event_seq'] <= configuration_boundary
                    or call_events[1]['event_seq'] <= previous):
                reject('application_tool_order_or_result_incomplete')
            previous = call_events[-1]['event_seq']
            if call_events[0].get('operation_state') != 'proposed':
                reject('application_proposal_not_observed')
            for e in call_events:
                if result_delivery and e['event'] in actual_results:
                    revision = 1 if direct_mode or proposal['tool_name'] == 'switch_script' else 2
                    if e['context_revision'] != revision:
                        reject('application_context_revision_mismatch')
                    if proposal['tool_name'] == 'mario_skill' and e.get('skill_result') != FACTS:
                        reject('application_synthetic_facts_invalid')
                if (e.get('input_id') != proposal['input_id'] or e.get('tool_name') != proposal['tool_name']
                        or e.get('script_after') != ('Script_1' if direct_mode else 'Script_4') and e['event'] != 'tool_call_proposed'):
                    reject('application_alias_or_script_mismatch')
                if e['event'] != 'tool_call_proposed' and e.get('operation_state') != 'completed':
                    reject('application_operation_not_completed')
                expected = 'switched' if proposal['tool_name'] == 'switch_script' else 'skill'
                if (e.get('result_status') != (None if e['event'] == 'tool_call_proposed' else expected)
                        or e.get('skill_result') is not None and proposal['tool_name'] != 'mario_skill'
                        or e['event'] == 'tool_call_proposed' and any(e.get(k) is not None for k in
                            ('script_after','result_status','skill_result','update_kind'))
                        or e['event'] != 'context_update_completed' and e.get('update_kind') is not None):
                    reject('application_result_not_ok')
                if e['event'] == 'context_update_completed' and e.get('update_kind') != 'tool_context_change':
                    reject('application_context_ack_unbound')
            executed = call_events[1]
            submitted = next(e for e in call_events if e['event'] == 'tool_result_submitted')
            if executed.get('result_status') != expected or submitted.get('result_status') != expected:
                reject('application_result_not_ok')
            if proposal['tool_name'] == 'mario_skill':
                for e in (executed, submitted):
                    if (e.get('skill_result') != FACTS or type(e['skill_result'].get('seats')) is not int
                            or e['skill_result'].get('available') is not True
                            or e['skill_result'].get('synthetic') is not True):
                        reject('application_synthetic_facts_invalid')
        if summary.get('record_video'):
            video = tool.bounded_file(directory / 'session.webm', MAX_VIDEO_BYTES)
            if (hashlib.sha256(video).hexdigest() != summary.get('video', {}).get('sha256')
                    or summary.get('video', {}).get('playable') is not True):
                reject('recorded_video_unverified')
        verified = dict(schema='sophon.s1.recording-verification.v1', result='collected_application_flow_verified',
                    trace_complete=False, physical_audibility='unverified', native_history='unverified')
        if direct_mode:
            from .s1_browser_latency import recorded_report
            verified['latency'] = recorded_report(directory, rows, sid)
            verified.update(schema='sophon.s1.recording-verification.v2', functional_result='pass',
                execution_contract='s1b_direct_readonly_v1',
                asr_observation=dict(completed_turns=[r['scenario_turn'] for r in rows if r['event']=='input_transcription']))
        if 'ui_mode' in summary:
            verified.update(ui_mode=summary['ui_mode'], ui_mode_verified=True,
                            ui_asr_rendering='enabled' if summary['ui_mode']=='debug' else 'intentionally_disabled')
        return verified, 0
    except (tool.SmokeError, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return dict(schema='sophon.s1.recording-verification.v1', result='incomplete_or_invalid_collected_evidence',
                    trace_complete=False), 5


def observe(browser, inputs, observations, summary, end):
    """Pace one source utterance at a time; all external actions remain on Browser."""
    import time
    sequence = observations.sequence
    video_started = False
    next_frame = 0
    while time.monotonic() < end:
        snapshot = browser.snapshot()
        if not isinstance(snapshot, dict) or snapshot.get('socket_attempts') not in (0, 1):
            reject('invalid_browser_snapshot')
        if hasattr(sequence, 'observe_latency'):
            sequence.observe_latency(snapshot.get('latency_events', []))
        if sequence.failed or sequence.disconnected:
            reject('scenario_failed_or_disconnected')
        if sequence.ready:
            api().observe_ui_mode(snapshot, inputs, observations, summary)
            if not snapshot.get('has_session') or not snapshot.get('running'):
                reject('scenario_session_not_ready')
            summary['capture_context_observed'] = (snapshot.get('context_running') is True
                                                   and snapshot.get('mic_live') is True)
            if inputs.record_video and not video_started:
                browser.video_start()
                video_started = True
            if video_started and time.monotonic() >= next_frame:
                browser.video_frame()
                next_frame = time.monotonic() + .25
            advanced = sequence.drained(snapshot)
            if sequence.turn == 0 or advanced and sequence.turn < 3:
                if snapshot.get('source_active'):
                    reject('scenario_reply_before_source_ended')
                audio = inputs.audios[sequence.turn]
                sequence.begin(audio)
                if hasattr(sequence, 'source_metadata'):
                    browser.play(audio, sequence.source_metadata(audio))
                else:
                    browser.play(audio)
            if len(sequence.completed) == 3:
                summary['render'] = api().render_summary(snapshot.get('render'))
                summary['scenario_turns_completed'] = 3
                if hasattr(sequence, 'latency_report'):
                    summary['latency'] = sequence.latency_report()
                    summary['asr_observation'] = dict(completed_turns=sorted(sequence.inputs[i] for i in sequence.transcribed),
                        issues=dict(sequence.asr_issues))
                if inputs.record_video:
                    browser.video_frame()
                    summary['video'] = browser.video_finish()
                    sequence.emit('video_completed', artifact='session.webm', sha256=summary['video']['sha256'])
                return
        time.sleep(min(.05, max(0, end-time.monotonic())))
    reject('scenario_reply_or_render_timeout')


def validate_sequence(rows, summary, *, direct=False):
    """Validate retained observations as a consumer, including order/ranges/aliases."""
    common = {'schema','seq','event','scenario','scenario_turn','session_id','native_session_id',
        'turn_id','generation_id','delivery_id','speculative_release','trace_complete',
        'ts_utc','mono_ms','clock_domain','clock_origin'}
    details = dict(session_created=set(),session_ready=set(),input_sent={'fixture_text','fixture_sha256',
        'sample_start','sample_end','consumed_samples','sample_rate_hz','sample_domain','boundary'},
        input_transcription={'input_id','text'},tool_proposal={'call_id','tool_name','arguments','input_id','response_id'},
        assistant_transcript={'response_id','text'},response_done={'response_id','status','spoken_reply'},
        reply_render_drained={'response_id','item_id','sample_start','sample_end','consumed_samples',
            'sample_rate_hz','sample_domain','render_observation'},
        browser_closed={'cleanup_complete'},video_completed={'artifact','sha256'})
    if direct:
        details['input_started'] = {'input_id'}
    sid=alias(rows[0].get('session_id'))
    previous_turn=0
    for row in rows:
        kind=row.get('event')
        turn=row.get('scenario_turn')
        if (kind not in details or set(row)!=common|details[kind] or row.get('scenario')!=(DIRECT_SCENARIO if direct else SCENARIO)
                or row.get('session_id')!=sid or type(turn) is not int or not 0<=turn<=3
                or ((not direct or kind!='input_transcription')
                    and (turn<previous_turn or turn>previous_turn+1)) or row.get('trace_complete') is not False
                or row.get('speculative_release')!='unknown'
                or any(row.get(k) is not None for k in ('native_session_id','turn_id','generation_id','delivery_id'))):
            reject('browser_sequence_schema_invalid')
        previous_turn=max(previous_turn,turn)
    if ([r['event'] for r in rows[:2]]!=['session_created','session_ready']
            or any(r['scenario_turn']!=0 for r in rows[:2])
            or sum(r['event']=='session_created' for r in rows)!=1
            or sum(r['event']=='session_ready' for r in rows)!=1
            or rows[-1]['event']!='browser_closed' or rows[-1]['cleanup_complete'] is not True
            or sum(r['event']=='browser_closed' for r in rows)!=1):
        reject('browser_lifetime_incomplete')
    manifest=load_manifest(api().ROOT)
    input_ids=set(); response_ids=set()
    for turn in (1,2,3):
        group=[r for r in rows if r['scenario_turn']==turn]
        selected={}
        for kind in ('input_sent','input_started' if direct else 'input_transcription','reply_render_drained'):
            matches=[r for r in group if r['event']==kind]
            if len(matches)!=1:reject('browser_turn_incomplete')
            selected[kind]=matches[0]
        sent,owned,drain=(selected[k] for k in ('input_sent','input_started' if direct else 'input_transcription','reply_render_drained'))
        asrs=[r for r in group if r['event']=='input_transcription']
        if direct and (len(asrs)>1 or any(r['input_id']!=owned['input_id'] for r in asrs)):
            reject('sequence_asr_input_unbound')
        asr=asrs[0] if asrs else None
        transcripts=[r for r in group if r['event']=='assistant_transcript']
        matches=[r for r in transcripts if r['response_id']==drain['response_id']]
        if len(matches)!=1:reject('browser_turn_incomplete')
        spoken=matches[0]
        tool_proposals=[r for r in group if r['event']=='tool_proposal']
        proposal_ids={r['response_id'] for r in tool_proposals}
        last_proposal=max((r['seq'] for r in tool_proposals),default=0)
        if len({alias(r['response_id']) for r in transcripts})!=len(transcripts):
            reject('sequence_duplicate_transcript')
        for interim in (r for r in transcripts if r is not spoken):
            interim_id=alias(interim['response_id'])
            if interim_id in response_ids:reject('sequence_alias_reused')
            response_ids.add(interim_id)
            text(interim['text'])
            if turn!=2 or not (interim['response_id'] in proposal_ids or interim['seq']<last_proposal):
                reject('sequence_unbound_interim_reply')
            terminals=[r for r in group if r['event']=='response_done' and r['response_id']==interim['response_id']]
            if len(terminals)!=1 or not interim['seq']<terminals[0]['seq']<drain['seq'] or terminals[0]['spoken_reply'] is not True:
                reject('sequence_unbound_interim_reply')
        pin=manifest['turns'][turn-1]
        if (sent['fixture_text']!=TEXTS[turn-1] or sent['fixture_sha256']!=pin['sha256']
                or sent['sample_end']!=pin['samples'] or sent['sample_domain']!='fixture_source_pcm16le'
                or sent['boundary']!='before_controlled_source_start_not_asr_receipt'):
            reject('sequence_fixture_mismatch')
        for audio in (sent,drain):
            if (type(audio['sample_start']) is not int or audio['sample_start']!=0
                    or type(audio['sample_end']) is not int or not 0<audio['sample_end']<=16*1024*1024
                    or type(audio['consumed_samples']) is not int or audio['consumed_samples']!=audio['sample_end']
                    or audio['sample_rate_hz']!=24000):reject('sequence_samples_invalid')
        if asr is not None:
            text(asr['text'])
        text(spoken['text'])
        iid,rid=alias(owned['input_id']),alias(spoken['response_id'])
        if iid in input_ids or rid in response_ids:reject('sequence_alias_reused')
        input_ids.add(iid);response_ids.add(rid)
        dones=[r for r in group if r['event']=='response_done']
        if (len({alias(r['response_id']) for r in dones})!=len(dones)
                or any(r['status']!='completed' or type(r['spoken_reply']) is not bool for r in dones)):
            reject('sequence_terminal_invalid')
        finals=[r for r in dones if r['response_id']==rid]
        # Auxiliary ASR and native speech are independent; both must finish
        # before drain. Tool proposals still require their original ASR below.
        if (len(finals)!=1 or finals[0]['status']!='completed' or finals[0]['spoken_reply'] is not True
                or not sent['seq']<owned['seq']<drain['seq']
                or (not direct and (asr is None or not sent['seq']<asr['seq']<drain['seq']))
                or (direct and asr is not None and not owned['seq']<asr['seq'])
                or not sent['seq']<spoken['seq']<finals[0]['seq']<drain['seq']
                or drain['response_id']!=rid or drain['sample_domain']!='transmitted_source_pcm'):
            reject('sequence_final_reply_unbound')
        alias(drain['item_id'])
        rendered=api().render_summary(drain['render_observation'])
        if (not rendered or rendered!=drain['render_observation'] or rendered['sample_start']!=0
                or rendered['consumed_samples']!=drain['consumed_samples']):reject('sequence_render_unbound')
        if not reply_facts_qualified(turn, spoken['text']):
            reject('sequence_facts_unqualified')
        for proposal in (r for r in group if r['event']=='tool_proposal'):
            if (turn!=2 or proposal['input_id']!=iid or not owned['seq']<proposal['seq']<spoken['seq']
                    or proposal['response_id']==rid
                    or proposal['response_id'] not in {r['response_id'] for r in dones}):
                reject('sequence_tool_unbound')
    videos=[r for r in rows if r['event']=='video_completed']
    if len(videos)!=(1 if summary.get('record_video') else 0):reject('sequence_video_unbound')
    if videos and (videos[0]['artifact']!='session.webm' or videos[0]['sha256']!=summary['video']['sha256']):
        reject('sequence_video_unbound')
    return sid
