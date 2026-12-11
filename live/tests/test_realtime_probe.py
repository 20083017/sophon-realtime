"""Offline S1 probe contracts; no model, ASR process or external business calls."""
import asyncio
import base64
import importlib.util
import json
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'realtime_probe.py'
spec = importlib.util.spec_from_file_location('sophon_realtime_probe_test', SOURCE)
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)
URL = 'wss://example.invalid/v1/realtime'


def event(kind, **kwargs):
    return dict(type=kind, **kwargs)


def start(rec, item='user1'):
    rec.observe(event('input_audio_buffer.speech_started', item_id=item))


def stop(rec, item='user1'):
    rec.observe(event('input_audio_buffer.speech_stopped', item_id=item))


def transcript(rec, item='user1', text='原始用户问题'):
    rec.observe(event('conversation.item.input_audio_transcription.completed',
                      item_id=item, content_index=0, transcript=text))


def call(rec, cid='call1', **kwargs):
    data = dict(response_id='resp1', item_id='function1', call_id=cid,
                name='mario_request', arguments=json.dumps({'task': 'different native task'}))
    data.update(kwargs)
    rec.observe(event('response.function_call_arguments.done', **data))


class Evidence(unittest.TestCase):
    def test_completed_asr_original_separate_from_proposal(self):
        rec = probe.Recorder(); start(rec); stop(rec); transcript(rec); call(rec)
        outputs = rec.ready_outputs()
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0]['item']['call_id'], 'call1')
        self.assertIn('fixture', outputs[0]['item']['output'])
        summary = rec.summary()
        self.assertEqual(summary['queries'][0]['item_id'], 'user1')
        self.assertEqual(summary['queries'][0]['text_sha256'], probe.digest('原始用户问题'))
        self.assertNotEqual(summary['calls'][0]['arguments_sha256'], summary['queries'][0]['text_sha256'])
        self.assertEqual(summary['calls'][0]['function_item_id'], 'function1')
        self.assertEqual(summary['business_admission'], 'NOT_PROVEN')
        self.assertNotIn('原始用户问题', json.dumps(summary, ensure_ascii=False))

    def test_late_asr_waits_without_task_fallback(self):
        rec = probe.Recorder(); start(rec); stop(rec); call(rec)
        self.assertEqual(rec.ready_outputs(), [])
        transcript(rec)
        self.assertEqual(len(rec.ready_outputs()), 1)

    def test_asr_final_not_semantic_commit(self):
        rec = probe.Recorder(); start(rec); transcript(rec); call(rec)
        self.assertEqual(rec.ready_outputs(), [])
        stop(rec)
        self.assertEqual(len(rec.ready_outputs()), 1)
        self.assertEqual(rec.summary()['semantic_commit'], 'NOT_PROVEN')

    def test_unknown_asr_owner_rejected(self):
        rec = probe.Recorder(); start(rec)
        with self.assertRaises(probe.ProbeError): transcript(rec, item='other')

    def test_function_item_is_never_user_item(self):
        rec = probe.Recorder(); start(rec); stop(rec); transcript(rec)
        with self.assertRaises(probe.ProbeError): call(rec, item_id='user1')

    def test_empty_transcript_never_substitutes_task(self):
        rec = probe.Recorder(); start(rec); stop(rec); transcript(rec, text=''); call(rec)
        self.assertEqual(rec.ready_outputs(), [])

    def test_duplicate_call_returns_stored_outcome_once(self):
        rec = probe.Recorder(); start(rec); stop(rec); transcript(rec); call(rec); call(rec)
        self.assertEqual(len(rec.ready_outputs()), 1)
        call(rec)
        self.assertEqual(rec.ready_outputs(), [])
        self.assertEqual(len(rec.summary()['calls']), 1)

    def test_changed_duplicate_call_fails_closed(self):
        rec = probe.Recorder(); start(rec); call(rec)
        with self.assertRaises(probe.ProbeError): call(rec, arguments='{"task":"changed"}')

    def test_changed_completed_transcript_fails_closed(self):
        rec = probe.Recorder(); start(rec); transcript(rec)
        with self.assertRaises(probe.ProbeError): transcript(rec, text='revision')

    def test_second_user_invalidates_all_candidate_binding(self):
        rec = probe.Recorder(); start(rec); stop(rec); transcript(rec); call(rec); start(rec, 'user2')
        self.assertEqual(rec.ready_outputs(), [])
        self.assertEqual(rec.summary()['turn_binding'], 'AMBIGUOUS')

    def test_unknown_tool_or_malformed_arguments_denied(self):
        for kwargs in ({'name':'booking'}, {'arguments':'{"task":"x","write":true}'},
                       {'arguments':'{"task":1}'}, {'arguments':'{"task":"x","task":"y"}'},
                       {'arguments':'[]'}, {'arguments':'{"task":""}'}):
            with self.subTest(kwargs=kwargs):
                rec=probe.Recorder(); start(rec)
                with self.assertRaises(probe.ProbeError): call(rec, **kwargs)

    def test_event_bounds_and_binary_input(self):
        rec=probe.Recorder(max_events=1); rec.observe(event('unknown'))
        with self.assertRaises(probe.ProbeError): rec.observe(event('unknown'))
        with self.assertRaises(probe.ProbeError): probe.decode_event(b'{}')
        with self.assertRaises(probe.ProbeError): probe.decode_event('{"type":"x","type":"y"}')
        with self.assertRaises(probe.ProbeError): probe.decode_event('[]')

    def test_audio_bytes_verified_and_bounded(self):
        rec=probe.Recorder(max_output=2)
        rec.observe(event('response.output_audio.delta', delta=base64.b64encode(b'\x01\x00').decode()))
        self.assertEqual(rec.summary()['output_audio_bytes'], 2)
        with self.assertRaises(probe.ProbeError): rec.observe(event('response.output_audio.delta', delta='AA=='))
        with self.assertRaises(probe.ProbeError): probe.Recorder().observe(event('response.output_audio.delta', delta='!'))

    def test_ack_configuration_is_not_assumed(self):
        rec=probe.Recorder()
        requested=probe.session_update('P1')['session']; rec.set_requested(requested)
        rec.observe(event('session.updated',session=dict(requested,instructions='not accepted')))
        self.assertFalse(rec.summary()['config']['requested_equals_acknowledged'])
        self.assertEqual(rec.summary()['config']['backoffice'], 'UNKNOWN')
        self.assertEqual(rec.summary()['exact_speech_ownership'], 'NOT_PROVEN')

    def test_server_nested_defaults_preserved_in_ack(self):
        import copy
        rec=probe.Recorder(); requested=probe.session_update('P1')['session']
        accepted=copy.deepcopy(requested)
        accepted['audio']['input']['turn_detection']={'type':'server_vad'}
        accepted['id']='server-session'
        rec.set_requested(requested); rec.observe(event('session.updated',session=accepted))
        self.assertTrue(rec.summary()['config']['requested_equals_acknowledged'])
        accepted['audio']['input']['format']['rate']=16000
        self.assertFalse(probe.requested_subset(requested,accepted))

    def test_fixture_labels_are_unique_and_explicitly_unmeasured(self):
        pack=probe.fixture_pack()
        self.assertTrue(pack['fictional'])
        self.assertEqual(len({c['id'] for c in pack['cases']}),len(pack['cases']))
        self.assertGreaterEqual(len(pack['cases']),12)
        self.assertEqual(pack['measurements']['status'],'UNMEASURED')
        self.assertEqual(len(pack['measurements']['audio_bindings']),len(pack['cases']))
        self.assertTrue(all(c['forbidden'] for c in pack['cases']))
        self.assertEqual(pack['tool']['parameters']['additionalProperties'],False)

    def test_malformed_ack_is_rejected_not_hidden_by_summary(self):
        rec=probe.Recorder(); rec.set_requested(probe.session_update()['session'])
        rec.observe(event('session.updated',session={'audio':'not a format'}))
        self.assertFalse(rec.summary()['config']['requested_equals_acknowledged'])
        self.assertFalse(rec.summary()['config']['transcription_acknowledged'])


class Safety(unittest.TestCase):
    def test_tls_defaults_and_explicit_candidate_path(self):
        options=probe.connection_options(URL)
        self.assertTrue(options['ssl'].check_hostname)
        self.assertEqual(options['ssl'].verify_mode,ssl.CERT_REQUIRED)
        self.assertIsNone(options['proxy'])
        for url in ('ws://example.invalid/v1/realtime','wss://example.invalid/v1/live/sessions',
                    'wss://user@example.invalid/v1/realtime',URL+'?token=x',URL+'#x',
                    'wss://example.invalid:0/v1/realtime',URL+'\n'):
            with self.subTest(url=url),self.assertRaises(probe.ProbeError): probe.connection_options(url)

    def test_test_tls_is_scoped_and_has_no_credentials(self):
        with self.assertRaises(probe.ProbeError): probe.connection_options(URL,insecure_test_tls=True)
        with self.assertRaises(probe.ProbeError): probe.connection_options(URL,insecure_test_tls=1,nonsensitive_test=True)
        options=probe.connection_options(URL,insecure_test_tls=True,nonsensitive_test=True)
        self.assertEqual(options['ssl'].verify_mode,ssl.CERT_NONE)
        self.assertFalse(options['ssl'].check_hostname)
        self.assertTrue(ssl.create_default_context().check_hostname)
        self.assertNotIn('additional_headers',options)

    def test_budget_three_reservations_and_no_concurrency(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(1,4):
                with probe.SessionBudget(tmp) as budget:
                    self.assertEqual(budget.attempt,i)
                    with self.assertRaises(probe.ProbeError):
                        with probe.SessionBudget(tmp): pass
            with self.assertRaises(probe.ProbeError):
                with probe.SessionBudget(tmp): pass
            self.assertEqual(json.loads((Path(tmp)/'budget.json').read_text(encoding="utf-8"))['used'],3)

    def test_uncertain_budget_never_resets(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'budget.json').write_text('{}', encoding="utf-8")
            with self.assertRaises(probe.ProbeError):
                with probe.SessionBudget(tmp): pass

    def test_prompt_variants_same_tools_scene_only_in_p2(self):
        configs=[probe.session_update(name)['session'] for name in ('P0','P1','P2')]
        self.assertEqual(configs[0]['instructions'],probe.fixture_pack()['prompt_baseline']['instructions'])
        self.assertIn('mario_request',configs[1]['instructions'])
        self.assertEqual(configs[0]['tools'],configs[2]['tools'])
        self.assertNotEqual(configs[1]['instructions'],configs[2]['instructions'])
        self.assertTrue(configs[0]['audio']['input']['transcription'])

    def test_audio_allowlist_and_duration(self):
        class Audio:
            pcm=b'\0\0'
            info={'sha256':'unapproved','sample_rate':24000,'duration_s':1}
        with self.assertRaises(probe.ProbeError): probe.fixture_audio(Audio())
        Audio.info['sha256']=probe.ALLOWED_WAV_SHA256[0]; Audio.info['duration_s']=15.01
        with self.assertRaises(probe.ProbeError): probe.fixture_audio(Audio())
        Audio.info['duration_s']=1; Audio.info['sample_rate']=16000
        with self.assertRaises(probe.ProbeError): probe.fixture_audio(Audio())


class Socket:
    def __init__(self, first=None):
        self.queue=asyncio.Queue(); self.sent=[]; self.closed=False
        self.queue.put_nowait(json.dumps(first if first is not None else event('session.created', session={'id':'s1'})))
    async def recv(self): return await self.queue.get()
    async def send(self, raw): self.sent.append(json.loads(raw))
    async def close(self): self.closed=True


class Network(unittest.IsolatedAsyncioTestCase):
    async def test_handshake_never_starts_engine_or_sends_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=Socket()
            async def connect(*args,**kwargs): return sock
            run=await probe.run_probe(URL,tmp,connector=connect)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['status'],'capability-observed')
            self.assertEqual(manifest['attempt'],1)
            self.assertEqual(sock.sent,[])
            self.assertTrue(sock.closed)
            self.assertEqual(manifest['evidence']['config']['backoffice'],'UNKNOWN')
            self.assertEqual(manifest['evidence']['business_admission'],'NOT_PROVEN')

    async def test_wrong_protocol_fails_and_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=Socket(event('session.started', session={}))
            async def connect(*args,**kwargs): return sock
            run=await probe.run_probe(URL,tmp,connector=connect)
            self.assertEqual(json.loads((run/'manifest.json').read_text(encoding="utf-8"))['failure_kind'],'UnexpectedProtocol')
            self.assertTrue(sock.closed)

    async def test_handshake_timeout_is_bounded_and_consumed(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=Socket(); sock.queue.get_nowait()
            async def connect(*args,**kwargs): return sock
            with patch.object(probe,'OPEN_SECONDS',0.01):
                run=await probe.run_probe(URL,tmp,connector=connect)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['failure_kind'],'TimeoutError')
            self.assertEqual(manifest['attempt'],1)
            self.assertTrue(sock.closed)

    async def test_connect_error_is_redacted_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            async def connect(*args,**kwargs):
                calls.append(1); raise OSError('private sensitive upstream detail')
            run=await probe.run_probe(URL,tmp,connector=connect)
            text=(run/'manifest.json').read_text(encoding="utf-8")
            self.assertNotIn('sensitive',text)
            self.assertEqual(len(calls),1)
            self.assertEqual(json.loads(text)['failure_kind'],'OSError')
            self.assertFalse(json.loads(text)['tls_encrypted'])
            self.assertEqual(json.loads(text)['tls_server_identity'],'NOT_ESTABLISHED')

    async def test_cancel_closes_owned_transport(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=Socket(); sock.queue.get_nowait(); connected=asyncio.Event()
            async def connect(*args,**kwargs): connected.set(); return sock
            task=asyncio.create_task(probe.run_probe(URL,tmp,connector=connect))
            await connected.wait(); task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
            self.assertTrue(sock.closed)
            manifests=list(Path(tmp).glob('run-*/manifest.json'))
            self.assertEqual(json.loads(manifests[0].read_text(encoding="utf-8"))['failure_kind'],'CancelledError')

    async def test_fixture_actual_wire_sequence_uses_call_id_once(self):
        class FixtureSocket(Socket):
            async def send(self, raw):
                value=json.loads(raw); self.sent.append(value)
                if value['type']=='session.update':
                    self.queue.put_nowait(json.dumps(event('session.updated',session=value['session'])))
                elif value['type']=='input_audio_buffer.append' and not getattr(self,'fired',False):
                    self.fired=True
                    for value in (event('input_audio_buffer.speech_started',item_id='u1'),
                                  event('input_audio_buffer.speech_stopped',item_id='u1'),
                                  event('response.function_call_arguments.done',call_id='c1',response_id='r1',
                                        item_id='f1',name='mario_request',arguments='{"task":"proposed not query"}'),
                                  event('conversation.item.input_audio_transcription.completed',item_id='u1',
                                        content_index=0,transcript='actual original question')):
                        self.queue.put_nowait(json.dumps(value))
        class Audio:
            pcm=bytes(96)
            info={'sha256':probe.ALLOWED_WAV_SHA256[0],'sample_rate':24000,'duration_s':0.002}
        with tempfile.TemporaryDirectory() as tmp:
            receipt=Path(tmp)/'server.json'
            receipt.write_text(json.dumps({'schema':'sophon-s1-fixture-server-v1',
                'url_sha256':probe.digest(URL),'build':'32B-Tag','stock_backoffice_enabled':False,
                'fixture_only_tools':True,'evidence_sha256':'a'*64}), encoding="utf-8")
            sock=FixtureSocket()
            async def connect(*args,**kwargs): return sock
            run=await probe.run_probe(URL,tmp,connector=connect,audio=Audio(),server_receipt=receipt,tail_s=0)
            sent=[x['type'] for x in sock.sent]
            self.assertEqual(sent.count('conversation.item.create'),1)
            self.assertEqual(sent.count('response.create'),1)
            self.assertLess(sent.index('conversation.item.create'),sent.index('response.create'))
            result=next(x for x in sock.sent if x['type']=='conversation.item.create')
            self.assertEqual(result['item']['call_id'],'c1')
            self.assertNotIn('input_audio_buffer.commit',sent)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['status'],'fixture-observed-not-qualified')
            self.assertEqual(manifest['evidence']['business_admission'],'NOT_PROVEN')
            self.assertTrue(sock.closed)

    async def test_fixture_without_server_receipt_opens_no_session(self):
        class Audio:
            pcm=bytes(96)
            info={'sha256':probe.ALLOWED_WAV_SHA256[0],'sample_rate':24000,'duration_s':0.002}
        with tempfile.TemporaryDirectory() as tmp:
            async def never(*args,**kwargs): self.fail('must not connect')
            with self.assertRaises(probe.ProbeError):
                await probe.run_probe(URL,tmp,connector=never,audio=Audio())
            self.assertFalse((Path(tmp)/'budget.json').exists())

    async def test_failed_close_retains_uncertain_budget_lock(self):
        class BrokenClose(Socket):
            async def close(self): raise OSError('private detail')
        with tempfile.TemporaryDirectory() as tmp:
            sock=BrokenClose()
            async def connect(*args,**kwargs): return sock
            run=await probe.run_probe(URL,tmp,connector=connect)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['failure_kind'],'CloseFailed')
            self.assertFalse(manifest['close_completed'])
            self.assertTrue((Path(tmp)/'session.lock').exists())
            with self.assertRaises(probe.ProbeError):
                with probe.SessionBudget(tmp): pass

    async def test_cancel_twice_does_not_abandon_cleanup(self):
        class SlowClose(Socket):
            async def close(self):
                began.set(); await release.wait(); self.closed=True
        with tempfile.TemporaryDirectory() as tmp:
            began,release=asyncio.Event(),asyncio.Event(); sock=SlowClose()
            async def connect(*args,**kwargs): return sock
            task=asyncio.create_task(probe.run_probe(URL,tmp,connector=connect))
            await began.wait(); task.cancel(); await asyncio.sleep(0); task.cancel()
            await asyncio.sleep(0); release.set()
            with self.assertRaises(asyncio.CancelledError): await task
            self.assertTrue(sock.closed)
            self.assertFalse((Path(tmp)/'session.lock').exists())

    async def test_cancellation_suppressing_sender_is_bounded_and_not_claimed_stopped(self):
        class StuckSend(Socket):
            async def send(self, raw):
                value=json.loads(raw); self.sent.append(value)
                if value['type']=='session.update':
                    self.queue.put_nowait(json.dumps(event('session.updated',session=value['session'])))
                else:
                    for _ in range(4):
                        try:
                            await release.wait()
                            break
                        except asyncio.CancelledError:
                            continue
        class Audio:
            pcm=bytes(96)
            info={'sha256':probe.ALLOWED_WAV_SHA256[0],'sample_rate':24000,'duration_s':0.002}
        with tempfile.TemporaryDirectory() as tmp:
            release=asyncio.Event(); sock=StuckSend()
            receipt=Path(tmp)/'server.json'
            receipt.write_text(json.dumps({'schema':'sophon-s1-fixture-server-v1',
                'url_sha256':probe.digest(URL),'build':'32B-Tag','stock_backoffice_enabled':False,
                'fixture_only_tools':True,'evidence_sha256':'a'*64}), encoding="utf-8")
            async def connect(*args,**kwargs): return sock
            with patch.object(probe,'SESSION_SECONDS',0.05),patch.object(probe,'CLOSE_SECONDS',0.01):
                run=await probe.run_probe(URL,tmp,connector=connect,audio=Audio(),server_receipt=receipt,tail_s=0)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['failure_kind'],'TimeoutError')
            self.assertEqual(manifest['cleanup_pending'],1)
            self.assertTrue(manifest['close_completed'])
            self.assertTrue((Path(tmp)/'session.lock').exists())
            release.set(); await asyncio.sleep(0.01)

    async def test_total_incoming_wire_budget_is_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=Socket()
            async def connect(*args,**kwargs): return sock
            with patch.object(probe,'MAX_OUTPUT',10):
                run=await probe.run_probe(URL,tmp,connector=connect)
            manifest=json.loads((run/'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(manifest['failure_kind'],'ProbeError')
            self.assertTrue(manifest['close_completed'])
            self.assertGreater(manifest['wire_received_bytes'],10)




class ASREvidence(unittest.TestCase):
    def test_asr_only_update_registers_nothing_and_uses_actual_transcription_shape(self):
        update=probe.asr_session_update()['session']
        self.assertEqual(update['tools'],[])
        self.assertEqual(update['tool_choice'],'none')
        self.assertEqual(update['audio']['input']['transcription'],{'enabled':True})
        self.assertEqual(update['audio']['input']['format'],{'type':'audio/pcm','rate':24000})
        self.assertNotIn('language',update)

    def test_asr_only_cannot_produce_standin_even_with_valid_call(self):
        rec=probe.Recorder(asr_only=True); start(rec); stop(rec); transcript(rec)
        with self.assertRaises(probe.ProbeError): call(rec)
        self.assertEqual(rec.ready_outputs(),[])
        self.assertEqual(rec.summary()['rejected_function_events'],1)
        self.assertEqual(rec.summary()['business_admission'],'DENIED_ASR_ONLY')
        self.assertEqual(rec.summary()['calls'],[])

    def test_function_envelopes_rejected_without_parsing_arguments(self):
        events=[event('response.function_call_arguments.delta',delta='private'),
                event('response.output_item.added',item={'id':'f1','type':'function_call'}),
                event('response.done',response={'status':'completed','output':[{'id':'f1','type':'function_call'}]})]
        for ev in events:
            rec=probe.Recorder(asr_only=True)
            with self.subTest(kind=ev['type']),self.assertRaises(probe.ProbeError): rec.observe(ev)
            self.assertEqual(rec.ready_outputs(),[])
            self.assertNotIn('private',json.dumps(rec.summary()))

    def test_late_old_item_is_not_current_window(self):
        rec=probe.Recorder(asr_only=True); start(rec); stop(rec); start(rec,'user2'); transcript(rec)
        q=rec.summary()['queries']
        self.assertFalse(q[0]['current_window'])
        self.assertTrue(q[1]['current_window'])
        self.assertEqual(rec.summary()['turn_binding'],'AMBIGUOUS')
        self.assertEqual(rec.ready_outputs(),[])

    def test_conflicting_or_unknown_asr_and_bad_window_fail_closed(self):
        rec=probe.Recorder(asr_only=True); start(rec); stop(rec); transcript(rec)
        with self.assertRaises(probe.ProbeError): transcript(rec,text='changed')
        with self.assertRaises(probe.ProbeError): transcript(rec,item='function1')
        rec=probe.Recorder(asr_only=True); start(rec); start(rec,'overlap')
        with self.assertRaises(probe.ProbeError): stop(rec)

    def test_session_generation_and_failed_response_are_not_ignored(self):
        rec=probe.Recorder(asr_only=True)
        rec.observe(event('session.created',session={'id':'s1'}))
        rec.set_requested(probe.asr_session_update()['session'])
        with self.assertRaises(probe.ProbeError):
            rec.observe(event('session.updated',session=dict(rec.requested,id='s2')))
        with self.assertRaises(probe.ProbeError): rec.observe(event('session.created',session={'id':'s2'}))
        with self.assertRaises(probe.ProbeError): rec.observe(event('response.done',response={'status':'failed'}))

    def test_completed_asr_records_observed_window_not_fixture_label(self):
        rec=probe.Recorder(asr_only=True)
        rec.observe(event('input_audio_buffer.speech_started',item_id='u1',audio_start_ms=64))
        rec.observe(event('input_audio_buffer.speech_stopped',item_id='u1',audio_end_ms=1024))
        transcript(rec,item='u1',text='真实识别的内容')
        q=rec.summary()['queries'][0]
        self.assertEqual((q['audio_start_ms'],q['audio_end_ms']),(64,1024))
        self.assertTrue(q['current_window'])
        self.assertEqual(q['text_sha256'],probe.digest('真实识别的内容'))
        self.assertEqual(rec.summary()['semantic_commit'],'NOT_PROVEN')
        self.assertEqual(rec.ready_outputs(),[])


class ASRAudio:
    pcm=bytes(96)
    info={'sha256':probe.ALLOWED_WAV_SHA256[0],'sample_rate':24000,'duration_s':0.002}


class ASRSocket(Socket):
    def __init__(self, *, ack_change=None, wire=None):
        super().__init__(); self.ack_change=ack_change; self.wire=wire
    async def send(self, raw):
        value=json.loads(raw); self.sent.append(value)
        if value['type']=='session.update':
            accepted=dict(value['session'],id='s1')
            if self.ack_change: self.ack_change(accepted)
            self.queue.put_nowait(json.dumps(event('session.updated',session=accepted)))
        elif not getattr(self,'fired',False):
            self.fired=True
            wire=self.wire if self.wire is not None else [
                event('input_audio_buffer.speech_started',item_id='u1',audio_start_ms=0),
                event('input_audio_buffer.speech_stopped',item_id='u1',audio_end_ms=2),
                event('conversation.item.input_audio_transcription.completed',item_id='u1',content_index=0,transcript='你好')]
            for ev in wire:self.queue.put_nowait(json.dumps(ev))


class ASRNetwork(unittest.IsolatedAsyncioTestCase):
    async def run_asr(self,tmp,sock,**kwargs):
        async def connect(*args,**options):return sock
        run=await probe.run_probe(URL,tmp,connector=connect,audio=ASRAudio(),asr_only=True,tail_s=0,**kwargs)
        return json.loads((run/'manifest.json').read_text(encoding="utf-8"))

    async def test_receipt_free_asr_only_sends_no_results_or_response_create(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=ASRSocket(); m=await self.run_asr(tmp,sock)
            self.assertEqual(m['status'],'asr-completed-not-qualified')
            self.assertEqual(m['mode'],'asr-only')
            self.assertIsNone(m['server_receipt_sha256'])
            self.assertTrue(m['close_completed'])
            self.assertEqual({v['type'] for v in sock.sent},{'session.update','input_audio_buffer.append'})
            self.assertEqual(m['client_business_requests'],0)
            self.assertEqual(m['client_function_results'],0)
            self.assertEqual(m['evidence']['config']['backoffice'],'UNKNOWN')
            self.assertEqual(m['native_internal_model_steps'],'UNKNOWN')
            self.assertEqual(m['evidence']['queries'][0]['item_id'],'u1')
            self.assertEqual(m['evidence']['queries'][0]['text_sha256'],probe.digest('你好'))
            self.assertNotIn('你好',json.dumps(m,ensure_ascii=False))

    async def test_missing_or_ignored_ack_stops_before_audio(self):
        changes=[lambda c:c.pop('tool_choice'),lambda c:c.update(tools=[{'type':'function','name':'delegate'}]),
                 lambda c:c['audio']['input'].pop('transcription'),lambda c:c.update(id='different'),
                 lambda c:c.update(tool_choice='auto')]
        for change in changes:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                sock=ASRSocket(ack_change=change); m=await self.run_asr(tmp,sock)
                self.assertEqual(m['status'],'failed')
                self.assertEqual(m['input_sent_bytes'],0)
                self.assertEqual(len(sock.sent),1)
                self.assertTrue(sock.closed)

    async def test_unexpected_function_never_gets_standin_or_reply(self):
        with tempfile.TemporaryDirectory() as tmp:
            sock=ASRSocket(wire=[event('response.function_call_arguments.done',item_id='f1',call_id='c1',response_id='r1',name='booking',arguments='private')])
            m=await self.run_asr(tmp,sock)
            self.assertEqual(m['status'],'failed')
            self.assertEqual(m['evidence']['rejected_function_events'],1)
            self.assertEqual({v['type'] for v in sock.sent},{'session.update','input_audio_buffer.append'})
            self.assertTrue(m['close_completed'])
            self.assertNotIn('private',json.dumps(m))

    async def test_no_asr_does_not_fabricate_transcript_or_model_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=await self.run_asr(tmp,ASRSocket(wire=[]))
            self.assertEqual(m['status'],'asr-not-observed')
            self.assertEqual(m['evidence']['queries'],[])
            self.assertIsNone(m['failure_kind'])

    async def test_asr_requires_audio_and_rejects_receipt_combination_before_connect(self):
        with tempfile.TemporaryDirectory() as tmp:
            async def never(*args,**kwargs):self.fail('no network')
            for kw in ({'asr_only':True},{'asr_only':True,'audio':ASRAudio(),'server_receipt':'unused'}):
                with self.assertRaises(probe.ProbeError):await probe.run_probe(URL,tmp,connector=never,**kw)
            self.assertFalse((Path(tmp)/'budget.json').exists())

    async def test_asr_timeout_drains_sender_and_consumes_same_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'budget.json').write_text(json.dumps({'schema':probe.SCHEMA,'used':1,'limit':3}), encoding="utf-8")
            sock=ASRSocket(wire=[])
            with patch.object(probe,'SESSION_SECONDS',0.02):m=await self.run_asr(tmp,sock)
            self.assertEqual(m['attempt'],2)
            self.assertEqual(json.loads((Path(tmp)/'budget.json').read_text(encoding="utf-8"))['used'],2)
            self.assertEqual(m['failure_kind'],'TimeoutError')
            self.assertEqual(m['cleanup_pending'],0)
            self.assertTrue(sock.closed)


    async def test_asr_cancel_cleans_up_without_sending_result(self):
        class Blocking(ASRSocket):
            async def send(self,raw):
                await super().send(raw)
                if json.loads(raw)['type']=='input_audio_buffer.append': began.set(); await asyncio.Event().wait()
        with tempfile.TemporaryDirectory() as tmp:
            began=asyncio.Event(); sock=Blocking()
            task=asyncio.create_task(self.run_asr(tmp,sock))
            await asyncio.wait_for(began.wait(),3); task.cancel()
            with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,3)
            self.assertTrue(sock.closed)
            self.assertFalse((Path(tmp)/'session.lock').exists())
            self.assertFalse(any(v['type'] in ('response.create','conversation.item.create') for v in sock.sent))

    async def test_midstream_config_drift_stops_and_records_mismatch(self):
        changed=probe.asr_session_update()['session']; changed['tool_choice']='auto'; changed['id']='s1'
        with tempfile.TemporaryDirectory() as tmp:
            sock=ASRSocket(wire=[event('session.updated',session=changed)])
            m=await self.run_asr(tmp,sock)
            self.assertEqual(m['status'],'failed')
            self.assertFalse(m['evidence']['config']['requested_equals_acknowledged'])
            self.assertTrue(m['close_completed'])

    async def test_asr_offline_default_creates_no_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav=SOURCE.parent/'cases/zh_chat1.wav'
            with patch.object(probe.replay,'network_connect',side_effect=AssertionError('must be offline')):
                self.assertEqual(probe.main(['--out',tmp,'--asr-only','--wav',str(wav)]),0)
            self.assertFalse((Path(tmp)/'budget.json').exists())
            m=json.loads(next(Path(tmp).glob('offline/run-*/manifest.json')).read_text(encoding="utf-8"))
            self.assertEqual(m['network_sessions'],0)
            self.assertEqual(m['update']['session']['tools'],[])


class FixturePacing(unittest.IsolatedAsyncioTestCase):
    async def run_paced(self, tail_s, *, stall_last=False):
        # Only clocks/wakeups and the idle transport are simulated. Exercise the
        # actual run_probe sender, horizon guard, counters and owned cleanup.
        total_sleeps = 1 + int(tail_s * 10)

        class Clock:
            now = 0.0
            sleeps = 0
            finished_s = None
            cancelled = False
            lateness = 0.0101
            horizon = ASRAudio.info['duration_s'] + tail_s + 1

            def __init__(self):
                self.idle = asyncio.Event()

            def monotonic(self):
                return self.now

            async def sleep(self, delay):
                self.sleeps += 1
                wake = self.now + delay + self.lateness
                if wake >= self.horizon or (stall_last and self.sleeps == total_sleeps):
                    # A wake scheduled after the receive horizon must remain
                    # unfinished until run_probe cancels/joins its owned sender.
                    self.now = self.horizon
                    self.idle.set()
                    try:
                        await asyncio.Future()
                    except asyncio.CancelledError:
                        self.cancelled = True
                        raise
                self.now = wake
                await asyncio.sleep(0)
                if self.sleeps == total_sleeps:
                    self.finished_s = self.now
                    self.idle.set()

        clock = Clock()

        class IdleSocket(ASRSocket):
            async def recv(self):
                if not self.queue.empty():
                    return await super().recv()
                await clock.idle.wait()
                clock.now = clock.horizon
                raise TimeoutError

        sock = IdleSocket(wire=[])
        attempts = 0

        async def connect(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            return sock

        timing = SimpleNamespace(**vars(asyncio))
        timing.sleep = clock.sleep
        clocks = SimpleNamespace(**vars(probe.time))
        clocks.monotonic = clock.monotonic
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(probe, 'time', clocks), patch.object(probe, 'asyncio', timing):
                run = await asyncio.wait_for(probe.run_probe(
                    URL, tmp, connector=connect, audio=ASRAudio(),
                    asr_only=True, tail_s=tail_s), 2)
            manifest = json.loads((run / 'manifest.json').read_text(encoding="utf-8"))
            self.assertEqual(json.loads((Path(tmp) / 'budget.json').read_text(encoding="utf-8"))['used'], 1)
            self.assertFalse((Path(tmp) / 'session.lock').exists())
        self.assertEqual(attempts, 1)
        self.assertTrue(sock.closed)
        self.assertTrue(manifest['close_completed'])
        self.assertEqual(manifest['cleanup_pending'], 0)
        self.assertEqual(manifest['input_sent_bytes'], len(ASRAudio.pcm))
        self.assertEqual(manifest['tail_sent_bytes'], 4800 * int(tail_s * 10))
        self.assertEqual(manifest['client_function_results_sent'], 0)
        self.assertEqual(manifest['client_event_counts'], {
            'session.update': 1, 'input_audio_buffer.append': total_sleeps})
        frames = [base64.b64decode(e['audio'], validate=True) for e in sock.sent[1:]]
        self.assertEqual(frames, [ASRAudio.pcm] + [bytes(4800)] * int(tail_s * 10))
        return manifest, clock

    async def test_tail_wakeup_lateness_does_not_accumulate_into_horizon(self):
        manifest, clock = await self.run_paced(10)
        self.assertEqual(manifest['status'], 'asr-not-observed')
        self.assertIsNone(manifest['failure_kind'])
        self.assertEqual(clock.sleeps, 101)
        self.assertAlmostEqual(clock.finished_s, ASRAudio.info['duration_s'] + 10 + clock.lateness)
        self.assertFalse(clock.cancelled)

    async def test_zero_fractional_and_max_tail_keep_pacing_and_frame_contract(self):
        for tail_s in (0, 0.25, 15):
            with self.subTest(tail_s=tail_s):
                manifest, clock = await self.run_paced(tail_s)
                self.assertEqual(manifest['status'], 'asr-not-observed')
                expected = ASRAudio.info['duration_s'] + int(tail_s * 10) / 10
                self.assertAlmostEqual(clock.finished_s, expected + clock.lateness)
                self.assertFalse(clock.cancelled)

    async def test_unfinished_final_sleep_still_fails_and_drains_sender(self):
        manifest, clock = await self.run_paced(10, stall_last=True)
        self.assertEqual(manifest['status'], 'failed')
        self.assertEqual(manifest['failure_kind'], 'ProbeError')
        self.assertEqual(manifest['failure_reason'], 'Fixture sender exceeded its bounded stream horizon.')
        self.assertIsNone(clock.finished_s)
        self.assertTrue(clock.cancelled)


class PromptAudioPreparation(unittest.TestCase):
    def test_explicit_chinese_baseline_is_native_source_not_empty_stock_claim(self):
        import hashlib
        pack=probe.fixture_pack(); baseline=pack['prompt_baseline']
        source=SOURCE.parents[1]/baseline['source_path']
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),baseline['source_sha256'])
        self.assertEqual(baseline['instructions'],json.loads(source.read_text(encoding='utf-8'))['zh'])
        self.assertEqual(baseline['kind'],'EXPLICIT_ZH_NATIVE_DEFAULT_NOT_STOCK_EFFECTIVE')
        configs=[probe.session_update(v)['session'] for v in ('P0','P1','P2')]
        self.assertEqual(configs[0]['instructions'],baseline['instructions'])
        self.assertTrue(all(c['instructions'].startswith(baseline['instructions']) for c in configs))
        self.assertTrue(all(sum('一'<=x<='鿿' for x in c['instructions'])>=4 for c in configs))
        self.assertTrue(all(c['tools']==configs[0]['tools'] for c in configs))
        self.assertTrue(all('language' not in c for c in configs))

    def test_case_scene_binding_does_not_invent_resolved_vehicle(self):
        pack=probe.fixture_pack()
        absent=probe.session_update('P2',case_id='ambiguous_rear')['session']['instructions']
        resolved=probe.session_update('P2',case_id='resolved_rear')['session']['instructions']
        self.assertNotIn(pack['scene_instructions'],absent)
        self.assertIn(pack['scene_instructions'],resolved)
        with self.assertRaises(probe.ProbeError):probe.session_update('P0',case_id='unknown')
        playing=next(c for c in pack['cases'] if c['id']=='stop')
        self.assertEqual(playing['requires_runtime_context'],'active_playback')
        self.assertEqual(pack['measurements']['status'],'UNMEASURED')

    def test_prepared_audio_bindings_cover_cases_without_measurement_claim(self):
        pack=probe.fixture_pack(); rows=pack['measurements']['audio_bindings']
        self.assertEqual(len(rows),12)
        self.assertEqual({c['id'] for c in pack['cases']},{r['case_id'] for r in rows})
        for row in rows:
            case=next(c for c in pack['cases'] if c['id']==row['case_id'])
            self.assertEqual(row['utterance_sha256'],probe.digest(case['utterance']))
            self.assertEqual(row['variants'],['P0','P1','P2'])
            self.assertEqual((row['sample_rate'],row['channels'],row['sample_width']),(24000,1,2))
            self.assertEqual((row['chunk_ms'],row['leading_padding_ms'],row['trailing_padding_ms']),(100,300,500))
            self.assertLessEqual(row['duration_s'],60)
            self.assertLessEqual(row['wav_bytes'],8*1024*1024)
            for key in ('wav_sha256','pcm_sha256','voice_sha256'):
                self.assertRegex(row[key],r'^[0-9a-f]{64}$')
        self.assertEqual(len({r['voice_sha256'] for r in rows}),1)
        self.assertNotIn('C:',json.dumps(rows))


class FullFixtureQualification(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_full_receipt_never_reserves_or_connects(self):
        original={'schema':'sophon-s1-fixture-server-v1','url_sha256':probe.digest(URL),'build':'32B-Tag',
                  'stock_backoffice_enabled':False,'fixture_only_tools':True,'evidence_sha256':'a'*64}
        changes=[{'build':'unknown'},{'stock_backoffice_enabled':True},{'stock_backoffice_enabled':0},
                 {'fixture_only_tools':False},{'url_sha256':'b'*64},{'evidence_sha256':'not-evidence'}]
        for change in changes:
            with self.subTest(change=change),tempfile.TemporaryDirectory() as tmp:
                receipt=Path(tmp)/'server.json';receipt.write_text(json.dumps(dict(original,**change)), encoding="utf-8")
                async def never(*args,**kwargs):self.fail('must not connect')
                with self.assertRaises(probe.ProbeError):
                    await probe.run_probe(URL,tmp,connector=never,audio=ASRAudio(),server_receipt=receipt)
                self.assertFalse((Path(tmp)/'budget.json').exists())

    async def test_case_label_cannot_replace_actual_bound_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt=Path(tmp)/'server.json';receipt.write_text(json.dumps({'schema':'sophon-s1-fixture-server-v1',
                'url_sha256':probe.digest(URL),'build':'32B-Tag','stock_backoffice_enabled':False,
                'fixture_only_tools':True,'evidence_sha256':'a'*64}), encoding="utf-8")
            async def never(*args,**kwargs):self.fail('must not connect')
            with self.assertRaises(probe.ProbeError):
                await probe.run_probe(URL,tmp,connector=never,audio=ASRAudio(),server_receipt=receipt,case_id='resolved_rear')
            self.assertFalse((Path(tmp)/'budget.json').exists())


if __name__=='__main__': unittest.main()


class BlackBoxFixture(unittest.IsolatedAsyncioTestCase):
    def audio(self):
        row=next(r for r in probe.fixture_pack()['measurements']['audio_bindings'] if r['case_id']=='resolved_rear')
        class Audio:
            pcm=bytes(96)
            info={'sha256':row['wav_sha256'],'pcm_sha256':'0'*64,
                  'sample_rate':24000,'channels':1,'sample_width':2,'duration_s':0.002,'file_bytes':140}
        return Audio()

    def binding(self,audio):
        import copy, hashlib
        pack=copy.deepcopy(probe.fixture_pack())
        row=next(r for r in pack['measurements']['audio_bindings'] if r['case_id']=='resolved_rear')
        audio.info['pcm_sha256']=hashlib.sha256(audio.pcm).hexdigest()
        row.update(pcm_sha256=audio.info['pcm_sha256'],duration_s=audio.info['duration_s'],wav_bytes=audio.info['file_bytes'])
        return pack

    async def run_box(self,tmp,sock,**kwargs):
        audio=self.audio();pack=self.binding(audio)
        async def connect(*args,**options):return sock
        with patch.object(probe,'fixture_pack',return_value=pack):
            run=await probe.run_probe(URL,tmp,connector=connect,audio=audio,black_box_fixture=True,
                                      case_id='resolved_rear',variant='P2',tail_s=0,**kwargs)
        return json.loads((run/'manifest.json').read_text(encoding="utf-8"))

    async def test_explicit_mode_roundtrip_late_asr_and_duplicate_once(self):
        wire=[event('input_audio_buffer.speech_started',item_id='u1'),
              event('input_audio_buffer.speech_stopped',item_id='u1'),
              event('response.function_call_arguments.done',call_id='c1',response_id='r1',item_id='f1',
                    name='mario_request',arguments='{"task":"fictional question"}')]
        wire.append(dict(wire[-1]))
        wire.append(event('conversation.item.input_audio_transcription.completed',item_id='u1',content_index=0,transcript='fictional ASR'))
        class Roundtrip(ASRSocket):
            async def send(self,raw):
                await super().send(raw)
                if json.loads(raw)['type']=='response.create':
                    # Simulate a later server delivery, not same-tick queueing:
                    # Windows monotonic can tick at 15.625 ms. Keep the strict
                    # post-result timestamp assertion meaningful and unchanged.
                    await asyncio.sleep(0.02)
                    for ev in [event('response.created',response={'id':'r2'}),
                               event('response.output_audio.delta',response_id='r2',delta='AAA='),
                               event('response.done',response={'id':'r2','status':'completed'})]:
                        self.queue.put_nowait(json.dumps(ev))
        with tempfile.TemporaryDirectory() as tmp:
            sock=Roundtrip(wire=wire);m=await self.run_box(tmp,sock)
            self.assertEqual(m['mode'],'black-box-fixture')
            self.assertEqual(m['status'],'diagnostic-roundtrip-observed')
            self.assertEqual(m['client_function_results_sent'],1)
            self.assertEqual(m['client_event_counts']['conversation.item.create'],1)
            self.assertEqual(m['client_event_counts']['response.create'],1)
            self.assertEqual(set(m['client_event_counts']),{'session.update','input_audio_buffer.append','conversation.item.create','response.create'})
            result=next(e for e in sock.sent if e['type']=='conversation.item.create')
            self.assertEqual(result['item'],{'type':'function_call_output','call_id':'c1','output':probe.STANDIN})
            self.assertIsNone(m['server_receipt_sha256'])
            self.assertEqual(m['evidence']['config']['backoffice'],'UNKNOWN')
            self.assertEqual(m['server_internal_requests'],'UNKNOWN')
            self.assertEqual(m['mario_requests'],0)
            self.assertEqual(m['qwen_requests'],0)
            self.assertEqual(m['client_business_requests'],0)
            self.assertTrue(m['close_completed'])
            self.assertTrue(any(e.get('response_id')=='r2' and e.get('audio_bytes')==2 for e in m['events']))
            self.assertLess(m['function_results'][0]['sent_s'],next(e['elapsed_s'] for e in m['events'] if e.get('response_id')=='r2'))
            self.assertEqual(m['evidence']['exact_speech_ownership'],'NOT_PROVEN')

    async def test_conflicting_modes_and_missing_case_never_reserve(self):
        async def never(*a,**k):self.fail('must not connect')
        with tempfile.TemporaryDirectory() as tmp:
            for kw in ({'asr_only':True},{'server_receipt':'unused'},{'case_id':None},{'audio':None},{'black_box_fixture':1}):
                args=dict(audio=self.audio(),black_box_fixture=True,case_id='resolved_rear');args.update(kw)
                with self.subTest(kw=kw),self.assertRaises(probe.ProbeError):
                    await probe.run_probe(URL,tmp,connector=never,**args)
            self.assertFalse((Path(tmp)/'budget.json').exists())

    def test_selected_binding_only_pcm_hash_and_default_allowlist_unchanged(self):
        audio=self.audio();pack=self.binding(audio)
        with self.assertRaises(probe.ProbeError):probe.fixture_audio(audio)
        with patch.object(probe,'fixture_pack',return_value=pack):
            probe.fixture_audio(audio,black_box_fixture=True,case_id='resolved_rear')
            for kw in ({'case_id':'ambiguous_rear'},{'case_id':None},{'black_box_fixture':1}):
                args=dict(black_box_fixture=True,case_id='resolved_rear');args.update(kw)
                with self.subTest(kw=kw),self.assertRaises(probe.ProbeError):probe.fixture_audio(audio,**args)
            for key,value in [('pcm_sha256','0'*64),('sha256','0'*64),('channels',2),('duration_s',16),('file_bytes',141)]:
                old=audio.info[key];audio.info[key]=value
                with self.subTest(key=key),self.assertRaises(probe.ProbeError):probe.fixture_audio(audio,black_box_fixture=True,case_id='resolved_rear')
                audio.info[key]=old

    def test_bounded_single_call_and_owner_reuse_fail_closed(self):
        for kwargs in ({'cid':'call2','item_id':'function2'},{'cid':'call2'},{'arguments':'{"task":"changed"}'},{'name':'booking'}):
            rec=probe.Recorder(black_box_fixture=True);start(rec);stop(rec);transcript(rec);call(rec)
            with self.subTest(kwargs=kwargs),self.assertRaises(probe.ProbeError):call(rec,**kwargs)
        rec=probe.Recorder(black_box_fixture=True);start(rec);stop(rec);call(rec)
        self.assertEqual(rec.ready_outputs(),[])
        transcript(rec);self.assertEqual(len(rec.ready_outputs()),1)
        call(rec);self.assertEqual(rec.ready_outputs(),[])

    async def test_no_call_not_model_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=await self.run_box(tmp,ASRSocket())
            self.assertEqual(m['status'],'diagnostic-no-call')
            self.assertEqual(m['client_function_results_sent'],0)
            self.assertNotIn('response.create',m['client_event_counts'])

    async def test_call_without_completed_asr_sends_no_result(self):
        wire=[event('input_audio_buffer.speech_started',item_id='u1'),event('input_audio_buffer.speech_stopped',item_id='u1'),
              event('response.function_call_arguments.done',call_id='c1',response_id='r1',item_id='f1',name='mario_request',arguments='{"task":"fixture"}')]
        with tempfile.TemporaryDirectory() as tmp:
            m=await self.run_box(tmp,ASRSocket(wire=wire))
            self.assertEqual(m['status'],'diagnostic-missing-asr')
            self.assertEqual(m['client_function_results_sent'],0)

    async def test_config_echo_and_midstream_drift_fail_before_further_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=await self.run_box(tmp,ASRSocket(ack_change=lambda a:a.update(tool_choice='none')))
            self.assertEqual(m['status'],'failed');self.assertEqual(m['input_sent_bytes'],0)
        with tempfile.TemporaryDirectory() as tmp:
            m=await self.run_box(tmp,ASRSocket(wire=[event('session.updated',session={'id':'s1','tools':[]})]))
            self.assertEqual(m['status'],'failed');self.assertEqual(m['client_function_results_sent'],0)

    async def test_unknown_function_and_changed_duplicate_are_rejected(self):
        base=[event('input_audio_buffer.speech_started',item_id='u1'),event('input_audio_buffer.speech_stopped',item_id='u1'),
              event('conversation.item.input_audio_transcription.completed',item_id='u1',content_index=0,transcript='fictional')]
        c=event('response.function_call_arguments.done',call_id='c1',response_id='r1',item_id='f1',name='mario_request',arguments='{"task":"fixture"}')
        for wire in (base+[dict(c,name='booking')],base+[c,dict(c,arguments='{"task":"changed"}')]):
            with tempfile.TemporaryDirectory() as tmp:
                m=await self.run_box(tmp,ASRSocket(wire=wire));self.assertEqual(m['status'],'failed')
                self.assertLessEqual(m['client_function_results_sent'],1)
                self.assertTrue(m['close_completed'])

    def test_offline_default_no_budget_and_conflicting_cli_flags(self):
        import contextlib,io
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            audio=self.audio();pack=self.binding(audio)
            with patch.object(probe.replay,'load_wav',return_value=audio),patch.object(probe,'fixture_pack',return_value=pack):
                args=['--out',tmp,'--black-box-fixture','--case-id','resolved_rear','--variant','P2','--wav','unused']
                self.assertEqual(probe.main(args),0)
                self.assertFalse((Path(tmp)/'budget.json').exists())
                m=json.loads(next((Path(tmp)/'offline').glob('*/manifest.json')).read_text(encoding="utf-8"))
                self.assertEqual(m['mode'],'black-box-fixture');self.assertEqual(m['network_sessions'],0)
                for extra in (['--asr-only'],['--server-receipt','unused']):self.assertEqual(probe.main(args+extra),2)

    async def test_separate_proof_reuses_exhausts_existing_budget_not_new_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            budget=Path(tmp)/'budget';budget.mkdir();proof=Path(tmp)/'proof'
            (budget/'budget.json').write_text(json.dumps({'schema':probe.SCHEMA,'limit':3,'used':2}), encoding="utf-8")
            m=await self.run_box(budget,ASRSocket(),proof_out=proof)
            self.assertEqual(m['attempt'],3)
            self.assertEqual(json.loads((budget/'budget.json').read_text(encoding="utf-8"))['used'],3)
            self.assertFalse((proof/'budget.json').exists())
            self.assertEqual(len(list(proof.glob('run-*/manifest.json'))),1)
            self.assertFalse((budget/'session.lock').exists())
            with self.assertRaises(probe.ProbeError):await self.run_box(budget,ASRSocket(),proof_out=proof)

    async def test_uncertain_result_send_never_retried(self):
        wire=[event('input_audio_buffer.speech_started',item_id='u1'),event('input_audio_buffer.speech_stopped',item_id='u1'),
              event('conversation.item.input_audio_transcription.completed',item_id='u1',content_index=0,transcript='fictional'),
              event('response.function_call_arguments.done',call_id='c1',response_id='r1',item_id='f1',name='mario_request',arguments='{"task":"fixture"}')]
        class BrokenSend(ASRSocket):
            async def send(self,raw):
                await super().send(raw)
                if json.loads(raw)['type']=='conversation.item.create':raise OSError('delivery uncertain')
        with tempfile.TemporaryDirectory() as tmp:
            sock=BrokenSend(wire=wire);m=await self.run_box(tmp,sock)
            self.assertEqual(m['status'],'failed')
            self.assertEqual(m['client_function_results'],1)
            self.assertEqual(m['client_function_results_sent'],0)
            self.assertNotIn('response.create',m['client_event_counts'])
            self.assertTrue(m['close_completed'])
