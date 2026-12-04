"""Real local WS + actual Live producer journal + actual shared mock owner.

Only the native adapter and auxiliary ASR are faked, never the business logic.
"""
import asyncio
import base64
from dataclasses import asdict, replace
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from live import mario_multiturn_process as mt
from live.sophon_live import gateway, observation as obs
from live.tests import test_mario_multiturn_process as helpers

dump = helpers.dump


class WitnessSocketTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = helpers.SocketTests.asyncSetUp
    asyncTearDown = helpers.SocketTests.asyncTearDown
    serve = helpers.SocketTests.serve
    recv = helpers.SocketTests.recv

    async def exercise(self, mode='normal', observer=None, pending_hooks=None,
                       public_fault=None, fault_ready=None):
        import numpy as np
        root = Path(self.tmp.name).resolve()
        observation_config = obs.Config(str(root),str(root/'witness.jsonl'),'synthetic-task')
        config_path = root/'observation.json'; pin = dump(config_path,asdict(observation_config))
        sessions, engines, public = [], [], []
        peer_closed = asyncio.Event()
        class Engine:
            def __init__(self,*_):
                self.q = asyncio.Queue(); self.results = []; self.closed = False
                engines.append(self)
            async def start(self,**_): pass
            async def send_audio(self,_): pass
            async def close(self): self.closed = True
            async def tool_result(self,cid,text,speak=True):
                self.results.append((cid,text,speak))
                if mode == 'no_answer': return True
                await self.reply('answer','MOCK synthetic answer')
                return True
            async def reply(self,rid,text,call=False):
                await self.q.put({'t':'text','rid':rid,'delta':text})
                await self.q.put({'t':'audio','rid':rid,'sr':16000,'pcm':np.zeros(1600,np.float32)})
                if call:
                    await self.q.put({'t':'tool_call','name':'delegate','call_id':'native_call',
                                      'arguments':{'task':'synthetic delegated task'}})
                await self.q.put({'t':'done','rid':rid,'status':'completed'})
        class PublicWS:
            def __init__(self,ws): self.ws = ws
            async def send(self,raw):
                event = json.loads(raw)
                public.append(event)
                await self.ws.send(raw)
                if public_fault and event['type'] == 'session.delegation.created':
                    await fault_ready.wait()
                    if public_fault == 'disconnect':
                        await self.ws.close()
                    else:
                        duplicate = json.loads(raw)
                        if public_fault == 'conflict': duplicate['delegation']['task'] = 'conflicting task'
                        if public_fault == 'wrong-session': duplicate['session_id'] = 'wrong'
                        await self.ws.send(json.dumps(duplicate))
            async def close(self): await self.ws.close()
        with obs.Journal(observation_config) as journal:
            original_record = journal.record
            async def record(kind,sid,**metadata):
                if mode=='missing_first_drain' and kind=='local_drained': return
                await original_record(kind,sid,**metadata)
            journal.record = record
            async def peer(ws):
                s = gateway.LiveSession(PublicWS(ws),SimpleNamespace(engine='unused',bridge='unused',
                        live_observation=journal),lambda _: 'synthetic greeting' if not engines[0].results
                        and s.input_samples <= 9600 else 'synthetic vehicle query',asyncio.Lock())
                sessions.append(s)
                count = 0
                try:
                    async for raw in ws:
                        event = json.loads(raw); self.received.append(event)
                        await s.on_event(event)
                        if event['type'] == 'session.input_audio.append':
                            count += 1
                            if count == (3 if mode=='early_cut' else 4):
                                await s.engine.reply('greeting','synthetic hello')
                                if mode=='early_cut':
                                    # Queueing a native event is not its consumption.
                                    # Do not accept the tail until the real producer cut
                                    # fixes this test's intended 7200-sample boundary.
                                    async with asyncio.timeout(6):
                                        while not s._sources: await asyncio.sleep(.01)
                                    first_source = next(iter(s._sources.values()))['source']
                                    self.assertEqual(first_source['input_range'],[0,7200])
                            elif count == 8:
                                await s.engine.reply('business','synthetic working',True)
                finally:
                    try:
                        await s.close('synthetic-finish')
                    finally:
                        peer_closed.set()
            config = await self.serve(peer,'s2',samples=(7200,7200))
            # Loud independent PCM permits the actual producer's ASR eligibility check.
            manifest_path = root/'audio.json'; manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            for i,row in enumerate(manifest['turns'],1):
                with wave.open(row['wav'],'wb') as w:
                    w.setparams((1,2,24000,0,'NONE','not compressed'))
                    w.writeframes((6000*i).to_bytes(2,'little',signed=True)*7200)
                row['audio'] = mt.replay.load_wav(row['wav']).info
            config = replace(config,audio_manifest_sha256=dump(manifest_path,manifest),
                             observation_config=str(config_path),observation_config_sha256=pin,
                             pending_mock=pending_hooks is not None,
                             first_wait_s=2 if mode=='missing_first_drain' else 5,
                             post_wait_s=4 if mode=='no_answer' else 12,session_s=25)
            with patch.object(gateway,'VllmOmniAdapter',Engine):
                try:
                    result = await mt.run(config.prepare(),event_observer=observer,pending_hooks=pending_hooks)
                finally:
                    if sessions:
                        # Includes the real producer's QUERY_WAIT_S cleanup budget;
                        # assertion remains completed/owned0, not a fixed sleep.
                        await asyncio.wait_for(peer_closed.wait(),6)
            self.assertTrue(all(e.closed for e in engines))
            self.assertTrue(all(not s._owned for s in sessions))
            return result,public,engines

    async def test_same_s2_ws_actual_witness_one_jump_terminal_exact_ack_separate_answer(self):
        result,public,engines = await self.exercise()
        self.assertEqual(result['status'],'observed-mock-roundtrip',result['error'])
        self.assertEqual(result['connections'],1); self.assertEqual(self.connections,1)
        self.assertEqual([t['mock_applications'] for t in result['turns']],[0,1])
        self.assertEqual(result['mock_receipt']['application_count'],1)
        self.assertEqual(result['mock_receipt']['before_revision'],0)
        self.assertEqual(result['mock_receipt']['after_revision'],1)
        self.assertEqual(result['mock_receipt']['after_script'],'MOCK_VEHICLE_QUERY')
        self.assertEqual(result['terminal_results_sent'],1)
        self.assertEqual(result['response_create_sent'],0)
        self.assertTrue(result['gateway_ack']); self.assertTrue(result['after_result_answer_observed'])
        witness = result['internal_observation']
        self.assertTrue(witness['exact_ack_joined']); self.assertEqual(witness['rows_pending'],0)
        self.assertEqual([r['post_ack_serialized'] for r in witness['responses']],[False,False,True])
        self.assertTrue(all(r['native_done'] and r['local_output_drained'] for r in witness['responses']))
        terminals = [e for e in self.received if e['type']=='session.commentary.append']
        self.assertEqual(len(terminals),1)
        delegations = [e for e in public if e['type']=='session.delegation.created']
        self.assertEqual(len(delegations),1)
        self.assertEqual(terminals[0]['delegation_id'],delegations[0]['delegation']['id'])
        acks = [e for e in public if e['type']=='session.commentary.appended']
        self.assertEqual(acks[0]['client_event_id'],terminals[0]['event_id'])
        self.assertEqual(len(engines[0].results),1)
        self.assertEqual(engines[0].results[0][0],'native_call')
        self.assertFalse(result['native_attachment']); self.assertFalse(result['semantic_commit'])
        self.assertFalse(result['playback_verified']); self.assertEqual(result['cleanup_pending'],0)
        for e in public:
            if e['type']=='session.output_transcript.delta':
                self.assertEqual(set(e),{'type','delta','start_ms','end_ms','event_id'})
        self.assertNotIn('synthetic vehicle query',json.dumps(result))
        self.assertNotIn('synthetic delegated task',json.dumps(result))

    async def test_exact_zero_tail_prefix_may_be_cut_with_next_input_not_greeting_query(self):
        result,public,_ = await self.exercise('early_cut')
        self.assertEqual(result['status'],'observed-mock-roundtrip',result['error'])
        sources = [e['delegation']['query_evidence']['sources'] for e in public if e['type']=='session.delegation.created'][0]
        complete = [s for s in sources if s['status']=='complete']
        self.assertEqual(len(complete),1)
        self.assertEqual(complete[0]['source']['input_range'][0],7200)
        self.assertGreater(complete[0]['source']['input_range'][1],9600)
        self.assertTrue(all(s['status']=='empty' or s is complete[0] for s in sources))
        self.assertTrue(all(s['source']['input_range'][0] >= 7200 for s in sources))
        self.assertNotEqual(result['turns'][0]['asr_sha256'],result['turns'][1]['asr_sha256'])

    async def test_missing_actual_first_drain_witness_never_sends_second_input(self):
        result,_,engines = await self.exercise('missing_first_drain')
        self.assertEqual(result['error'],'turn-observation-deadline')
        self.assertEqual(len(result['turns']),1)
        self.assertTrue(result['turns'][0]['completed_asr'])
        self.assertFalse(result['turns'][0]['response_completed'])
        self.assertIsNone(result['mock_receipt']); self.assertEqual(result['terminal_results_sent'],0)
        self.assertEqual(engines[0].results,[]); self.assertEqual(result['cleanup_pending'],0)

    async def test_ack_alone_is_not_separately_observed_answer(self):
        result,_,engines = await self.exercise('no_answer')
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['error'],'turn-observation-deadline')
        self.assertTrue(result['gateway_ack']); self.assertFalse(result['after_result_answer_observed'])
        self.assertEqual(result['terminal_results_sent'],1)
        self.assertEqual(result['mock_receipt']['application_count'],1)
        self.assertEqual(result['cleanup_pending'],0)

    async def test_s2_cancellation_after_mock_preserves_receipt_without_terminal(self):
        final = []
        def observe(stage,data):
            if stage=='mock-applied': asyncio.current_task().cancel()
            if stage=='closed': final.append(data)
        with self.assertRaises(asyncio.CancelledError): await self.exercise(observer=observe)
        self.assertEqual(final[0]['terminal_results_sent'],0)
        self.assertEqual(final[0]['mock_receipt']['application_count'],1)
        self.assertEqual(final[0]['cleanup_pending'],0)




class WitnessJoinTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory(prefix='sophon-witness-joins-')
        self.addCleanup(self.tmp.cleanup)
        packet = helpers.SyntheticPacket(self.tmp.name)
        self.c = mt.Conversation('s2','session1',packet.config.load_audio(),.1)
        state = self.c.begin_turn(); state.sent=True; state.sent_samples=4800; state.sent_frames=2
        self.wire = helpers.WireSources()
        events,self.source = self.wire.source(1,0,2400,0,1,'synthetic greeting')
        for event in events: self.c.observe(event)
        self.w = mt.S2Witness(self.c,SimpleNamespace(partial=False))
        self.seq = 0

    def row(self,kind,**values):
        self.seq += 1
        return dict(kind=kind,session_id='session1',seq=self.seq,**values)

    def opened(self,**changes):
        import copy
        source = copy.deepcopy(self.source['source'])
        result = self.row('response_open',response_id='r1',sources=[source],
                          input_horizon={'input_samples':2400,'input_frames':1,'asr_samples':1600})
        result.update(changes)
        return result

    def text(self,eid='out1',rid='r1',count=3):
        self.c.observe(helpers.ev('session.output_transcript.delta',event_id=eid,delta='abc',start_ms=0,end_ms=100))
        return self.row('public_text',response_id=rid,event_id=eid,text_chars=count)

    def finish_greeting(self):
        self.w.add([self.opened(),self.row('native_done',response_id='r1',native_status='completed')])
        self.w.add([self.text(),self.row('local_drained',response_id='r1')])
        self.assertTrue(self.c.first_boundary())

    def test_native_done_public_text_and_local_drain_are_distinct_required_observations(self):
        self.w.add([self.opened()])
        self.w.add([self.text()]); self.assertFalse(self.c.first_boundary())
        self.w.add([self.row('native_done',response_id='r1',native_status='completed')])
        self.assertFalse(self.c.first_boundary())
        self.w.add([self.row('local_drained',response_id='r1')])
        self.assertTrue(self.c.first_boundary())
        self.w.reader.partial = True; self.assertFalse(self.c.first_boundary())

    def test_wrong_session_changed_revision_ranges_or_horizon_fence(self):
        import copy
        for field in ('session','revision','range','horizon'):
            with self.subTest(field=field):
                row = self.opened()
                if field=='session': row['session_id']='wrong'
                if field=='revision': row['sources'][0]['revision']=2
                if field=='range': row['sources'][0]['input_range'][1]=2401
                if field=='horizon': row['input_horizon']['input_samples']=2401
                self.w = mt.S2Witness(self.c,SimpleNamespace(partial=False)); self.c.failed=False
                with self.assertRaises(mt.Error): self.w.add([copy.deepcopy(row)])
                self.assertTrue(self.c.failed)

    def test_missing_wrong_public_event_id_cannot_satisfy_boundary(self):
        self.w.add([self.opened()])
        self.c.observe(helpers.ev('session.output_transcript.delta',event_id='actual',delta='abc'))
        self.w.add([self.row('public_text',response_id='r1',event_id='wrong',text_chars=3)])
        self.assertFalse(self.c.first_boundary()); self.assertFalse(self.w.quiet())
        self.assertEqual(len(self.w.rows),1)

    def test_conflicting_public_count_unknown_response_and_noncompleted_native_done_fence(self):
        self.w.add([self.opened()])
        with self.assertRaises(mt.Error): self.w.add([self.text(count=4)])
        self.assertTrue(self.c.failed)
        for row in (self.row('native_done',response_id='wrong',native_status='completed'),
                    self.row('native_done',response_id='r1',native_status='cancelled')):
            self.c.failed=False; self.w.rows=[]
            with self.assertRaises(mt.Error): self.w.add([row])

    def test_late_prior_response_and_reused_response_id_fence_after_second_input(self):
        self.finish_greeting(); self.c.begin_turn().sent=True
        with self.assertRaises(mt.Error): self.w.add([self.row('public_text',response_id='r1',event_id='late',text_chars=3)])
        self.c.failed=False; self.w.rows=[]
        with self.assertRaises(mt.Error): self.w.add([self.opened()])

    def test_exact_ack_is_not_an_answer_and_preack_open_cannot_be_relabelled(self):
        self.finish_greeting(); state=self.c.begin_turn(); state.sent=True
        self.c.terminal_sent=True; self.c.commentary_id='terminal1'
        self.c.observe(helpers.ev('session.commentary.appended',event_id='ack1',client_event_id='terminal1'))
        self.w.add([self.row('public_ack',event_id='ack1',client_event_id='terminal1')])
        self.assertTrue(self.c.ack); self.assertFalse(self.c.answer_observed)
        self.w.add([self.row('response_open',response_id='answer',sources=[],
                             input_horizon={'input_samples':4800,'input_frames':2,'asr_samples':3200})])
        self.assertFalse(self.c.answer_observed)
        self.w.add([self.text(eid='answer-text',rid='answer')])
        self.assertTrue(self.c.answer_observed); self.assertFalse(self.w.answer_done())


class PreflightTests(unittest.TestCase):
    def test_missing_unavailable_corrupt_or_stale_required_witness_spends_zero_connections(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix='sophon-witness-preflight-') as root:
            packet = helpers.SyntheticPacket(root,'ws://127.0.0.1:12345/v1/live/sessions','s2')
            root = packet.root; path = root/'config.json'
            unavailable = root/'unavailable.json'
            corrupt = root/'corrupt.json'; pin = dump(corrupt,{'schema':'invalid'})
            for index,(witness,pinned) in enumerate(((None,None),(str(unavailable),'0'*64),(str(corrupt),pin))):
                config = replace(packet.config,observation_config=witness,observation_config_sha256=pinned)
                dump(path,asdict(config)); report = root/('report'+str(index)+'.json')
                with patch.object(mt.platform,'system',return_value='Linux'), \
                     patch.object(mt,'connect_upstream',side_effect=AssertionError('no connection permitted')), \
                     patch('sys.stdout',new_callable=io.StringIO):
                    self.assertEqual(mt.main(['--config',str(path),'--run','--report',str(report)]),2)
                result = json.loads(report.read_text(encoding='utf-8'))
                self.assertEqual(result['connections'],0)
                self.assertEqual(result['status'],'supported-gap')
            oc = obs.Config(str(root),str(root/'stale.jsonl'),'task')
            oc_path = root/'observation.json'; oc_pin = dump(oc_path,asdict(oc))
            with obs.Journal(oc) as writer:
                asyncio.run(writer.record('cancel','old-session'))
                config = replace(packet.config,observation_config=str(oc_path),observation_config_sha256=oc_pin)
                with self.assertRaises(obs.ObservationError): config.prepare()


if __name__ == '__main__': unittest.main()
