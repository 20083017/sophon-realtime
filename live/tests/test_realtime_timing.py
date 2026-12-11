"""Same-process timing boundaries, not model latency or device audibility."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
from live.sophon_live import realtime, s1_diagnostics
from live.tests.test_mario_integration import MemoryEngine, MemoryWS

class TimingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve(); self.path = self.root/'gateway.jsonl'
        self.sink = await s1_diagnostics.GatewayTimingDiagnostics.open(str(self.root),str(self.path))
        self.addAsyncCleanup(self.sink.close)
        with patch.object(realtime.backend,'MODEL',''):
            self.session = realtime.RealtimeSession(MemoryWS(),SimpleNamespace(realtime_timing=self.sink),
                None,asyncio.Lock(),lambda pcm,source,target:pcm,'synthetic')
        self.addAsyncCleanup(self.session.close)
        self.session.engine = MemoryEngine()

    async def records(self):
        await self.sink.queue.join()
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    async def test_endpoint_and_successful_audio_write_use_raw_ns_difference(self):
        session = self.session
        session._user('input_one')
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=1_000_000_499):
            session._cut_user(np.ones(3200,np.float32))
        pump = asyncio.create_task(session._engine_events()); session.tasks.append(pump)
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=1_001_000_501):
            session.engine.q.put_nowait(dict(t='audio',rid='native_alias',pcm=np.ones(2400,np.float32)*.1,sr=24000))
            async with asyncio.timeout(2):
                while not any(e['type']=='response.output_audio.delta' for e in session.ws.events):
                    await asyncio.sleep(0)
            records = await self.records()
        first = next(r for r in records if r['event']=='first_public_audio_send')
        self.assertEqual(first['gateway_endpoint_to_first_public_audio_send_ms'],1.0)
        self.assertEqual(first['sample_start'],0); self.assertEqual(first['sample_end'],2400)
        self.assertEqual(first['consumed_samples'],2400); self.assertEqual(first['sample_rate_hz'],24000)
        self.assertEqual(first['input_item_id'],'input_one')
        self.assertFalse(first['trace_complete']); self.assertEqual(first['speculative_release'],'unknown')
        for record in records:
            self.assertEqual(record['schema'],'sophon.gateway.timing.v1')
            self.assertEqual(record['clock_domain'],'backend_monotonic')
            self.assertTrue(record['clock_origin'].startswith('process_'))
            self.assertTrue(record['ts_utc'].endswith('+00:00'))
            self.assertNotIn('transcript',record)

    async def test_first_write_observed_after_send_return_not_construction(self):
        session = self.session; entered,release=asyncio.Event(),asyncio.Event()
        send = session.ws.send
        async def held(raw):
            if json.loads(raw)['type']=='response.output_audio.delta':
                entered.set(); await release.wait()
            await send(raw)
        session.ws.send=held
        pump=asyncio.create_task(session._engine_events()); session.tasks.append(pump)
        session.engine.q.put_nowait(dict(t='audio',pcm=np.zeros(2400,np.float32),sr=24000))
        await asyncio.wait_for(entered.wait(),2)
        self.assertFalse(any(r['event']=='first_public_audio_send' for r in await self.records()))
        release.set()
        async with asyncio.timeout(2):
            while not any(r['event']=='first_public_audio_send' for r in await self.records()):
                await asyncio.sleep(0)
        self.assertEqual(sum(r['event']=='first_public_audio_send' for r in await self.records()),1)

    async def test_failed_send_never_becomes_first_success(self):
        from websockets.exceptions import ConnectionClosedOK
        async def failed(raw):
            if json.loads(raw)['type']=='response.output_audio.delta': raise ConnectionClosedOK(None,None)
        self.session.ws.send=failed
        pump=asyncio.create_task(self.session._engine_events()); self.session.tasks.append(pump)
        self.session.engine.q.put_nowait(dict(t='audio',pcm=np.ones(2400,np.float32),sr=24000))
        await asyncio.wait_for(pump,2)
        self.assertFalse(any(r['event']=='first_public_audio_send' for r in await self.records()))

    async def test_actual_asr_worker_stages_and_lock_retained_after_cancel(self):
        import threading
        entered,release=threading.Event(),threading.Event()
        def asr(pcm):
            entered.set()
            if not release.wait(4): raise RuntimeError('bounded ASR fixture expired')
            return 'PRIVATE synthetic caption'
        session=self.session; session.asr=asr
        session.cfg['audio']['input']['transcription']={'model':'synthetic'}
        session._user('input_one'); task=session._cut_user(np.ones(3200,np.float32))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait,2))
            records=await self.records()
            started=next(r for r in records if r['event']=='asr_worker_started')
            self.assertGreaterEqual(started['asr_queue_delay_ms'],0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
            self.assertTrue(session.asr_lock.locked())
            self.assertEqual(len(session._asr_workers),1)
        finally:
            release.set()
            async with asyncio.timeout(2):
                while session.asr_lock.locked(): await asyncio.sleep(0)
        records=await self.records()
        self.assertTrue(any(r['event']=='asr_cancelled' for r in records))
        returned=next(r for r in records if r['event']=='asr_worker_returned')
        self.assertGreaterEqual(returned['asr_worker_duration_ms'],0)
        self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_asr_completion_and_publication_remain_separate_payload_free_stages(self):
        session=self.session; session.asr=lambda pcm:'PRIVATE synthetic caption'
        session.cfg['audio']['input']['transcription']={'model':'synthetic'}
        session._user('input_one')
        task=session._cut_user(np.ones(3200,np.float32))
        await asyncio.wait_for(task,2)
        records=await self.records()
        events=[r['event'] for r in records]
        for event in ('asr_enqueued','asr_worker_started','asr_worker_returned',
                      'asr_result_observed','asr_transcript_published'):
            self.assertEqual(events.count(event),1)
        publication=next(r for r in records if r['event']=='asr_transcript_published')
        self.assertGreaterEqual(publication['asr_result_to_publication_ms'],0)
        self.assertNotIn('PRIVATE',self.path.read_text(encoding="utf-8"))

    async def test_empty_audio_has_no_first_write_and_early_audio_keeps_signed_overlap(self):
        session=self.session; session._user('input_one')
        pump=asyncio.create_task(session._engine_events()); session.tasks.append(pump)
        session.engine.q.put_nowait(dict(t='audio',rid='empty',pcm=np.zeros(0,np.float32),sr=24000))
        session.engine.q.put_nowait(dict(t='done',rid='empty'))
        async with asyncio.timeout(2):
            while session._native_responses.get('empty','not_retired') is not None: await asyncio.sleep(0)
        self.assertFalse(any(r['event']=='first_public_audio_send' for r in await self.records()))
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=2_000_000_000):
            session.engine.q.put_nowait(dict(t='audio',rid='early',pcm=np.ones(2400,np.float32),sr=24000))
            async with asyncio.timeout(2):
                while not any(e['type']=='response.output_audio.delta' for e in session.ws.events): await asyncio.sleep(0)
        with patch('live.sophon_live.s1_diagnostics.time.monotonic_ns',return_value=2_010_000_000):
            session._cut_user(np.ones(3200,np.float32))
        records=await self.records()
        endpoint=next(r for r in records if r['event']=='input_endpoint_detected')
        self.assertEqual(endpoint['gateway_endpoint_to_first_public_audio_send_ms'],-10.0)

class GatewayPolicyCliTests(unittest.TestCase):
    def test_policy_is_default_strict_and_cli_optin_only(self):
        from live.sophon_live import gateway
        for arguments,enabled in (([],False),(['--s1b-direct-readonly'],True)):
            with patch('sys.argv',['gateway',*arguments]),patch.object(gateway,'_main') as run:
                gateway.main()
            self.assertIs(run.call_args.args[0].s1b_direct_readonly,enabled)

    def test_invalid_timing_target_rejected_before_model_or_service_effects(self):
        from contextlib import redirect_stderr
        import io
        from live.sophon_live import gateway
        for arguments in (['--timing-file','relative'],['--timing-artifact-root','relative'],
                          ['--timing-file','relative','--timing-artifact-root','relative']):
            with patch('sys.argv',['gateway',*arguments]),patch.object(gateway,'_main') as run, \
                    redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as error:
                gateway.main()
            self.assertEqual(error.exception.code,2); run.assert_not_called()
