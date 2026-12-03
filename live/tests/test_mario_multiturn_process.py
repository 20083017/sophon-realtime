"""Synthetic independent cases and real loopback sockets; never a native model.

Generated manifest packets test the converter/runner interface. They are not
receipts or substitutes for the selected user's original recordings.
"""
import asyncio
import base64
import copy
from dataclasses import asdict, replace
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from live import mario_multiturn_process as mt


def ev(kind, **values):
    return {'type':kind, **values}


def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8')
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SyntheticPacket:
    """All bytes authored here; no original M4A is opened or represented."""
    def __init__(self, root, url='ws://127.0.0.1:12345/v1/realtime', protocol='s1', samples=(2400,2400)):
        self.root = Path(root).resolve()
        self.manifest = {'schema':mt.MANIFEST_SCHEMA,'origin':'user-provided-private',
                         'artifact_root':str(self.root),'turns':[]}
        for i,(name,role) in enumerate(zip(mt.TURN_IDS,mt.ROLES)):
            path = self.root/(name+'.wav')
            with wave.open(str(path),'wb') as w:
                w.setparams((1,2,24000,0,'NONE','not compressed'))
                w.writeframes((bytes((i+1,0)))*samples[i])
            audio = mt.replay.load_wav(path)
            source = b'independent synthetic interface packet '+name.encode()
            self.manifest['turns'].append({'turn_id':name,'role':role,
                'source':{'name':'synthetic_'+name+'.m4a','sha256':hashlib.sha256(source).hexdigest(),
                          'file_bytes':len(source)},'wav':str(path),'audio':audio.info})
        self.manifest_path = self.root/'audio.json'
        manifest_sha = dump(self.manifest_path,self.manifest)
        self.binding_path = self.root/'deployment.json'
        binding_sha = dump(self.binding_path,{'role':'sophon-deployment',
            'realtime_ws_url':url if protocol=='s1' else 'ws://127.0.0.1:12345/v1/realtime',
            'live_ws_url':url if protocol=='s2' else 'ws://127.0.0.1:12345/v1/live/sessions'})
        self.config = mt.Config(protocol,url,str(self.root),str(self.manifest_path),manifest_sha,
            str(self.binding_path),binding_sha,session_s=5,first_wait_s=.3,tail_s=.1,post_wait_s=.5)

    def repin(self):
        self.config = replace(self.config,audio_manifest_sha256=dump(self.manifest_path,self.manifest))
        return self.config


def s1_input(coord, text, index):
    state = coord.current
    coord.observe(ev('input_audio_buffer.speech_started',item_id='user'+str(index),
                     audio_start_ms=state.input_start*1000//24000))
    coord.observe(ev('input_audio_buffer.speech_stopped',item_id='user'+str(index),
                     audio_end_ms=state.input_end*1000//24000))
    coord.observe(ev('conversation.item.input_audio_transcription.completed',item_id='user'+str(index),
                     content_index=0,transcript=text))


def response(coord, rid, done=True):
    coord.observe(ev('response.created',response={'id':rid,'metadata':None}))
    coord.observe(ev('response.output_audio_transcript.delta',response_id=rid,delta='synthetic answer'))
    if done: coord.observe(ev('response.done',response={'id':rid,'status':'completed'}))


def call(rid='r2', **changes):
    values = dict(response_id=rid,call_id='call2',item_id='function2',name='mario_request',
                  arguments='{"task":"synthetic model task"}')
    values.update(changes)
    return ev('response.function_call_arguments.done',**values)


class WireSources:
    """Versioned synthetic public evidence, independent of producer code."""
    def __init__(self, sid='session1'):
        self.sid, self.seq = sid, 0
        self.clock = {'input_domain':sid+':accepted_pcm','input_rate':24000,
                      'asr_domain':sid+':asr_16k','asr_rate':16000,'unit':'sample','origin':0}

    def envelope(self):
        self.seq += 1
        return dict(version=mt.QUERY_VERSION,session_id=self.sid,clock=self.clock,
                    event_seq=self.seq,emitted_ns=100+self.seq)

    def source(self, epoch, lo, hi, frame_lo, frame_hi, text):
        a,b = lo*2//3,hi*2//3
        source = dict(source_id=self.sid+':src:'+str(epoch),input_epoch=epoch,revision=1,
                      input_range=[lo,hi],frame_range=[frame_lo,frame_hi],asr_range=[a,b],
                      idle_samples=0,rounding_error_num=0,accepted_ns=10+epoch,
                      recognized_range=[a,b],voiced_range=[a,b] if text else [a,a])
        result = dict(source=source,status='complete' if text else 'empty',piece_count=1 if text else 0,
                      text_sha256=mt.digest(text))
        events = []
        if text:
            q = dict(self.envelope(),source=source,piece_index=0,piece_count=1,text_sha256=mt.digest(text))
            events.append(ev('session.input_transcript.delta',event_id='p'+str(self.seq),delta=text,
                             start_ms=a*1000//16000,end_ms=(b*1000+15999)//16000,query_evidence=q))
        events.append(ev('session.input_transcript.completed',event_id='c'+str(self.seq+1),
                         query_evidence=dict(self.envelope(),**result)))
        return events,result

    def delegation(self, refs, text, did='delegation2'):
        last = refs[-1]['source']
        q = dict(self.envelope(),delegation_id=did,authority='asr-only; not semantic-commit',
                 status='complete-through-input-horizon',sources=refs,
                 input_horizon={'input_samples':last['input_range'][1],
                                'input_frames':last['frame_range'][1],'asr_samples':last['asr_range'][1]},
                 query={'text':text,'sha256':mt.digest(text)})
        return ev('session.delegation.created',event_id='d'+str(self.seq),offset_ms=300,
                  delegation={'id':did,'type':'delegation','target':'client',
                              'task':'synthetic model task','query_evidence':q})


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sophon-multiturn-synthetic-')
        self.addCleanup(self.tmp.cleanup)
        self.packet = SyntheticPacket(self.tmp.name)

    def test_exact_manifest_and_pcm_are_admitted_without_nonsensitive_flag(self):
        turns = self.packet.config.load_audio()
        self.assertEqual([t.turn_id for t in turns],['hello','get_car'])
        self.assertEqual(turns[0].audio.info['samples'],2400)
        self.assertNotEqual(turns[0].audio.pcm,turns[1].audio.pcm)
        self.assertNotIn('nonsensitive_test',asdict(self.packet.config))

    def test_config_unknown_fields_limits_and_binding(self):
        packet = self.packet
        path = packet.root/'config.json'
        for changes in ({'unknown':True},{'nonsensitive_test':True},{'tail_s':10.1},
                        {'tail_s':.01},{'first_wait_s':31},{'session_s':121},
                        {'post_wait_s':41},{'session_s':True},{'protocol':'s3'},
                        {'audio_manifest_sha256':'0'*64},{'deployment_binding_sha256':'0'*64}):
            with self.subTest(changes=tuple(changes)):
                obj = dict(asdict(packet.config),**changes); dump(path,obj)
                with self.assertRaises(mt.Error): mt.Config.from_file(path).load_audio()
        bad = replace(packet.config,ws_url='ws://127.0.0.1:12346/v1/realtime')
        with self.assertRaisesRegex(mt.Error,'binding-mismatch'): bad.validate()

    def test_loopback_literal_only_no_credentials_redirects_or_tls(self):
        for url in ('ws://localhost:123/v1/realtime','wss://127.0.0.1:123/v1/realtime',
                    'ws://127.0.0.1/v1/realtime','ws://127.0.0.1:0/v1/realtime',
                    'ws://user@127.0.0.1:123/v1/realtime','ws://127.0.0.1:123/v1/realtime?q=x',
                    'ws://127.0.0.1:123/v1/live/sessions','ws://192.0.2.1:123/v1/realtime',
                    'ws://127.0.0.1:123/v1/realtime?','ws://127.0.0.1:123/v1/realtime#'):
            with self.subTest(url=url),self.assertRaises(mt.Error): mt.endpoint(url,'s1')
        self.assertEqual(mt.endpoint('ws://[::1]:123/v1/live/sessions','s2'),'ws://[::1]:123/v1/live/sessions')

    def test_manifest_wrong_shape_hash_provenance_and_audio_types(self):
        original = copy.deepcopy(self.packet.manifest)
        mutations = [lambda m:m.update(extra=True),lambda m:m.update(origin='synthetic'),
            lambda m:m['turns'].reverse(),lambda m:m['turns'].append(m['turns'][0]),
            lambda m:m['turns'][0]['source'].update(name='../escape'),
            lambda m:m['turns'][0]['source'].update(file_bytes=True),
            lambda m:m['turns'][0]['audio'].update(channels=True),
            lambda m:m['turns'][0]['audio'].update(pcm_sha256='0'*64),
            lambda m:m['turns'][0]['audio'].update(extra=1),
            lambda m:m['turns'][0].update(wav=str(self.packet.root.parent/'escape.wav'))]
        for mutate in mutations:
            self.packet.manifest = copy.deepcopy(original); mutate(self.packet.manifest)
            with self.assertRaises(mt.Error): self.packet.repin().load_audio()
        self.packet.manifest = original
        self.packet.repin()
        self.packet.manifest_path.write_text('{}',encoding='utf-8')
        with self.assertRaisesRegex(mt.Error,'hash-mismatch'): self.packet.config.load_audio()

    def test_bounded_json_duplicate_keys_and_corrupt_wav(self):
        for raw in ('{"schema":1,"schema":2}', '{"n":NaN}', ' '*65537, '[]'):
            self.packet.manifest_path.write_text(raw,encoding='utf-8')
            with self.assertRaises(mt.Error): mt.read_json(self.packet.manifest_path)
        path = self.packet.root/'hello.wav'; path.write_bytes(b'not WAV')
        self.packet.repin()
        with self.assertRaises(mt.Error): self.packet.config.load_audio()

    def test_symlink_or_junction_escape_is_rejected(self):
        link = self.packet.root/'linked'
        if os.name == 'nt':
            # An actual directory junction needs no Windows symlink privilege.
            command = ['cmd.exe','/d','/c','mklink','/J',str(link),str(self.packet.root.parent)]
            result = subprocess.run(command,capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0)
            self.addCleanup(lambda: os.rmdir(link))
        else:
            link.symlink_to(self.packet.root.parent,target_is_directory=True)
            self.addCleanup(link.unlink)
        with self.assertRaises(mt.Error): mt.private_path(str(link/'outside.wav'),self.packet.root)

    def test_reports_are_new_contained_metadata_files(self):
        path = self.packet.root/'report.json'
        mt.write_report(path,{'schema':mt.SCHEMA},str(self.packet.root))
        with self.assertRaises(FileExistsError): mt.write_report(path,{},str(self.packet.root))
        with self.assertRaises(mt.Error): mt.write_report(self.packet.root.parent/'escape.json',{},str(self.packet.root))

    def test_help_default_and_offline_validation_do_not_connect(self):
        with patch.object(mt,'connect_upstream',side_effect=AssertionError('network forbidden')):
            with patch('sys.stdout',new_callable=io.StringIO): self.assertEqual(mt.main([]),0)
            with patch('sys.stdout',new_callable=io.StringIO),self.assertRaises(SystemExit) as ctx:
                mt.main(['--help'])
            self.assertEqual(ctx.exception.code,0)
            path = self.packet.root/'config.json'; dump(path,asdict(self.packet.config))
            with patch('sys.stdout',new_callable=io.StringIO):
                self.assertEqual(mt.main(['--config',str(path)]),0)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sophon-multiturn-ledger-')
        self.addCleanup(self.tmp.cleanup)
        self.packet = SyntheticPacket(self.tmp.name)
        self.turns = self.packet.config.load_audio()

    def s1_second(self):
        c = mt.Conversation('s1','session1',self.turns,.1)
        first = c.begin_turn(); first.sent = True
        s1_input(c,'synthetic greeting',1); response(c,'r1')
        self.assertTrue(c.first_boundary()); self.assertEqual(c.mock.application_count,0)
        second = c.begin_turn(); second.sent = True
        s1_input(c,'synthetic vehicle query',2)
        c.observe(ev('response.created',response={'id':'r2','metadata':None}))
        return c

    def s2_second(self):
        c = mt.Conversation('s2','session1',self.turns,.1); wire = WireSources()
        c.begin_turn().sent = True
        events,greeting = wire.source(1,0,2400,0,1,'synthetic greeting')
        for event in events: c.observe(event)
        self.assertFalse(c.first_boundary())  # No claim of a usable runtime boundary.
        c.begin_turn().sent = True  # Explicit ledger-only input, not runtime progression.
        events,query = wire.source(2,4800,7200,2,3,'synthetic vehicle query')
        for event in events: c.observe(event)
        return c,wire,greeting,query

    def test_s1_second_actual_call_owner_separate_original_task_and_skill_args(self):
        c = self.s1_second(); event = call()
        self.assertEqual(c.observe(event),'admitted-current-input-mock-only')
        self.assertEqual(c.job.admission.original_input,'synthetic vehicle query')
        self.assertEqual(c.job.admission.model_task,'synthetic model task')
        self.assertEqual(c.job.admission.source_ids,('user2',))
        receipt = c.mock.execute(c.job.admission)
        output,create = mt.terminal_events(c,receipt)
        self.assertEqual(output['item']['call_id'],'call2')
        public = json.loads(output['item']['output'])
        self.assertEqual(public['response'],receipt.terminal_response)
        self.assertEqual(public['actions'],[])
        self.assertEqual(create,ev('response.create',response={'metadata':c.marker}))
        self.assertEqual(c.observe(event),'duplicate-operation')
        self.assertIs(c.mock.execute(c.job.admission),receipt)
        self.assertNotIn('synthetic vehicle query',json.dumps(c.metadata()))

    def test_s2_route_uses_same_mock_and_exact_original_delegation_commentary_ack(self):
        c,wire,_,query = self.s2_second()
        delegation = wire.delegation([query],'synthetic vehicle query')
        self.assertEqual(c.observe(delegation),'admitted-current-input-mock-only')
        receipt = c.mock.execute(c.job.admission)
        terminal, = mt.terminal_events(c,receipt)
        self.assertEqual(terminal['type'],'session.commentary.append')
        self.assertEqual(terminal['delegation_id'],'delegation2')
        self.assertEqual(terminal['content'],receipt.terminal_response)
        self.assertEqual(c.observe(delegation),'duplicate-operation')
        self.assertEqual(c.observe(ev('session.commentary.appended',event_id='ack1',client_event_id='wrong')),
                         'unmatched-commentary-ack')
        self.assertFalse(c.ack)
        self.assertEqual(c.observe(ev('session.commentary.appended',event_id='ack2',
                         client_event_id=terminal['event_id'])), 'exact-commentary-ack')
        self.assertTrue(c.ack)
        self.assertEqual(c.observe(ev('session.output_transcript.delta',delta='synthetic later text')),
                         'unjoined-public-transcript-not-finality')
        self.assertFalse(c.answer_observed)
        self.assertEqual(c.mock.application_count,1)

    def test_greeting_never_admits_even_if_peer_calls(self):
        c = mt.Conversation('s1','session1',self.turns,.1); c.begin_turn().sent = True
        s1_input(c,'synthetic greeting',1)
        c.observe(ev('response.created',response={'id':'r1'}))
        with self.assertRaises(mt.Error): c.observe(call('r1'))
        self.assertEqual(c.mock.application_count,0)

    def test_s2_snapshot_cannot_include_greeting_or_omit_completed_query(self):
        for kind in ('greeting','wrong_query','wrong_session','revision'):
            c,wire,greeting,query = self.s2_second()
            refs = [greeting,query] if kind=='greeting' else [query]
            event = wire.delegation(refs,'synthetic vehicle query')
            q = event['delegation']['query_evidence']
            if kind=='wrong_query': q['query']['text']='greeting'
            if kind=='wrong_session': q['session_id']='session2'
            if kind=='revision': q['sources'][0]['source']['revision']=2
            with self.subTest(kind=kind),self.assertRaises(mt.Error): c.observe(event)
            self.assertEqual(c.mock.application_count,0)

    def test_stale_completion_wrong_turn_or_conflicting_call_fences_without_rollback(self):
        for bad in (call(arguments='{"task":"changed"}'),call(call_id='another'),
                    ev('conversation.item.input_audio_transcription.completed',item_id='user1',
                       content_index=0,transcript='late greeting'),
                    ev('response.output_audio_transcript.delta',response_id='r1',delta='late'),
                    ev('session.cancelled',session_id='wrong')):
            c = self.s1_second(); c.observe(call()); job=c.job
            receipt=c.mock.execute(job.admission)
            with self.assertRaises(mt.Error): c.observe(bad)
            self.assertFalse(c.valid(job))
            self.assertIs(c.mock.receipt,receipt)
            with self.assertRaises(mt.Error): mt.terminal_events(c,receipt)

    def test_empty_tail_only_after_owned_media_and_late_source_fences(self):
        c,wire,_,query = self.s2_second(); c.observe(wire.delegation([query],'synthetic vehicle query'))
        events,_ = wire.source(3,7200,9600,3,4,'')
        self.assertEqual(c.observe(events[0]),'validated-empty-zero-tail')
        self.assertTrue(c.valid(c.job))
        late,_ = wire.source(4,0,2400,0,1,'late greeting')
        with self.assertRaises(mt.Error): c.observe(late[0])
        self.assertFalse(c.valid(c.job))

    def test_empty_asr_over_user_media_is_not_silence_and_ranges_cannot_cross_inputs(self):
        for lo,hi,fl,fh in ((0,2400,0,1),(0,7200,0,3),(9600,12000,4,5)):
            c=mt.Conversation('s2','session1',self.turns,.1); c.begin_turn().sent=True
            events,_=WireSources().source(1,lo,hi,fl,fh,'')
            with self.assertRaises(mt.Error): c.observe(events[0])
            self.assertIsNone(c.job)

    def test_duplicate_call_after_response_done_reuses_the_same_operation_receipt(self):
        c=self.s1_second(); c.observe(call()); receipt=c.mock.execute(c.job.admission)
        c.observe(ev('response.done',response={'id':'r2','status':'completed'}))
        self.assertEqual(c.observe(call()),'duplicate-operation')
        self.assertIs(c.mock.execute(c.job.admission),receipt)
        self.assertEqual(c.mock.application_count,1)

    def test_s2_source_cannot_claim_unsent_future_pcm(self):
        c=mt.Conversation('s2','session1',self.turns,.1); c.begin_turn()
        events,_=WireSources().source(1,0,2400,0,1,'synthetic future')
        with self.assertRaises(mt.Error): c.observe(events[0])
        self.assertIsNone(c.job)

    def test_s1_requires_asr_response_completion_not_silence_or_audio_only(self):
        c=mt.Conversation('s1','session1',self.turns,.1); c.begin_turn().sent=True
        s1_input(c,'synthetic greeting',1)
        self.assertFalse(c.first_boundary())
        response(c,'r1',done=False)
        self.assertFalse(c.first_boundary())
        c.observe(ev('response.done',response={'id':'r1','status':'completed'}))
        self.assertTrue(c.first_boundary())


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='sophon-multiturn-sockets-')
        self.addCleanup(self.tmp.cleanup)
        self.servers=[]
        self.peer_tasks=[]
        self.received=[]
        self.connections=0
        self.peer_errors=[]

    async def asyncTearDown(self):
        for server in self.servers: server.close()
        for server in self.servers: await server.wait_closed()
        for task in self.peer_tasks:
            if not task.done(): task.cancel()
        if self.peer_tasks: await asyncio.gather(*self.peer_tasks,return_exceptions=True)
        pending=[t.get_name() for t in asyncio.all_tasks() if t is not asyncio.current_task()
                 and not t.done() and t.get_name().startswith('multiturn-')]
        self.assertEqual(pending,[])
        self.assertEqual(self.peer_errors,[])

    async def serve(self,peer,protocol='s1',samples=(2400,2400)):
        from websockets.asyncio.server import serve
        async def handler(ws):
            self.connections+=1; self.peer_tasks.append(asyncio.current_task())
            try: await peer(ws)
            except asyncio.CancelledError: raise
            except Exception as exc: self.peer_errors.append(type(exc).__name__)
        server=await serve(handler,'127.0.0.1',0,max_size=1024*1024)
        self.servers.append(server)
        port=server.sockets[0].getsockname()[1]
        path='/v1/realtime' if protocol=='s1' else '/v1/live/sessions'
        packet=SyntheticPacket(self.tmp.name,'ws://127.0.0.1:'+str(port)+path,protocol,samples)
        return packet.config

    async def send(self,ws,event): await ws.send(json.dumps(event))

    async def recv(self,ws):
        event=json.loads(await ws.recv()); self.received.append(event); return event

    async def s1_handshake(self,ws):
        await self.send(ws,ev('session.created',session={'id':'session1'}))
        update=await self.recv(ws)
        self.assertEqual(update['type'],'session.update')
        self.assertEqual(update['session']['tools'][0]['name'],'mario_request')
        await self.send(ws,ev('session.updated',session=dict(update['session'],id='session1')))

    async def input_events(self,ws,index):
        # One synthetic100ms input followed by one100ms zero tail, separately.
        first,tail=await self.recv(ws),await self.recv(ws)
        self.assertEqual(first['type'],'input_audio_buffer.append')
        self.assertEqual(base64.b64decode(first['audio']),bytes((index,0))*2400)
        self.assertEqual(base64.b64decode(tail['audio']),bytes(4800))
        start=(index-1)*200
        for event in (ev('input_audio_buffer.speech_started',item_id='user'+str(index),audio_start_ms=start),
                      ev('input_audio_buffer.speech_stopped',item_id='user'+str(index),audio_end_ms=start+100),
                      ev('conversation.item.input_audio_transcription.completed',item_id='user'+str(index),
                         content_index=0,transcript='synthetic greeting' if index==1 else 'synthetic vehicle query')):
            await self.send(ws,event)

    async def s1_peer(self,ws,mode='normal'):
        await self.s1_handshake(ws)
        await self.input_events(ws,1)
        await self.send(ws,ev('response.created',response={'id':'r1','metadata':None}))
        await self.send(ws,ev('response.output_audio_transcript.delta',response_id='r1',delta='synthetic hello'))
        if mode=='no_greeting_done':
            await ws.wait_closed(); return
        await self.send(ws,ev('response.done',response={'id':'r1','status':'completed'}))
        await self.input_events(ws,2)
        await self.send(ws,ev('response.created',response={'id':'r2','metadata':None}))
        if mode=='disconnect': await ws.close(); return
        await self.send(ws,call())
        await self.send(ws,call())  # Exact duplicate, not an extra operation.
        if mode=='cancel':
            await self.send(ws,ev('response.cancelled',response_id='r2'))
            await ws.wait_closed(); return
        output=await self.recv(ws); create=await self.recv(ws)
        self.assertEqual(output['type'],'conversation.item.create')
        self.assertEqual(output['item']['call_id'],'call2')
        self.assertEqual(json.loads(output['item']['output'])['actions'],[])
        self.assertEqual(create['type'],'response.create')
        await self.send(ws,ev('response.created',response={'id':'r3','metadata':create['response']['metadata']}))
        if mode!='no_answer':
            await self.send(ws,ev('response.output_audio_transcript.delta',response_id='r3',delta='MOCK synthetic answer'))
            await self.send(ws,ev('response.output_audio.delta',response_id='r3',delta=base64.b64encode(bytes(48)).decode()))
        await self.send(ws,ev('response.done',response={'id':'r3','status':'completed'}))
        await ws.wait_closed()

    async def test_s1_two_inputs_one_real_socket_one_mock_jump_one_terminal_and_answer(self):
        config=await self.serve(self.s1_peer)
        observations=[]
        result=await mt.run(config.prepare(),event_observer=lambda stage,data:observations.append((stage,data)))
        self.assertEqual(result['status'],'observed-mock-roundtrip',result['error'])
        self.assertEqual(result['connections'],1); self.assertEqual(self.connections,1)
        self.assertEqual([t['turn_id'] for t in result['turns']],['hello','get_car'])
        self.assertEqual(result['mock_receipt']['application_count'],1)
        self.assertEqual([t['mock_applications'] for t in result['turns']],[0,1])
        self.assertEqual(result['result_owner']['public_id_sha256'],mt.digest('call2'))
        self.assertIsNone(result['result_owner']['native_identity'])
        self.assertEqual(result['terminal_results_sent'],1)
        self.assertEqual(result['duplicate_operations'],1)
        self.assertTrue(result['after_result_answer_observed'])
        self.assertTrue(result['after_result_response_completed'])
        self.assertEqual(result['output_audio_bytes'],48)
        self.assertEqual(result['cleanup_pending'],0)
        self.assertTrue(result['socket_closed'])
        self.assertFalse(result['playback_verified'])
        self.assertEqual(observations[-1][0],'closed')
        self.assertEqual(observations[-1][1]['terminal_results_sent'],1)
        self.assertNotIn('synthetic vehicle query',json.dumps(result))

    async def test_partial_final_audio_frames_remain_exact_separate_inputs(self):
        async def peer(ws):
            await self.s1_handshake(ws)
            for index,count in enumerate((2417,4807),1):
                wanted=bytes((index,0))*count
                chunks=[wanted[i:i+4800] for i in range(0,len(wanted),4800)]+[bytes(4800)]
                for chunk in chunks:
                    incoming=await self.recv(ws)
                    self.assertEqual(incoming['type'],'input_audio_buffer.append')
                    self.assertEqual(base64.b64decode(incoming['audio']),chunk)
                start,end=(0,100) if index==1 else (201,400)
                for event in (ev('input_audio_buffer.speech_started',item_id='user'+str(index),audio_start_ms=start),
                              ev('input_audio_buffer.speech_stopped',item_id='user'+str(index),audio_end_ms=end),
                              ev('conversation.item.input_audio_transcription.completed',item_id='user'+str(index),
                                 content_index=0,transcript='independent synthetic turn '+str(index)),
                              ev('response.created',response={'id':'r'+str(index)})):
                    await self.send(ws,event)
                if index==1:
                    await self.send(ws,ev('response.output_audio_transcript.delta',response_id='r1',delta='synthetic hello'))
                    await self.send(ws,ev('response.done',response={'id':'r1','status':'completed'}))
                else:
                    await self.send(ws,call())
            output=await self.recv(ws); create=await self.recv(ws)
            self.assertEqual(output['item']['call_id'],'call2')
            for event in (ev('response.created',response={'id':'r3','metadata':create['response']['metadata']}),
                          ev('response.output_audio_transcript.delta',response_id='r3',delta='MOCK synthetic answer'),
                          ev('response.done',response={'id':'r3','status':'completed'})):
                await self.send(ws,event)
            await ws.wait_closed()
        config=await self.serve(peer,samples=(2417,4807))
        result=await mt.run(config.prepare())
        self.assertEqual(result['status'],'observed-mock-roundtrip',result['error'])
        self.assertEqual(result['input_sent_bytes'],14448)
        self.assertEqual(result['tail_sent_bytes'],9600)
        self.assertEqual([t['input_range'] for t in result['turns']],[[0,2417],[4817,9624]])
        self.assertEqual([t['frame_range'] for t in result['turns']],[[0,3],[3,7]])
        self.assertEqual(result['cleanup_pending'],0)

    async def test_business_receipt_and_speech_outcome_are_independent(self):
        config=await self.serve(lambda ws:self.s1_peer(ws,'no_answer'))
        result=await mt.run(config.prepare())
        self.assertEqual(result['status'],'no-after-result-answer')
        self.assertEqual(result['business_outcome'],'mock-applied')
        self.assertEqual(result['speech_outcome'],'not-verified')
        self.assertEqual(result['mock_receipt']['after_revision'],1)

    async def test_missing_first_response_done_does_not_send_second_on_silence(self):
        config=await self.serve(lambda ws:self.s1_peer(ws,'no_greeting_done'))
        result=await mt.run(config.prepare())
        self.assertEqual(result['error'],'turn-observation-deadline')
        self.assertEqual(len(result['turns']),1)
        self.assertIsNone(result['mock_receipt'])
        self.assertEqual(result['cleanup_pending'],0)

    async def test_disconnect_and_native_cancellation_drain_owned_tasks(self):
        for mode in ('disconnect','cancel'):
            config=await self.serve(lambda ws,mode=mode:self.s1_peer(ws,mode))
            result=await mt.run(config.prepare())
            self.assertEqual(result['status'],'failed')
            self.assertIsNone(result['mock_receipt'])
            self.assertEqual(result['terminal_results_sent'],0)
            self.assertEqual(result['cleanup_pending'],0)

    async def test_external_cancellation_propagates_after_socket_closes(self):
        ready=asyncio.Event(); closed=asyncio.Event()
        async def peer(ws):
            await self.s1_handshake(ws)
            await ws.wait_closed(); closed.set()
        config=await self.serve(peer)
        task=asyncio.create_task(mt.run(config.prepare(),event_observer=lambda stage,data:ready.set() if stage=='ready' else None))
        await asyncio.wait_for(ready.wait(),2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        await asyncio.wait_for(closed.wait(),2)

    async def test_applied_receipt_survives_cancellation_before_terminal_delivery(self):
        closed=[]
        async def peer(ws):
            await self.s1_handshake(ws)
            await self.input_events(ws,1)
            for e in (ev('response.created',response={'id':'r1'}),
                      ev('response.output_audio_transcript.delta',response_id='r1',delta='synthetic hello'),
                      ev('response.done',response={'id':'r1','status':'completed'})):
                await self.send(ws,e)
            await self.input_events(ws,2)
            await self.send(ws,ev('response.created',response={'id':'r2'}))
            await self.send(ws,call())
            await ws.wait_closed()
        def observer(stage,data):
            if stage=='mock-applied': asyncio.current_task().cancel()
            if stage=='closed': closed.append(data)
        config=await self.serve(peer)
        report=Path(self.tmp.name)/'cancelled-receipt.json'
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.to_thread(mt.execute,config,report,event_observer=observer)
        self.assertEqual(len(closed),1)
        self.assertEqual(closed[0]['status'],'failed')
        self.assertEqual(closed[0]['error'],'cancelled')
        self.assertEqual(closed[0]['cleanup_pending'],0)
        self.assertEqual(closed[0]['business_outcome'],'mock-applied')
        self.assertEqual(closed[0]['terminal_results_sent'],0)
        self.assertTrue(mt.sha(closed[0]['receipt_id']))
        saved=json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(saved['mock_receipt']['receipt_id'],closed[0]['receipt_id'])
        self.assertEqual(saved['mock_receipt']['after_revision'],1)
        self.assertEqual(saved['terminal_results_sent'],0)
        self.assertEqual(saved['cleanup_pending'],0)

    async def test_s2_actual_public_shape_reports_gap_without_inventing_second_turn(self):
        async def peer(ws):
            start=await self.recv(ws)
            self.assertEqual(start['type'],'session.start')
            self.assertEqual(start['session']['query_evidence'],'query_evidence_v1')
            self.assertEqual(start['session']['delegation'],{'type':'client'})
            await self.send(ws,ev('session.started',session=dict(start['session'],id='session1',
                                object='live.session',status='active')))
            for _ in range(2): self.assertEqual((await self.recv(ws))['type'],'session.input_audio.append')
            wire=WireSources(); events,_=wire.source(1,0,2400,0,1,'synthetic greeting')
            for event in events: await self.send(ws,event)
            await self.send(ws,ev('session.output_transcript.delta',event_id='answer1',
                                 delta='synthetic greeting answer',start_ms=100,end_ms=200))
            await ws.wait_closed()
        config=await self.serve(peer,'s2')
        result=await mt.run(config.prepare())
        self.assertEqual(result['status'],'supported-gap',result['error'])
        self.assertEqual(result['error'],'s2-required-internal-witness-unavailable')
        self.assertEqual(result['connections'],0)
        self.assertEqual(len(result['turns']),0)
        self.assertEqual(result['terminal_results_sent'],0)
        self.assertIsNone(result['mock_receipt'])
        self.assertEqual(result['cleanup_pending'],0)
        self.assertFalse(result['after_result_answer_observed'])


class ProducerGapTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_s2_text_release_omits_internal_response_and_source_identity(self):
        from types import SimpleNamespace
        from live.sophon_live.gateway import LiveSession
        class MemoryWS:
            def __init__(self): self.events=[]; self.closed=False
            async def send(self,raw): self.events.append(json.loads(raw))
            async def close(self): self.closed=True
        ws=MemoryWS()
        session=LiveSession(ws,SimpleNamespace(),lambda _: 'unused',asyncio.Lock())
        session.query_evidence=mt.QUERY_VERSION
        completed=asyncio.get_running_loop().create_future(); completed.set_result(None)
        session.resp['actual_internal_rid']={'text':'synthetic response','released':0,
            'audio_s':0.1,'played_s':0.1,'start_ms':0,'done':True,'asr':completed,
            '_native_rid':'actual_native_fixture_id'}
        try:
            await session._release_text()
            await session._release_text()
            self.assertEqual([e['delta'] for e in ws.events],['synthetic ','response'])
            for event in ws.events:
                self.assertEqual(event['type'],'session.output_transcript.delta')
                self.assertEqual(set(event),{'type','delta','start_ms','end_ms','event_id'})
                self.assertEqual((event['start_ms'],event['end_ms']),(0,100))
                self.assertTrue(mt.token(event['event_id']))
                self.assertNotIn('query_evidence',event)
            self.assertFalse(session.resp)
        finally:
            await session.close('synthetic-offline-complete')
            self.assertFalse(session._owned)
            self.assertTrue(ws.closed)

    async def test_s2_cli_preflight_spends_no_connection(self):
        with tempfile.TemporaryDirectory(prefix='sophon-multiturn-preflight-') as root:
            packet=SyntheticPacket(root,'ws://127.0.0.1:12345/v1/live/sessions','s2')
            path=packet.root/'config.json'; dump(path,asdict(packet.config))
            report=packet.root/'preflight.json'
            with patch.object(mt.platform,'system',return_value='Linux'),                  patch.object(mt,'connect_upstream',side_effect=AssertionError('network forbidden')),                  patch('sys.stdout',new_callable=io.StringIO):
                self.assertEqual(await asyncio.to_thread(mt.main,['--config',str(path),'--run','--report',str(report)]),2)
            outcome=json.loads(report.read_text(encoding='utf-8'))
            self.assertEqual(outcome['status'],'supported-gap')
            self.assertEqual(outcome['connections'],0)
            self.assertEqual(outcome['cleanup_pending'],0)


if __name__ == '__main__': unittest.main()
