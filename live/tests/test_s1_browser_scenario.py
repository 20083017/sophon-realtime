"""Controlled offline mechanics; synthetic transport is never native qualification."""
import base64
from copy import deepcopy
from dataclasses import replace
import hashlib
import http.server
import json
import math
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

from live import s1_browser_smoke as tool
from live import s1_browser_scenario as scenario
from live.tests import test_s1_browser_smoke as baseline
from live.tests.test_s1_browser_smoke import cap, readiness, render


def event(sequence, kind, **data):
    sequence.frame('received', dict(type=kind, **data))


def ready(sequence):
    event(sequence, 'session.created', session={'id':'sess_fixture'})
    mode = getattr(getattr(sequence, 'inputs', None), 'ui_mode', 'debug')
    selected=getattr(getattr(sequence,'inputs',None),'scenario',getattr(sequence,'scenario',scenario.SCENARIO))
    policy={'tool_execution_policy':'s1b_direct_readonly_v1'} if selected==scenario.DIRECT_SCENARIO else {}
    event(sequence, 'session.updated', session={'id':'sess_fixture', 'ui_mode':mode, 'ui_asr_enabled':mode=='debug',**policy})


def input_event(sequence, turn):
    event(sequence, 'conversation.item.input_audio_transcription.completed',
          item_id=f'item_input{turn}', transcript=scenario.TEXTS[turn-1])


def proposals(sequence):
    for i, name in enumerate(('switch_script', 'mario_skill')):
        args = {'target_script':'Script_4'} if i == 0 else {'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}}
        event(sequence, 'response.function_call_arguments.done', call_id=f'call_tool{i}', response_id=f'resp_tool{i}', name=name,
              arguments=json.dumps(args))
        event(sequence, 'response.done', response={'id':f'resp_tool{i}', 'status':'completed'})


def reply(sequence, turn):
    rid = f'resp_reply{turn}'
    event(sequence, 'response.output_audio.delta', response_id=rid, item_id=f'item_reply{turn}', delta='AQACAA==')
    value = ('你好。','虚构车辆 DEMO_CAR 可用，有4个座位。','刚才查询的是 DEMO_CAR。')[turn-1]
    event(sequence, 'response.output_audio_transcript.done', response_id=rid, transcript=value)
    event(sequence, 'response.done', response={'id':rid,'status':'completed'})
    local = dict(render(), sample_end=2, consumed_samples=2)
    return dict(has_session=True, player_active=False, render=local,
        drain=dict(response_id=rid, item_id=f'item_reply{turn}',status='complete',sample_end=2,consumed_samples=2))


def application_rows(sequence, schema='sophon.s1.application-observation.v2'):
    """Controlled fixture implementing the documented product seam, not live observations."""
    rows=[]
    def add(kind, **values):
        rows.append(dict(schema=schema,event_seq=len(rows)+1,event=kind,
            **tool.timed_record('controlled_fixture_application'),session_id=sequence.session,
            identity_scope='gateway_session_input_call_aliases_not_native',turn_id=None,generation_id=None,
            delivery_id=None,speculative_release='unknown',trace_complete=False,
            **((dict(context_delivery=None,context_revision=None) if schema.endswith('.v2') else {}) | values)))
    add('session_configuration_completed',operation_state='completed',update_kind='initial_session_config')
    for row in sequence.records:
        if row['event'] != 'tool_proposal':continue
        common=dict(call_id=row['call_id'],input_id=row['input_id'],tool_name=row['tool_name'])
        add('tool_call_proposed',operation_state='proposed',**common)
        values=dict(common, operation_state='completed',script_after='Script_4',
            result_status='switched' if row['tool_name']=='switch_script' else 'skill',
            skill_result=None if row['tool_name']=='switch_script' else scenario.FACTS)
        if schema.endswith('.v2'):
            values.update(context_delivery='function_call_output',
                          context_revision=1 if row['tool_name']=='switch_script' else 2)
        add('tool_execution_completed',**values)
        if schema.endswith('.v1'):
            add('context_update_completed',update_kind='tool_context_change',**values)
        add('tool_result_submitted',**values)
        add('response_create_submitted',**values)
        if schema.endswith('.v2'):
            add('tool_result_accepted',**values)
    add('application_session_closed',diagnostics_complete=True,diagnostics_dropped=0,
        diagnostics_errors=0,diagnostics_error_codes=[],unsettled_calls=0)
    return rows


class ScenarioTests(unittest.TestCase):
    setUp = baseline.SmokeTests.setUp
    save_receipt = baseline.SmokeTests.save_receipt
    args = baseline.SmokeTests.args
    inputs = baseline.SmokeTests.inputs
    get_bytes = baseline.SmokeTests.get_bytes

    def complete_sequence(self):
        sequence=scenario.Sequence(True)
        ready(sequence)
        for turn,audio in enumerate(scenario.load_scenario(tool.ROOT),1):
            sequence.begin(audio)
            input_event(sequence,turn)
            if turn==2:proposals(sequence)
            self.assertTrue(sequence.drained(reply(sequence,turn)))
        return sequence

    def write_evidence(self,sequence):
        self.output.mkdir()
        sequence.emit('browser_closed',cleanup_complete=True)
        sequence.write(self.output)
        tool.write_new_json(self.output/'summary.json',dict(schema='sophon.s1-browser-smoke.v1',
            attempt_claimed=True,record_sequence=True,socket_attempts_observed=1,
            gateway_session_created_observed=True,reserved_human_sessions=1,scenario=scenario.SCENARIO,
            scenario_turns_completed=3,result='scenario_browser_complete_application_evidence_required',
            human_reserve_available_after=True,cleanup=dict(session_stop_ack=True,browser_reaped=True,
            profile_removed=True,padded_fixture_removed=True,media_closed=True)))
        self.app=self.evidence/'application.jsonl'
        rows=application_rows(sequence)
        self.save_rows(rows)
        return rows

    def save_rows(self,rows):
        self.app.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')

    def test_manifest_and_dry_run_compatibility(self):
        inputs=tool.load_inputs(self.args('--scenario',scenario.SCENARIO,'--record-sequence','--record-video'))
        self.assertEqual((inputs.timeout_s,inputs.observe_s,len(inputs.audios)),(240,210,3))
        summary,code=tool.run(inputs,get_bytes=lambda *a:self.fail('network'),browser_factory=lambda *a:self.fail('browser'))
        self.assertEqual(code,0)
        self.assertFalse(self.output.exists())
        self.assertNotIn(scenario.TEXTS[0],json.dumps(summary,ensure_ascii=False))
        for flags in (('--record-video',),('--record-sequence',),('--scenario',scenario.SCENARIO,'--timeout-s','241')):
            with self.assertRaises(tool.SmokeError):tool.load_inputs(self.args(*flags))

    def test_three_ordered_turns_and_private_records(self):
        sequence=self.complete_sequence()
        self.assertEqual(sequence.completed,[1,2,3])
        self.assertEqual([r['seq'] for r in sequence.records],list(range(1,len(sequence.records)+1)))
        self.write_evidence(sequence)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        self.assertTrue((self.output/'conversation.md').is_file())

    def test_valid_empty_and_tool_speech_interims_do_not_replace_final_reply(self):
        sequence = scenario.Sequence(True)
        ready(sequence)
        audios = scenario.load_scenario(tool.ROOT)
        sequence.begin(audios[0]); input_event(sequence, 1)
        self.assertTrue(sequence.drained(reply(sequence, 1)))
        sequence.begin(audios[1]); input_event(sequence, 2)
        def audio(rid, value):
            event(sequence, 'response.output_audio.delta', response_id=rid,
                  item_id='item_' + rid, delta='AQACAA==')
            event(sequence, 'response.output_audio_transcript.done', response_id=rid, transcript=value)
        audio('resp_empty', '')
        event(sequence, 'response.done', response={'id':'resp_empty','status':'completed'})
        self.assertFalse(sequence.drained(dict(has_session=True)))
        event(sequence, 'response.function_call_arguments.done', call_id='call_tool0',
              response_id='resp_tool0', name='switch_script',
              arguments=json.dumps({'target_script':'Script_4'}))
        event(sequence, 'response.done', response={'id':'resp_tool0','status':'completed'})
        audio('resp_wait', '请稍等。')
        event(sequence, 'response.done', response={'id':'resp_wait','status':'completed'})
        self.assertFalse(sequence.drained(dict(has_session=True)))
        event(sequence, 'response.output_audio.delta', response_id='resp_tool_speech',
              item_id='item_tool_speech', delta='AQACAA==')
        event(sequence, 'response.function_call_arguments.done', call_id='call_tool1',
              response_id='resp_tool_speech', name='mario_skill',
              arguments=json.dumps({'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}}))
        event(sequence, 'response.output_audio_transcript.done', response_id='resp_tool_speech', transcript='正在查询。')
        event(sequence, 'response.done', response={'id':'resp_tool_speech','status':'completed'})
        self.assertFalse(sequence.drained(dict(has_session=True)))
        self.assertTrue(sequence.drained(reply(sequence, 2)))
        sequence.begin(audios[2]); input_event(sequence, 3)
        self.assertTrue(sequence.drained(reply(sequence, 3)))
        self.write_evidence(sequence)
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 0)
        self.assertEqual(len([r for r in sequence.records if r['event']=='assistant_transcript' and r['scenario_turn']==2]), 3)

    def test_conversation_reply_can_precede_auxiliary_asr_but_drain_waits(self):
        sequence = scenario.Sequence(True)
        ready(sequence)
        for turn, audio in enumerate(scenario.load_scenario(tool.ROOT), 1):
            sequence.begin(audio)
            if turn == 2:
                input_event(sequence, turn); proposals(sequence)
            snapshot = reply(sequence, turn)
            if turn != 2:
                self.assertFalse(sequence.drained(snapshot))
                input_event(sequence, turn)
            self.assertTrue(sequence.drained(snapshot))
        self.write_evidence(sequence)
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 0)

    def test_asr_must_follow_input_precede_drain_and_ground_tool_proposals(self):
        sequence = self.complete_sequence()
        self.write_evidence(sequence)
        original = deepcopy(sequence.records)
        for turn, other in ((1, 'input_sent'), (1, 'reply_render_drained'), (2, 'tool_proposal')):
            with self.subTest(turn=turn, boundary=other):
                rows = deepcopy(original)
                a = next(i for i, r in enumerate(rows) if r['scenario_turn']==turn and r['event']=='input_transcription')
                b = next(i for i, r in enumerate(rows) if r['scenario_turn']==turn and r['event']==other)
                rows[a], rows[b] = rows[b], rows[a]
                for n, row in enumerate(rows):
                    row['seq'] = n + 1
                    row['mono_ms'] = original[n]['mono_ms']
                (self.output/'sequence.jsonl').write_text(''.join(json.dumps(r)+chr(10) for r in rows), encoding='utf-8')
                self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 5)

    def test_multiple_post_tool_final_candidates_still_fail(self):
        sequence = scenario.Sequence()
        ready(sequence)
        audios = scenario.load_scenario(tool.ROOT)
        sequence.begin(audios[0]); input_event(sequence, 1)
        self.assertTrue(sequence.drained(reply(sequence, 1)))
        sequence.begin(audios[1]); input_event(sequence, 2); proposals(sequence)
        snapshot = reply(sequence, 2)
        event(sequence, 'response.output_audio.delta', response_id='resp_extra', item_id='item_extra', delta='AQACAA==')
        event(sequence, 'response.output_audio_transcript.done', response_id='resp_extra', transcript='额外回复。')
        event(sequence, 'response.done', response={'id':'resp_extra','status':'completed'})
        with self.assertRaises(tool.SmokeError) as caught:
            sequence.drained(snapshot)
        self.assertEqual(caught.exception.code, 'scenario_multiple_final_replies')

    def test_tool_only_done_never_advances_and_source_gate(self):
        sequence=scenario.Sequence()
        with self.assertRaises(tool.SmokeError):sequence.begin(tool.load_fixture())
        ready(sequence)
        sequence.begin(tool.load_fixture())
        input_event(sequence,1)
        event(sequence,'response.done',response={'id':'resp_toolonly','status':'completed'})
        self.assertFalse(sequence.drained(dict(has_session=True)))
        with self.assertRaises(tool.SmokeError):sequence.begin(tool.load_fixture())
        snapshot=reply(sequence,1)
        for changes in (dict(player_active=True),dict(drain=None),dict(drain=dict(snapshot['drain'],response_id='resp_other'))):
            self.assertFalse(sequence.drained(dict(snapshot,**changes)))
        self.assertTrue(sequence.drained(snapshot))

    def test_error_failure_disconnect_duplicate_and_text_bounds(self):
        for failure in ('error','failed','disconnect','duplicate_input','oversize'):
            with self.subTest(failure=failure):
                sequence=scenario.Sequence();ready(sequence);sequence.begin(tool.load_fixture());input_event(sequence,1)
                with self.assertRaises(tool.SmokeError):
                    if failure=='error':event(sequence,'error',error={'message':'must not leak'})
                    if failure=='failed':event(sequence,'response.done',response={'id':'resp_failed','status':'failed'})
                    if failure=='disconnect':sequence.disconnected=True
                    if failure=='duplicate_input':input_event(sequence,1)
                    if failure=='oversize':event(sequence,'response.output_audio_transcript.done',response_id='resp_big',transcript='x'*4097)
                    sequence.drained(dict(has_session=True))
        sequence=scenario.Sequence();sequence.seq=scenario.MAX_EVENTS
        with self.assertRaises(tool.SmokeError):sequence.emit('budget')
        for bad in ('unknown',None):
            with self.assertRaises(tool.SmokeError):scenario.tool_arguments(bad,{})

    def test_application_failures_missing_duplicate_refusal_aliases_unknown_payload(self):
        rows=self.write_evidence(self.complete_sequence())
        cases=[]
        cases.append(rows[:-1])
        cases.append([r for r in rows if r['event']!='tool_result_submitted'])
        duplicate=deepcopy(rows);duplicate.insert(4,deepcopy(duplicate[3]));cases.append(duplicate)
        for field,value,index in (('operation_state','rejected',3),('input_id','item_wrong',2),
                ('result_status','outcome_unknown',4),('diagnostics_complete',False,-1),
                ('diagnostics_dropped',1,-1),('unsettled_calls',1,-1),
                ('raw_output','private-unrecognized-payload',3),('event','context_update_failed',3),
                ('skill_result',dict(scenario.FACTS,seats=5),7),('schema','unknown',0)):
            bad=deepcopy(rows);bad[index][field]=value;cases.append(bad)
        for bad in deepcopy(cases):
            for n,row in enumerate(bad,1):row['event_seq']=n
            self.save_rows(bad)
            result,code=scenario.verify_recording(self.output,self.app)
            self.assertEqual(code,5)
            self.assertNotIn('private-unrecognized-payload',json.dumps(result))
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        self.app.unlink()
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def test_v3_failure_field_is_required_and_legacy_versions_stay_strict(self):
        sequence = self.complete_sequence()
        baseline_rows = self.write_evidence(sequence)
        rows = deepcopy(baseline_rows)
        for row in rows:
            row.update(schema='sophon.s1.application-observation.v3', failure_category=None)
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 0)
        for mode in ('missing', 'known_failure', 'unknown_failure', 'mixed', 'v2_extra_field'):
            with self.subTest(mode=mode):
                bad = deepcopy(rows)
                if mode == 'missing': bad[0].pop('failure_category')
                elif mode == 'known_failure': bad[-1]['failure_category'] = 'upstream_closed'
                elif mode == 'unknown_failure': bad[-1]['failure_category'] = 'private-untrusted-detail'
                elif mode == 'mixed': bad[0]['schema'] = scenario.APPLICATION_SCHEMA
                else:
                    for row in bad: row['schema'] = scenario.APPLICATION_SCHEMA
                self.save_rows(bad)
                self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 5)
        self.save_rows(baseline_rows)
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 0)

    def test_dev_allowance_override_cannot_qualify_reserved_live_recording(self):
        self.write_evidence(self.complete_sequence())
        summary = json.loads((self.output / 'summary.json').read_text(encoding="utf-8"))
        summary['dev_ignore_session_allowance'] = True
        (self.output / 'summary.json').write_text(json.dumps(summary), encoding='utf-8')
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 5)

    def test_v2_result_receipt_partial_order_and_revision_boundaries(self):
        rows=self.write_evidence(self.complete_sequence())
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        # A genuine receipt may arrive while response.create send is awaited.
        raced=deepcopy(rows)
        for call in ('call_tool0','call_tool1'):
            indices=[i for i,r in enumerate(raced) if r.get('call_id')==call and
                     r['event'] in ('response_create_submitted','tool_result_accepted')]
            a,b=indices; raced[a],raced[b]=raced[b],raced[a]
        self.renumber_and_save(raced)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        cases=[]
        for kind in ('tool_result_accepted','response_create_submitted','tool_result_submitted'):
            cases.append([r for r in deepcopy(rows) if r['event']!=kind])
        for kind in ('tool_execution_completed','tool_result_submitted',
                     'response_create_submitted','tool_result_accepted'):
            for field,value in (('context_revision',True),('context_revision',0),
                    ('context_revision',2),('context_revision',None),
                    ('context_delivery','instructions_update'),('context_delivery',None),
                    ('call_id','unknown_call'),('operation_state','rejected')):
                bad=deepcopy(rows)
                next(r for r in bad if r['event']==kind)[field]=value
                cases.append(bad)
            bad=deepcopy(rows)
            next(r for r in bad if r['event']==kind).pop('context_revision')
            cases.append(bad)
            bad=deepcopy(rows)
            next(r for r in bad if r['event']==kind and r['tool_name']=='mario_skill')['skill_result']=None
            cases.append(bad)
        for kind in ('session_configuration_completed','tool_call_proposed','application_session_closed'):
            for field in ('context_revision','context_delivery'):
                bad=deepcopy(rows);next(r for r in bad if r['event']==kind)[field]=1
                cases.append(bad)
        for change in ('missing_initial','browser_only','missing_null_delivery','wrong_skill_revision'):
            bad=deepcopy(rows)
            if change=='missing_initial':bad.pop(0)
            if change=='browser_only':bad[0]['update_kind']='browser_session_config'
            if change=='missing_null_delivery':bad[-1].pop('context_delivery')
            if change=='wrong_skill_revision':bad[10]['context_revision']=1
            cases.append(bad)
        for kind in ('tool_result_accepted','context_update_completed'):
            bad=deepcopy(rows);extra=deepcopy(rows[4]);extra['event']=kind
            bad.insert(5,extra);cases.append(bad)
        # Acceptance before submission or continuation after next call is invalid.
        for a,b in ((3,5),(5,7),(6,7)):
            bad=deepcopy(rows);bad[a],bad[b]=bad[b],bad[a];cases.append(bad)
        bad=deepcopy(rows);bad[0]['operation_state']='rejected';cases.append(bad)
        bad=deepcopy(rows);bad[5]['native_turn_id']='fabricated';cases.append(bad)
        bad=deepcopy(rows);bad[5]['clock_origin']='other_process';cases.append(bad)
        for n,bad in enumerate(cases):
            with self.subTest(case=n):
                self.renumber_and_save(bad)
                self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def renumber_and_save(self,rows):
        # Isolate causal order rather than seq/clock errors in reordering tests.
        timestamps=sorted(r['mono_ms'] for r in rows)
        for n,(row,stamp) in enumerate(zip(rows,timestamps),1):
            row['event_seq']=n;row['mono_ms']=stamp
        self.save_rows(rows)

    def test_deferred_receipt_preserves_its_actual_pre_send_completion_timestamp(self):
        rows=self.write_evidence(self.complete_sequence())
        # Controlled one-origin samples: receipt inside the awaited write is
        # emitted after successful submission, but retains its actual sample.
        for i,row in enumerate(rows):row['mono_ms']=float(10*(i+1))
        rows[4],rows[5]=rows[5],rows[4]
        for i,row in enumerate(rows,1):row['event_seq']=i
        rows[4]['mono_ms']=35.0
        rows[5]['mono_ms']=60.0
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        for stamp in (5.0,25.0):
            rows[4]['mono_ms']=stamp
            self.save_rows(rows)
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        rows[4]['mono_ms']=35.0
        rows[5]['mono_ms']=38.0  # high-water mark must NOT reset at receipt.
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def test_next_native_proposal_can_race_before_previous_result_receipt(self):
        rows=self.write_evidence(self.complete_sequence())
        # Bridge follow-up can propose its next call before HTTP acceptance is
        # echoed over the public socket. The application queues it, but cannot
        # execute it until the preceding acceptance/continuation are observed.
        proposal=rows.pop(6)
        rows.insert(4,proposal)
        self.renumber_and_save(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)

    def test_historical_v1_keeps_both_context_acks_and_never_mixes_versions(self):
        sequence=self.complete_sequence();self.write_evidence(sequence)
        rows=application_rows(sequence,'sophon.s1.application-observation.v1')
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        for name in ('switch_script','mario_skill'):
            bad=[r for r in deepcopy(rows) if not (r['event']=='context_update_completed' and r['tool_name']==name)]
            self.renumber_and_save(bad)
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        for index in (0,3,-1):
            bad=deepcopy(rows);bad[index]['schema']='sophon.s1.application-observation.v2'
            self.save_rows(bad)
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        bad=deepcopy(rows);bad[3]['event']='tool_result_accepted';self.save_rows(bad)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        for value in ('context_delivery','context_revision'):
            bad=deepcopy(rows);bad[3][value]=None;self.save_rows(bad)
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        # Relabelling v1 cannot replace genuine v2 result receipts.
        for row in rows:
            row.update(schema='sophon.s1.application-observation.v2',context_delivery=None,context_revision=None)
        self.save_rows(rows)
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def test_release_presentation_keeps_strict_wire_asr_and_mode_evidence(self):
        sequence = self.complete_sequence()
        self.write_evidence(sequence)
        path = self.output/'summary.json'
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary.update(ui_mode='release', ui_mode_verified=True,
            ui_presentation=dict(ui_mode='release',ui_asr_enabled=False,ui_mode_acknowledged=True,input_caption_count=0,asr_status_hidden=True),
            observations=dict(ui_mode='release',ui_asr_enabled=False))
        path.write_text(json.dumps(summary),encoding='utf-8')
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
        for key, value in (('ui_mode','debug'),('ui_mode_verified',False),('ui_presentation',None)):
            wrong = dict(summary, **{key:value})
            path.write_text(json.dumps(wrong),encoding='utf-8')
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        path.write_text(json.dumps(summary),encoding='utf-8')
        rows = [r for r in sequence.records if r['event']!='input_transcription']
        for n,row in enumerate(rows,1):row['seq']=n
        (self.output/'sequence.jsonl').write_text(''.join(json.dumps(r)+chr(10) for r in rows),encoding='utf-8')
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def test_collected_sequence_corruption_never_verifies(self):
        sequence=self.complete_sequence();self.write_evidence(sequence)
        original=deepcopy(sequence.records)
        for kind,field,value in (('input_sent','fixture_text','wrong request'),
                ('input_transcription','input_id','bad alias'),
                ('reply_render_drained','consumed_samples',1),
                ('response_done','status','failed'),
                ('browser_closed','cleanup_complete',False),
                ('assistant_transcript','raw_ws','unknown payload')):
            rows=deepcopy(original)
            next(r for r in rows if r['event']==kind)[field]=value
            path=self.output/'sequence.jsonl'
            path.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)
        self.app.write_text('{"schema":1,"schema":2}\n',encoding='utf-8')
        self.assertEqual(scenario.verify_recording(self.output,self.app)[1],5)

    def test_offline_cli_never_starts_network_or_browser(self):
        self.write_evidence(self.complete_sequence())
        command=[sys.executable,'-B','-m','live.s1_browser_smoke','--verify-recording',str(self.output),
                 '--application-evidence',str(self.app)]
        result=subprocess.run(command,cwd=tool.ROOT.parent,check=False,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
        self.assertEqual(json.loads(result.stdout)['result'],'collected_application_flow_verified')
        self.assertEqual(result.stderr,b'')
        result=subprocess.run(command+['--execute'],cwd=tool.ROOT.parent,check=False,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stdout)['result'],'offline_verification_arguments_required')
        self.assertEqual(result.stderr.decode().strip(),
                         'S1 browser diagnostic did not qualify; see the safe JSON result.')
        rows=application_rows(self.complete_sequence())
        self.save_rows([r for r in rows if r['event']!='tool_result_accepted'])
        before={p:p.read_bytes() for p in self.output.iterdir() if p.is_file()}
        evidence_before=self.app.read_bytes()
        result=subprocess.run(command,cwd=tool.ROOT.parent,check=False,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,5)
        self.assertEqual(json.loads(result.stdout)['result'],'incomplete_or_invalid_collected_evidence')
        self.assertEqual(result.stderr.decode().strip(),
                         'S1 browser diagnostic did not qualify; see the safe JSON result.')
        self.assertEqual({p:p.read_bytes() for p in self.output.iterdir() if p.is_file()},before)
        self.assertEqual(self.app.read_bytes(),evidence_before)


    def test_full_runner_one_claim_human_reserve_and_payload_free_default(self):
        inputs=replace(tool.load_inputs(self.args('--scenario',scenario.SCENARIO)),execute=True)
        result,code=tool.run(inputs,get_bytes=self.get_bytes,browser_factory=ScenarioTransport)
        self.assertEqual((code,result['scenario_turns_completed']),(5,3))
        self.assertEqual(result['result'],'scenario_browser_complete_application_evidence_required')
        self.assertEqual(result['reserved_human_sessions'],1)
        self.assertTrue(result['human_reserve_available_after'])
        self.assertFalse((self.output/'sequence.jsonl').exists())
        self.assertFalse((self.output/'conversation.md').exists())
        self.assertFalse((self.output/'session.webm').exists())
        self.assertNotIn('DEMO_CAR',json.dumps(result))
        self.assertEqual(tool.run(inputs,get_bytes=self.get_bytes,browser_factory=ScenarioTransport)[1],3)

    def test_full_runner_failures_and_no_false_completion(self):
        for mode in ('error','failed','disconnect','missing_tool','duplicate_tool','timeout'):
            with self.subTest(mode=mode):
                output=self.evidence/('fail-'+mode)
                inputs=replace(tool.load_inputs(self.args('--scenario',scenario.SCENARIO,
                    '--observe-s','5','--timeout-s','30')),execute=True,output=output,
                    claim=self.evidence/('claim-'+mode+'.json'))
                with patch.object(ScenarioTransport,'failure',mode):
                    result,code=tool.run(inputs,get_bytes=self.get_bytes,browser_factory=ScenarioTransport)
                self.assertNotEqual(code,0)
                self.assertNotEqual(result['result'],'scenario_browser_complete_application_evidence_required')
                self.assertLess(result['scenario_turns_completed'],3)
                self.assertTrue(result['cleanup']['browser_reaped'])
                self.assertTrue(inputs.claim.is_file())

    def test_human_reserve_loss_prevents_scenario_qualification(self):
        inputs=replace(tool.load_inputs(self.args('--scenario',scenario.SCENARIO)),execute=True)
        calls=0
        def get_bytes(url,*args):
            nonlocal calls
            if url.endswith('/s1-capabilities'):
                calls+=1
                return json.dumps(cap(2 if calls==1 else 0)).encode()
            return self.get_bytes(url,*args)
        result,code=tool.run(inputs,get_bytes=get_bytes,browser_factory=ScenarioTransport)
        self.assertEqual((result['result'],code),('human_reserve_not_available_after',3))
        self.assertFalse(result['human_reserve_available_after'])

    @unittest.skipUnless(os.environ.get('S1_BROWSER_OFFLINE_CHROME')=='1','isolated installed Chrome opt-in')
    def test_actual_chrome_three_turns_page_video_audio_and_sequence(self):
        self.assert_actual_chrome_three_turns('debug')

    @unittest.skipUnless(os.environ.get('S1_BROWSER_OFFLINE_CHROME') == '1', 'optional isolated Chrome fixture')
    def test_actual_chrome_release_three_turns_no_input_captions(self):
        self.assert_actual_chrome_three_turns('release')

    def assert_actual_chrome_three_turns(self, ui_mode, *, direct=False):
        from live import s1_browser_direct as direct_scenario
        audios=scenario.load_scenario(tool.ROOT)
        state=dict(sockets=0,turns=[],samples=[],errors=[])
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                if self.path=='/v1/realtime?route=s1_b':return self.websocket()
                if self.path=='/s1-capabilities':body=json.dumps(cap()).encode();mime='application/json'
                elif tool.asset_name(self.path):
                    body=(tool.ROOT/'sophon_live/static'/tool.asset_name(self.path)).read_bytes()
                    mime='text/html' if self.path.startswith('/index') else 'text/javascript'
                else:self.send_response(404);self.end_headers();return
                self.send_response(200);self.send_header('Content-Type',mime)
                self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            def send_event(self,value):
                data=json.dumps(value).encode()
                prefix=bytes((0x81,len(data))) if len(data)<126 else b'\x81\x7e'+struct.pack('!H',len(data))
                self.wfile.write(prefix+data);self.wfile.flush()
            def respond(self,turn):
                self.send_event(dict(type='input_audio_buffer.committed',item_id=f'item_input{turn}'))
                if not direct:
                    self.send_event(dict(type='conversation.item.input_audio_transcription.completed',
                        item_id=f'item_input{turn}',transcript=scenario.TEXTS[turn-1]))
                if turn==2:
                    for i,name in enumerate(('mario_skill',) if direct else ('switch_script','mario_skill')):
                        args={'target_script':'Script_4'} if name=='switch_script' else {'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}}
                        self.send_event(dict(type='response.function_call_arguments.done',call_id=f'call_tool{i}',response_id=f'resp_tool{i}',
                            name=name,arguments=json.dumps(args),
                            **(dict(input_item_id=f'item_input{turn}') if direct else {})))
                        self.send_event(dict(type='response.done',response=dict(id=f'resp_tool{i}',status='completed')))
                rid,item=f'resp_reply{turn}',f'item_reply{turn}'
                value=('你好。','虚构车辆 DEMO_CAR 可用，有4个座位。','刚才查询的是 DEMO_CAR。')[turn-1]
                self.send_event(dict(type='response.output_audio_transcript.delta',response_id=rid,delta=value))
                pcm=struct.pack('<'+'h'*19200,*[int(6000*math.sin(i*2*math.pi*440/24000)) for i in range(19200)])
                self.send_event(dict(type='response.output_audio.delta',response_id=rid,item_id=item,
                    delta=base64.b64encode(pcm).decode()))
                self.send_event(dict(type='response.output_audio.done',response_id=rid,item_id=item))
                self.send_event(dict(type='response.output_audio_transcript.done',response_id=rid,transcript=value))
                self.send_event(dict(type='response.done',response={'id':rid,'status':'completed'}))
                if direct:
                    self.send_event(dict(type='conversation.item.input_audio_transcription.completed',
                        item_id=f'item_input{turn}',transcript=scenario.TEXTS[turn-1]))
            def websocket(self):
                state['sockets']+=1
                accept=base64.b64encode(hashlib.sha1((self.headers['Sec-WebSocket-Key']+
                    '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
                self.send_response(101);self.send_header('Upgrade','websocket');self.send_header('Connection','Upgrade')
                self.send_header('Sec-WebSocket-Accept',accept);self.end_headers();self.connection.settimeout(8)
                turn=1;captured=nonzero=0;started=False;deadline=time.monotonic()+45
                try:
                    while time.monotonic()<deadline:
                        header=self.rfile.read(2)
                        if len(header)!=2 or header[0]&15==8:break
                        size=header[1]&127
                        if size==126:size=struct.unpack('!H',self.rfile.read(2))[0]
                        elif size==127:size=struct.unpack('!Q',self.rfile.read(8))[0]
                        if size>tool.MAX_FRAME_BYTES or not header[1]&128:raise ValueError('fixture_frame_bound')
                        mask=self.rfile.read(4);raw=self.rfile.read(size)
                        ev=json.loads(bytes(v^mask[i%4] for i,v in enumerate(raw)))
                        if ev['type']=='session.update':
                            self.send_event(dict(type='session.created',session={'id':'sess_fixture','ui_mode':'release' if ui_mode=='debug' else 'debug','ui_asr_enabled':ui_mode!='debug'}))
                            self.send_event(dict(type='session.updated',session={'id':'sess_fixture','ui_mode':ev['session']['ui_mode'],'ui_asr_enabled':ev['session']['ui_mode']=='debug',**({'tool_execution_policy':'s1b_direct_readonly_v1'} if direct else {})}))
                        elif ev['type']=='input_audio_buffer.append' and turn<=3:
                            samples,active,_=tool.pcm_summary(ev['audio'])
                            if active>8 and not started:
                                started=True
                                self.send_event(dict(type='input_audio_buffer.speech_started',item_id=f'item_input{turn}'))
                            if started:
                                captured+=samples;nonzero+=active
                                if captured>=int((len(audios[turn-1].pcm)/48000+.5)*16000):
                                    if nonzero<1000:raise ValueError('fixture_capture_nonzero_required')
                                    state['turns'].append(turn);state['samples'].append(captured)
                                    self.respond(turn);turn+=1;captured=nonzero=0;started=False
                except (OSError,ValueError,struct.error) as exc:
                    state['errors'].append(type(exc).__name__)
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.origin=f'http://127.0.0.1:{server.server_port}'
        self.raw=readiness(self.origin);self.save_receipt()
        try:
            inputs=tool.load_inputs(self.args('--execute','--scenario',direct_scenario.SCENARIO if direct else scenario.SCENARIO,
                '--record-sequence','--record-video','--observe-s','35','--timeout-s','60','--ui-mode',ui_mode))
            owner=self
            class ProbeBrowser(tool.Browser):
                def prepare(self):
                    super().prepare()
                    # Isolated media-only probe before Start: zero sockets/transcripts/tools.
                    self.tools.evaluate("""(()=>{window.__probe=new AudioContext();
                        current={ctx:window.__probe,output:window.__probe.createGain()};return true})()""")
                    self.video_start()
                    self.video_frame();self.video_frame()
                    self.tools.evaluate('new Promise(resolve=>setTimeout(()=>resolve(true),150))')
                    with owner.assertRaises(tool.SmokeError):
                        self.tools.evaluate('window.__s1Video.finish()')  # Silent audio must fail.
                    owner.assertFalse((inputs.output/'session.webm').exists())
                    owner.assertTrue(self.tools.evaluate('window.__s1Video.close()'))
                    self.tools.evaluate('window.__probe.close().then(()=>{current=null;return true})')
                    source=tool.bounded_file(tool.ROOT/'s1_browser_recording.js',16384).decode('utf-8')
                    self.tools.evaluate(source)
                    self.tools.evaluate("""(()=>{window.__probe=new AudioContext();
                        current={ctx:window.__probe,output:window.__probe.createGain()};return true})()""")
                    self.video_start()
                    self.tools.evaluate("""(()=>{__s1Video.bytes=33554432;
                        __s1Video.rec.dispatchEvent(new BlobEvent('dataavailable',{data:new Blob(['x'])}));
                        return true})()""")
                    owner.assertTrue(self.tools.evaluate('__s1Video.failed'))
                    with owner.assertRaises(tool.SmokeError):
                        self.tools.evaluate('window.__s1Video.finish()')
                    self.tools.evaluate('window.__s1Video.close()')
                    self.tools.evaluate('window.__probe.close().then(()=>{current=null;return true})')
                    self.tools.evaluate(source)
                    self.tools.evaluate('__s1Video.frames=1200')
                    with owner.assertRaises(tool.SmokeError):
                        self.tools.evaluate('window.__s1Video.frame("")')
                    self.tools.evaluate(source)  # Fresh bounded state for the one real fixture Start.
                    owner.assertEqual(self.observations.data['socket_attempts'],0)
            result,code=tool.run(inputs,browser_factory=ProbeBrowser)
            self.assertEqual(result['result'],'scenario_browser_complete_application_evidence_required',
                json.dumps({k:result.get(k) for k in ('result','cleanup','scenario_turns_completed','latency')},ensure_ascii=True))
            self.assertEqual(code,5)
            self.assertEqual(state['turns'],[1,2,3]);self.assertEqual(state['sockets'],1)
            self.assertEqual(state['errors'],[])
            self.assertEqual(result['scenario_turns_completed'],3)
            self.assertTrue(result['video']['playable'])
            self.assertGreater(result['video']['frames'],2)
            self.assertGreater(result['video']['nonzero_audio_samples'],0)
            self.assertTrue(result['cleanup']['media_closed'])
            self.assertTrue(result['human_reserve_available_after'])
            self.assertEqual((self.output/'session.webm').read_bytes()[:4],b'\x1aE\xdf\xa3')
            self.assertTrue(result['ui_mode_verified'])
            if direct:
                from live.s1_browser_latency import validate_event
                self.assertEqual(result['latency']['budget_status'],'unconfigured')
                self.assertEqual(result['latency']['reasons'],[])
                self.assertEqual(len(result['latency']['turns']),3)
                for measured in result['latency']['turns']:
                    self.assertIsInstance(measured['first_final_audio']['source_audio_end_to_first_render_ms'],(int,float))
                    self.assertIsNone(measured['first_final_audio']['source_speech_end_to_first_render_ms'])
                traces=[json.loads(line) for line in (self.output/'latency-events.jsonl').read_text(encoding='utf-8').splitlines()]
                self.assertEqual(len(traces),12)
                for observed in traces:validate_event(observed)
            self.assertEqual(result['ui_mode'], ui_mode)
            self.assertEqual(result['ui_presentation']['input_caption_count'], 0 if ui_mode=='release' else 3)
            rows=scenario.read_jsonl(self.output/'sequence.jsonl',direct_scenario.SEQUENCE_SCHEMA if direct else scenario.SEQUENCE_SCHEMA,'seq')
            self.assertEqual([r['fixture_text'] for r in rows if r['event']=='input_sent'],list(scenario.TEXTS))
            self.assertEqual([r['scenario_turn'] for r in rows if r['event']=='reply_render_drained'],[1,2,3])
            sequence=(direct_scenario.DirectSequence if direct else scenario.Sequence)(True);sequence.session='sess_fixture';sequence.records=rows
            self.app=self.evidence/'application.jsonl'
            app_rows=application_rows(sequence)
            if direct:
                for row in app_rows:
                    row.update(schema=scenario.DIRECT_APPLICATION_SCHEMA,failure_category=None,
                        tool_execution_policy='s1b_direct_readonly_v1',asr_observation=None,
                        result_schema='sophon.s1.result.v2' if row['event'] in ('tool_execution_completed',
                            'tool_result_submitted','response_create_submitted','tool_result_accepted') else None)
                    if row.get('script_after') is not None:row['script_after']='Script_1'
                    if row.get('context_revision') is not None:row['context_revision']=1
            self.save_rows(app_rows)
            self.assertEqual(scenario.verify_recording(self.output,self.app)[1],0)
            destination=self.local.parent/('scenario-chrome-'+tool.uuid.uuid4().hex)
            shutil.copytree(self.output,destination)
            shutil.copy2(self.app,destination/'application-fixture.jsonl')
            tool.write_new_json(destination/'fixture-transport.json',dict(state,qualification='isolated_fixture_not_native'))
            print('PRIVATE_CHROME_ARTIFACT='+str(destination))
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)



class ScenarioTransport:
    """External browser transport replacement; run the real reducer/accounting/filesystem."""
    failure=None
    def __init__(self,inputs,observations,deadline):
        self.inputs,self.observations=inputs,observations
        self.local=dict(has_session=True,player_active=False,render=None)
        self.cleanup={}
    def frame(self,direction,value):
        self.observations.frame(direction,json.dumps(value))
    def prepare(self):pass
    def capacity(self):return cap()
    def start(self):
        if not self.inputs.claim.is_file():raise AssertionError('missing_durable_claim')
        self.observations.data['socket_attempts']=1
        ready(self)
    def snapshot(self):
        return dict(self.local,socket_attempts=1,running=True,context_running=True,
                    mic_live=True,source_active=False,ui_mode=self.inputs.ui_mode,
                    ui_asr_enabled=self.inputs.ui_mode=='debug',ui_mode_acknowledged=True,
                    input_caption_count=(self.observations.sequence.turn if self.inputs.ui_mode=='debug' else 0),
                    asr_status_hidden=self.inputs.ui_mode=='release')
    def play(self,audio):
        turn=self.observations.sequence.turn
        self.frame('sent',dict(type='input_audio_buffer.append',audio='fixture_not_persisted'))
        input_event(self,turn)
        if self.failure=='error':event(self,'error',error={'message':'private error omitted'});return
        if self.failure=='failed':event(self,'response.done',response={'id':'resp_fail','status':'failed'});return
        if self.failure=='disconnect':self.observations.sequence.disconnected=True;return
        if self.failure=='timeout':return
        if turn==2 and self.failure!='missing_tool':
            proposals(self)
            if self.failure=='duplicate_tool':proposals(self)
        self.local=reply(self,turn)
    def close(self):
        self.cleanup=dict(session_stop_ack=True,browser_reaped=True,profile_removed=True,
                          padded_fixture_removed=True,media_closed=True)


if __name__ == '__main__':unittest.main()
