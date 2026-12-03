"""Opt-in internal producer witness; all inputs here are synthetic."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from live.sophon_live import observation as obs


class ProducerTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_engine_release_records_only_successful_public_text_and_real_done_drain(self):
        import numpy as np
        from live.sophon_live.gateway import LiveSession
        from live.tests.test_mario_integration import MemoryEngine, MemoryWS
        with tempfile.TemporaryDirectory(prefix='sophon-observation-') as root:
            root = Path(root).resolve()
            config = obs.Config(str(root), str(root/'witness.jsonl'), 'synthetic-task')
            with obs.Journal(config) as journal:
                reader = obs.Reader(config)
                ws = MemoryWS()
                s = LiveSession(ws, SimpleNamespace(live_observation=journal), lambda _: 'synthetic original', asyncio.Lock())
                s.query_evidence = 'query_evidence_v1'; s.rate = 24000
                s.engine = MemoryEngine(); s.started = True
                s._user(np.full(4800, .1, np.float32), client_samples=7200)
                s._spawn(s._engine_events())
                try:
                    for event in ({'t':'text','rid':'fixture_response','delta':'synthetic answer'},
                                  {'t':'audio','rid':'fixture_response','pcm':np.zeros(1600,np.float32),'sr':16000},
                                  {'t':'done','rid':'fixture_response'}):
                        await s.engine.q.put(event)
                    async with asyncio.timeout(2):
                        while not s.resp.get('fixture_response',{}).get('done'): await asyncio.sleep(.01)
                        await s.asr_task
                    r = s.resp['fixture_response']; r['start_ms']=0; r['played_s']=.1
                    s.play.clear()
                    await s._release_text(); await s._release_text()
                    rows = reader.read()
                    self.assertEqual([r['kind'] for r in rows],
                                     ['response_open','native_done','public_text','public_text','local_drained'])
                    texts = [e for e in ws.events if e['type']=='session.output_transcript.delta']
                    for event in texts:
                        self.assertEqual(set(event), {'type','delta','start_ms','end_ms','event_id'})
                    self.assertEqual([r['event_id'] for r in rows if r['kind']=='public_text'], [e['event_id'] for e in texts])
                    self.assertEqual(rows[0]['sources'][0]['source_id'], s.id+':src:1')
                    self.assertTrue(all(r['session_id']==s.id for r in rows))
                    raw = config.path.read_text(encoding='utf-8')
                    self.assertNotIn('synthetic answer', raw); self.assertNotIn('synthetic original', raw)
                finally:
                    await s.close('synthetic-done')
                    self.assertFalse(s._owned)




class JournalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sophon-journal-synthetic-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.config = obs.Config(str(self.root),str(self.root/'witness.jsonl'),'task')

    async def test_exclusive_output_and_immutable_prefix_partial_corrupt_and_size(self):
        from unittest.mock import patch
        with obs.Journal(self.config) as writer:
            reader = obs.Reader(self.config)
            with self.assertRaises(FileExistsError): obs.Journal(self.config)
            await writer.record('native_done','session',response_id='r',native_status='completed')
            self.assertEqual(reader.read()[0]['response_id'],'r')
            with self.config.path.open('ab') as target: target.write(b'{')
            self.assertEqual(reader.read(),[]); self.assertTrue(reader.partial)
            with self.config.path.open('ab') as target: target.write(b'bad}\n')
            with self.assertRaises(obs.ObservationError): reader.read()
            raw = reader.prefix
            self.config.path.write_bytes(raw.replace(b'task',b'tosk'))
            with self.assertRaises(obs.ObservationError): reader.read()
            self.config.path.write_bytes(raw+b' '*128)
            with patch.object(obs,'MAX_BYTES',len(raw)+64),self.assertRaisesRegex(obs.ObservationError,'oversize'):
                reader.read()

    async def test_hardlink_and_output_escape_rejected(self):
        import os
        with obs.Journal(self.config):
            reader = obs.Reader(self.config)
            os.link(self.config.path,self.root/'alias')
            with self.assertRaisesRegex(obs.ObservationError,'linked'): reader.read()
        bad = obs.Config(str(self.root),str(self.root.parent/'escape.jsonl'),'task')
        with self.assertRaisesRegex(obs.ObservationError,'escape'): obs.Journal(bad)
        with self.assertRaises(obs.ObservationError): obs.Config(str(self.root),str(self.root/'../escape'),'task').validate()

    async def test_writer_capacity_and_single_session_are_fail_closed(self):
        from unittest.mock import patch
        with obs.Journal(self.config) as writer:
            await writer.record('cancel','session')
            with self.assertRaisesRegex(obs.ObservationError,'session-conflict'): await writer.record('cancel','other')
            with patch.object(obs,'MAX_ROWS',2),self.assertRaisesRegex(obs.ObservationError,'capacity'):
                await writer.record('cancel','session')
            with self.assertRaises(obs.ObservationError): obs.Reader(self.config)

    async def test_cancellation_waits_for_owned_file_worker_even_if_cancelled_twice(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        with obs.Journal(self.config) as writer:
            reader = obs.Reader(self.config)
            original = writer._write
            def blocked(row):
                entered.set()
                if not release.wait(2): raise TimeoutError('synthetic worker timeout')
                original(row)
            writer._write = blocked
            task = asyncio.create_task(writer.record('cancel','session'))
            self.assertTrue(await asyncio.to_thread(entered.wait,2))
            task.cancel(); await asyncio.sleep(0); task.cancel(); await asyncio.sleep(0)
            self.assertFalse(task.done())
            release.set()
            with self.assertRaises(asyncio.CancelledError): await task
            self.assertEqual(reader.read()[0]['kind'],'cancel')
            self.assertIsNotNone(writer.fd)

    async def test_cli_config_validation_precedes_asr_constructor_and_has_no_default_file_effects(self):
        from unittest.mock import patch
        from live.sophon_live import gateway
        invalid = self.root/'invalid.json'; invalid.write_text('{}',encoding='utf-8')
        with patch('sys.argv',['gateway','--observation-config',str(invalid)]), \
             patch.object(gateway,'ASR',side_effect=AssertionError('must not load model')):
            with self.assertRaises(obs.ObservationError): gateway.main()
        with patch('sys.argv',['gateway','--help']),patch('sys.stdout'), \
             patch.object(obs,'Journal',side_effect=AssertionError('default must not open file')):
            with self.assertRaises(SystemExit) as caught: gateway.main()
        self.assertEqual(caught.exception.code,0)

    async def test_invalid_keys_duplicate_encoding_and_linked_config(self):
        import os
        path = self.root/'config.json'
        for raw in ('{"schema":1,"schema":2}', '{"n":NaN}', '[]', ' '*4097):
            path.write_text(raw,encoding='utf-8')
            with self.assertRaises(obs.ObservationError): obs.Config.from_file(path)
        if os.name == 'nt':
            import subprocess
            link = self.root/'junction'
            result = subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(link),str(self.root)],
                                    capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0)
            self.addCleanup(lambda: os.rmdir(link))
        else:
            link = self.root/'linked'; link.symlink_to(self.root,target_is_directory=True)
            self.addCleanup(link.unlink)
        with self.assertRaisesRegex(obs.ObservationError,'linked'): obs.Config.from_file(link/'config.json')


class ProducerSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_public_send_does_not_record_attempted_text(self):
        import websockets
        from live.sophon_live.gateway import LiveSession
        class FailedWS:
            async def send(self,_): raise websockets.ConnectionClosedError(None,None)
            async def close(self): pass
        with tempfile.TemporaryDirectory(prefix='sophon-journal-send-') as root:
            root = Path(root).resolve()
            config = obs.Config(str(root),str(root/'journal.jsonl'),'task')
            with obs.Journal(config) as writer:
                reader = obs.Reader(config)
                s = LiveSession(FailedWS(),SimpleNamespace(live_observation=writer),None,asyncio.Lock())
                s.query_evidence='query_evidence_v1'
                s.resp['r'] = {'text':'synthetic answer','released':0,'audio_s':.1,'played_s':.1,
                               'start_ms':0,'done':True,'asr':None}
                await s._release_text()
                self.assertTrue(s.closed)
                self.assertEqual(reader.read(),[])
                await s.close('offline-done')

    async def test_default_producer_does_not_open_internal_journal(self):
        from unittest.mock import patch
        from live.sophon_live.gateway import LiveSession
        from live.tests.test_mario_integration import MemoryWS
        with patch.object(obs.os,'open',side_effect=AssertionError('file effect forbidden')):
            ws = MemoryWS()
            s = LiveSession(ws,SimpleNamespace(),None,asyncio.Lock())
            s.resp['r'] = {'text':'synthetic answer','released':0,'audio_s':.1,'played_s':.1,
                           'start_ms':0,'done':True,'asr':None}
            await s._release_text(); await s._release_text()
            self.assertTrue(ws.events)
            self.assertIsNone(s.observation)
            await s.close('offline-done')


if __name__ == '__main__': unittest.main()
