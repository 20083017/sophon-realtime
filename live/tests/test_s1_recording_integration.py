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

    async def test_actual_producer_requires_context_ack_for_both_actions(self):
        sequence = self.complete_sequence()
        self.write_evidence(sequence)
        self.app.unlink()  # Only this test's just-created controlled placeholder.
        sink = await ApplicationDiagnostics.open(str(self.evidence), str(self.app))

        class Peer:
            def __init__(self):
                self.owner = None
                self.continued = asyncio.Queue()
            async def send(self, raw):
                value = json.loads(raw)
                if value['type'] == 'session.update' and self.owner is not None:
                    await self.owner.on_upstream(dict(type='session.updated', session={'id':sequence.session}))
                if value['type'] == 'response.create':
                    self.continued.put_nowait(True)
            async def close(self):
                pass

        browser, upstream = Peer(), Peer()
        session = S1ApplicationSession(browser, upstream, 's1_b',
            lambda route, sid: RouteSession(route, sid), diagnostics=sink.session())
        upstream.owner = session
        try:
            await session.on_upstream(dict(type='session.created', session={'id':sequence.session}))
            await session.update(dict(audio={}))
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
        self.assertEqual([r['tool_name'] for r in rows if r['event']=='context_update_completed'],
                         ['switch_script', 'mario_skill'])
        self.assertTrue(rows[-1]['diagnostics_complete'])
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
