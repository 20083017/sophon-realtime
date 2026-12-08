"""Recording consumer against actual application diagnostics; no live service."""
import asyncio
import json
import unittest

from live import s1_browser_scenario as scenario
from live import s1_browser_smoke as tool
from live.sophon_live.s1_application import S1ApplicationSession
from live.sophon_live.s1_diagnostics import ApplicationDiagnostics
from live.sophon_live.s1_routes import RouteSession
from live.tests.test_s1_browser_scenario import (
    event, input_event, proposals, ready, reply,
)

from live.tests import test_s1_browser_scenario as fixtures


class RecordingApplicationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.ScenarioTests.setUp
    save_receipt = fixtures.ScenarioTests.save_receipt
    complete_sequence = fixtures.ScenarioTests.complete_sequence
    write_evidence = fixtures.ScenarioTests.write_evidence
    save_rows = fixtures.ScenarioTests.save_rows

    async def test_actual_producer_immutable_config_and_matching_receipts_for_both_actions(self):
        await self.assert_actual_flow(False)

    async def test_actual_producer_receipt_inside_output_write_keeps_real_sample(self):
        await self.assert_actual_flow(True)

    async def assert_actual_flow(self, receipt_inside_output):
        sequence = self.complete_sequence()
        self.write_evidence(sequence)
        self.app.unlink()  # Only this test's just-created controlled placeholder.
        sink = await ApplicationDiagnostics.open(str(self.evidence), str(self.app))

        class Peer:
            def __init__(self):
                self.owner = None
                self.continued = asyncio.Queue()
                self.updates = []
                self.outputs = []
            async def send(self, raw):
                value = json.loads(raw)
                if self.owner is None:
                    return
                if value['type'] == 'session.update':
                    self.updates.append(value['session'])
                    if len(self.updates) > 1:
                        # Model the installed locked-native guard, not a fake
                        # successful context ACK after each business action.
                        await self.owner.on_upstream(dict(type='error',error={'code':'context_locked'}))
                        return
                    await self.owner.on_upstream(dict(type='session.updated', session={'id':sequence.session}))
                if value['type'] == 'conversation.item.create':
                    self.outputs.append(value['item'])
                    if receipt_inside_output:
                        await self.owner.on_upstream(dict(type='conversation.item.created',
                            item=dict(self.outputs[-1])))
                if value['type'] == 'response.create':
                    # Fake only external transport. This is the gateway's exact
                    # accepted function output echo, not a native session ACK.
                    if not receipt_inside_output:
                        await self.owner.on_upstream(dict(type='conversation.item.created',
                            item=dict(self.outputs[-1])))
                    self.continued.put_nowait(True)
            async def close(self):
                pass

        browser, upstream = Peer(), Peer()
        session = S1ApplicationSession(browser, upstream, 's1_b',
            lambda route, sid: RouteSession(route, sid), diagnostics=sink.session())
        upstream.owner = session
        try:
            await session.on_upstream(dict(type='session.created', session={'id':sequence.session}))
            await session.update(dict(audio={},instructions=session.session.instructions,
                tools=session.session.tools,tool_choice='auto'))
            initial_instructions=session.session.instructions
            initial_tools=session.session.tools
            await session.on_upstream(dict(type='input_audio_buffer.committed', item_id='item_input2'))
            await session.on_upstream(dict(type='conversation.item.input_audio_transcription.completed',
                item_id='item_input2', transcript=scenario.TEXTS[1]))
            worker = asyncio.create_task(session.execute_tools())
            session.tasks.append(worker)
            for record in sequence.records:
                if record['event'] != 'tool_proposal':
                    continue
                await session.on_upstream(dict(type='response.function_call_arguments.done',
                    call_id=record['call_id'], name=record['tool_name'],
                    arguments=json.dumps(record['arguments'])))
                await asyncio.wait_for(upstream.continued.get(), 2)
        finally:
            await session.close()
            await sink.close()
        rows = [json.loads(line) for line in self.app.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(len(upstream.updates),1)
        self.assertEqual(upstream.updates[0]['instructions'],initial_instructions)
        self.assertEqual(upstream.updates[0]['tools'],initial_tools)
        self.assertFalse(any(r['event']=='context_update_completed' for r in rows))
        self.assertEqual([r['tool_name'] for r in rows if r['event']=='tool_result_accepted'],
                         ['switch_script','mario_skill'])
        self.assertTrue(all(r['schema']==scenario.CURRENT_APPLICATION_SCHEMA for r in rows))
        self.assertTrue(all(r['failure_category'] is None for r in rows))
        outputs=[json.loads(item['output']) for item in upstream.outputs]
        self.assertEqual([o['schema'] for o in outputs],['sophon.s1.result.v1']*2)
        self.assertEqual([o['context']['revision'] for o in outputs],[1,2])
        self.assertTrue(all(o['context']['current_script']=='Script_4' for o in outputs))
        self.assertEqual([item['call_id'] for item in upstream.outputs],['call_tool0','call_tool1'])
        self.assertTrue(rows[-1]['diagnostics_complete'])
        self.assertEqual(rows[-1]['unsettled_calls'],0)
        self.assertEqual(scenario.verify_recording(self.output, self.app)[1], 0)

    async def test_incorrect_seat_counts_and_negative_availability_rejected(self):
        wrong = ('虚构车辆 DEMO_CAR 可用，有14个座位。',
                 '虚构车辆 DEMO_CAR 可用，有四十个座位。',
                 'Fictional DEMO_CAR is unavailable and has 4 seats.')
        for text in wrong:
            with self.subTest(reply=text):
                sequence = scenario.Sequence(True)
                ready(sequence)
                audios = scenario.load_scenario(tool.ROOT)
                sequence.begin(audios[0]); input_event(sequence, 1)
                self.assertTrue(sequence.drained(reply(sequence, 1)))
                sequence.begin(audios[1]); input_event(sequence, 2); proposals(sequence)
                event(sequence, 'response.output_audio.delta', response_id='resp_bad',
                      item_id='item_bad', delta='AQACAA==')
                event(sequence, 'response.output_audio_transcript.done', response_id='resp_bad', transcript=text)
                event(sequence, 'response.done', response={'id':'resp_bad', 'status':'completed'})
                snapshot = reply_snapshot()
                with self.assertRaises(tool.SmokeError):
                    sequence.drained(snapshot)


def reply_snapshot():
    from live.tests.test_s1_browser_smoke import render
    return dict(has_session=True, player_active=False,
        render=dict(render(), sample_end=2, consumed_samples=2),
        drain=dict(response_id='resp_bad', item_id='item_bad', status='complete',
                   sample_end=2, consumed_samples=2))


if __name__ == '__main__':
    unittest.main()


class DirectRecordingApplicationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    from live.tests.test_s1_browser_direct import DirectEvidenceTests as _Direct
    setUp = _Direct.setUp
    save_receipt = _Direct.save_receipt
    complete = _Direct.complete
    build_evidence = _Direct.build_evidence

    async def test_actual_direct_producer_join_debug_without_asr(self):
        await self.assert_direct_flow('debug')

    async def test_actual_direct_producer_join_release_without_asr(self):
        await self.assert_direct_flow('release')

    async def test_actual_direct_producer_asr_failure_is_observation_not_rejection(self):
        await self.assert_direct_flow('release',failed_asr=True)

    async def assert_direct_flow(self,mode,*,failed_asr=False):
        app,_=self.build_evidence(mode);app.unlink()
        sink=await ApplicationDiagnostics.open(str(self.evidence),str(app))
        class Peer:
            def __init__(self):
                self.owner=None;self.outputs=[];self.updates=[];self.continued=asyncio.Event()
            async def send(self,raw):
                message=json.loads(raw)
                if self.owner is None:return
                if message['type']=='session.update':
                    self.updates.append(message['session'])
                    await self.owner.on_upstream(dict(type='session.updated',session=dict(
                        id='sess_fixture',tool_execution_policy='s1b_direct_readonly_v1')))
                elif message['type']=='conversation.item.create':
                    self.outputs.append(message['item'])
                    await self.owner.on_upstream(dict(type='conversation.item.created',item=message['item']))
                elif message['type']=='response.create':self.continued.set()
            async def close(self):pass
        browser,upstream=Peer(),Peer()
        session=S1ApplicationSession(browser,upstream,'s1_b',
            lambda route,sid:RouteSession(route,sid,s1b_direct_readonly=True),
            diagnostics=sink.session(),ui_mode=mode)
        upstream.owner=session
        try:
            await session.on_upstream(dict(type='session.created',session=dict(id='sess_fixture')))
            await session.update(dict(audio={}))
            await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_2'))
            worker=asyncio.create_task(session.execute_tools());session.tasks.append(worker)
            await session.on_upstream(dict(type='response.function_call_arguments.done',
                call_id='direct_call',input_item_id='input_2',name='mario_skill',
                arguments=json.dumps(dict(skill='vehicle_query',params=dict(vehicle_id='DEMO_CAR')))))
            await asyncio.wait_for(upstream.continued.wait(),2)
            if failed_asr:
                await session.on_upstream(dict(type='conversation.item.input_audio_transcription.failed',item_id='input_2'))
        finally:
            await session.close();await sink.close()
        self.assertEqual(len(upstream.updates),1)
        self.assertEqual(len(upstream.outputs),1)
        self.assertEqual(session.transcripts,{})
        result=json.loads(upstream.outputs[0]['output'])
        self.assertEqual(result['schema'],'sophon.s1.result.v2')
        self.assertEqual(result['context']['current_script'],'Script_1')
        self.assertEqual(result['context']['revision'],1)
        verified,code=scenario.verify_recording(self.output,app)
        self.assertEqual(code,0,verified)
        self.assertEqual(verified['functional_result'],'pass')
        self.assertEqual(verified['asr_observation']['completed_turns'],[])
        self.assertEqual(verified['latency']['budget_status'],'unconfigured')
