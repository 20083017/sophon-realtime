"""Offline direct-tool orchestration and same-clock latency contracts."""
import json
import unittest
from live import s1_browser_scenario as legacy
from live import s1_browser_smoke as tool
from live.tests.test_s1_browser_scenario import ready, event, reply


class DirectSequenceTests(unittest.TestCase):
    def sequence(self):
        from live.s1_browser_direct import DirectSequence
        seq = DirectSequence(True)
        ready(seq)
        return seq

    def start(self, seq, turn):
        seq.begin(legacy.load_scenario(tool.ROOT)[turn-1])
        event(seq, 'input_audio_buffer.speech_started', item_id=f'input_{turn}')

    def test_direct_skill_precedes_asr_and_does_not_require_switch(self):
        seq = self.sequence()
        self.start(seq, 1)
        self.assertTrue(seq.drained(reply(seq, 1)))
        self.start(seq, 2)
        event(seq, 'response.function_call_arguments.done', call_id='direct_call',
              response_id='direct_tool', input_item_id='input_2', name='mario_skill',
              arguments=json.dumps({'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}}))
        event(seq, 'response.done', response={'id':'direct_tool','status':'completed'})
        self.assertTrue(seq.drained(reply(seq, 2)))
        self.assertEqual([v[0] for v in seq.calls.values()], ['mario_skill'])
        self.assertFalse(any(r['event']=='input_transcription' for r in seq.records))

    def test_missing_or_wrong_input_identity_never_borrows_current_input(self):
        for iid in (None, 'wrong'):
            seq = self.sequence(); self.start(seq, 1)
            self.assertTrue(seq.drained(reply(seq, 1))); self.start(seq, 2)
            with self.assertRaises(tool.SmokeError):
                event(seq, 'response.function_call_arguments.done', call_id='call',
                      response_id='tool', input_item_id=iid, name='mario_skill',
                      arguments={'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
            self.assertEqual(seq.calls, {})

    def test_late_asr_retains_original_turn(self):
        seq=self.sequence();self.start(seq, 1)
        self.assertTrue(seq.drained(reply(seq, 1)));self.start(seq, 2)
        event(seq, 'conversation.item.input_audio_transcription.completed',
              item_id='input_1', transcript='你好。')
        record=seq.records[-1]
        self.assertEqual((record['event'],record['scenario_turn'],record['input_id']),
                         ('input_transcription',1,'input_1'))

    def test_empty_failed_or_conflicting_asr_is_observation_not_business_gate(self):
        seq=self.sequence();self.start(seq,1)
        event(seq,'conversation.item.input_audio_transcription.completed',item_id='input_1',transcript='')
        event(seq,'conversation.item.input_audio_transcription.failed',item_id='input_1')
        event(seq,'conversation.item.input_audio_transcription.completed',item_id='input_1',transcript='你好。')
        event(seq,'conversation.item.input_audio_transcription.completed',item_id='input_1',transcript='conflict')
        self.assertTrue(seq.drained(reply(seq,1)))
        self.assertEqual(seq.asr_issues,dict(unavailable=1,failed=1,duplicate_or_conflict=1))
        self.assertEqual(sum(r['event']=='input_transcription' for r in seq.records),1)

    def test_legacy_sequence_keeps_two_tool_contract(self):
        seq=legacy.Sequence(True);ready(seq)
        seq.begin(legacy.load_scenario(tool.ROOT)[0])
        self.assertFalse(seq.drained(reply(seq,1)))


class DirectRunnerTests(unittest.TestCase):
    from live.tests.test_s1_browser_smoke import SmokeTests as _Baseline
    setUp = _Baseline.setUp
    args = _Baseline.args
    save_receipt = _Baseline.save_receipt
    get_bytes = _Baseline.get_bytes

    def test_new_scenario_dry_run_does_not_claim_or_start(self):
        from live import s1_browser_direct as direct
        inputs=tool.load_inputs(self.args('--scenario',direct.SCENARIO,'--record-sequence'))
        summary,code=tool.run(inputs,get_bytes=lambda *a:self.fail('network'),
                              browser_factory=lambda *a:self.fail('browser'))
        self.assertEqual(code,0);self.assertEqual(summary['scenario'],direct.SCENARIO)
        self.assertFalse(inputs.output.exists());self.assertFalse(inputs.claim.exists())

    def test_full_direct_runner_can_finish_without_asr_in_release(self):
        self.assert_direct_runner('release')

    def test_full_direct_runner_can_finish_without_asr_in_debug(self):
        self.assert_direct_runner('debug')

    def assert_direct_runner(self, mode):
        from live import s1_browser_direct as direct
        from live.tests.test_s1_browser_scenario import ScenarioTransport
        from live.tests.test_s1_browser_smoke import cap
        class Transport(ScenarioTransport):
            def play(self,audio,metadata=None):
                turn=self.observations.sequence.turn
                self.frame('sent',dict(type='input_audio_buffer.append',audio='fixture_omitted'))
                event(self,'input_audio_buffer.speech_started',item_id=f'input_{turn}')
                if turn==2:
                    event(self,'response.function_call_arguments.done',call_id='direct_call',
                        response_id='direct_tool',input_item_id='input_2',name='mario_skill',
                        arguments={'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
                    event(self,'response.done',response={'id':'direct_tool','status':'completed'})
                self.local=reply(self,turn)
            def snapshot(self):
                result=super().snapshot();result['input_caption_count']=0;return result
        inputs=tool.load_inputs(self.args('--execute','--scenario',direct.SCENARIO,
            '--record-sequence','--ui-mode',mode))
        summary,code=tool.run(inputs,get_bytes=self.get_bytes,browser_factory=Transport)
        self.assertEqual(summary['result'],'scenario_browser_complete_application_evidence_required')
        self.assertEqual(code,5);self.assertEqual(summary['scenario_turns_completed'],3)
        self.assertEqual(summary['observations']['max_input_transcript_chars'],0)
        self.assertEqual(summary['ui_presentation']['input_caption_count'],0)
        self.assertTrue(summary['cleanup']['media_closed'])


class DirectEvidenceTests(unittest.TestCase):
    setUp = DirectRunnerTests.setUp
    args = DirectRunnerTests.args
    save_receipt = DirectRunnerTests.save_receipt
    get_bytes = DirectRunnerTests.get_bytes
    def complete(self):
        from live.s1_browser_direct import DirectSequence
        seq=DirectSequence(True);ready(seq)
        for turn,audio in enumerate(legacy.load_scenario(tool.ROOT),1):
            seq.begin(audio)
            event(seq,'input_audio_buffer.speech_started',item_id=f'input_{turn}')
            if turn==2:
                event(seq,'response.function_call_arguments.done',call_id='direct_call',
                    response_id='direct_tool',input_item_id='input_2',name='mario_skill',
                    arguments={'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}})
                event(seq,'response.done',response={'id':'direct_tool','status':'completed'})
            self.assertTrue(seq.drained(reply(seq,turn)))
        return seq

    def build_evidence(self, ui_mode='debug'):
        from live import s1_browser_direct as direct
        from live.tests.test_s1_browser_scenario import application_rows
        seq=self.complete();self.output.mkdir();seq.emit('browser_closed',cleanup_complete=True)
        seq.write(self.output)
        tool.write_new_json(self.output/'summary.json',dict(schema='sophon.s1-browser-smoke.v1',
            attempt_claimed=True,record_sequence=True,socket_attempts_observed=1,
            gateway_session_created_observed=True,reserved_human_sessions=1,
            scenario=direct.SCENARIO,scenario_turns_completed=3,
            ui_mode=ui_mode,ui_mode_verified=True,ui_presentation=dict(ui_mode=ui_mode,
                ui_asr_enabled=ui_mode=='debug',ui_mode_acknowledged=True,input_caption_count=0,
                asr_status_hidden=ui_mode=='release'),observations=dict(ui_mode=ui_mode,
                ui_asr_enabled=ui_mode=='debug',max_input_transcript_chars=0),
            result='scenario_browser_complete_application_evidence_required',
            human_reserve_available_after=True,cleanup=dict(session_stop_ack=True,
                browser_reaped=True,profile_removed=True,padded_fixture_removed=True,media_closed=True)))
        rows=application_rows(seq)
        for row in rows:
            row.update(schema=legacy.DIRECT_APPLICATION_SCHEMA,failure_category=None,
                tool_execution_policy='s1b_direct_readonly_v1',asr_observation=None,
                result_schema='sophon.s1.result.v2' if row['event'] in ('tool_execution_completed',
                    'tool_result_submitted','response_create_submitted','tool_result_accepted') else None)
            if row.get('script_after') is not None:row['script_after']='Script_1'
            if row.get('context_revision') is not None:row['context_revision']=1
        app=self.evidence/'application-direct.jsonl'
        app.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
        return app,rows

    def test_direct_execution_receipt_proof_without_asr(self):
        app,_=self.build_evidence()
        result,code=legacy.verify_recording(self.output,app)
        self.assertEqual(code,0,result)
        self.assertEqual(result['functional_result'],'pass')
        self.assertFalse(result['trace_complete'])

    def test_direct_proposal_or_spoken_facts_without_receipt_do_not_verify(self):
        app,rows=self.build_evidence()
        rows=[r for r in rows if r['event']!='tool_result_accepted']
        for i,row in enumerate(rows,1):row['event_seq']=i
        app.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
        self.assertEqual(legacy.verify_recording(self.output,app)[1],5)

    def test_new_flow_cannot_be_relabelled_historical_evidence(self):
        app,rows=self.build_evidence()
        for row in rows:row['schema']=legacy.CURRENT_APPLICATION_SCHEMA
        app.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
        self.assertEqual(legacy.verify_recording(self.output,app)[1],5)


@unittest.skipUnless(__import__('os').environ.get('S1_BROWSER_OFFLINE_CHROME')=='1',
                     'optional isolated Chrome fixture')
class DirectChromeTests(unittest.TestCase):
    setUp = DirectRunnerTests.setUp
    args = DirectRunnerTests.args
    save_receipt = DirectRunnerTests.save_receipt
    from live.tests.test_s1_browser_scenario import ScenarioTests as _Scenario
    save_rows = _Scenario.save_rows

    def test_actual_chrome_direct_debug(self):
        self._Scenario.assert_actual_chrome_three_turns(self,'debug',direct=True)

    def test_actual_chrome_direct_release(self):
        self._Scenario.assert_actual_chrome_three_turns(self,'release',direct=True)
