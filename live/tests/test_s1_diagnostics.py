"""Private application evidence only; no models, external services or payloads."""
import asyncio
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from live.sophon_live.s1_diagnostics import (
    ApplicationDiagnostics, DiagnosticsError, result_fields, validate_target,
)
from live.sophon_live.s1_routes import RouteResult, RouteSession


class TargetTests(unittest.TestCase):
    def test_validation_has_no_writes_and_rejects_existing_or_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            target = root / 'evidence.jsonl'
            validate_target(str(root), str(target))
            self.assertEqual(list(root.iterdir()), [])
            for value in ('relative.jsonl', str(root / '..' / 'escape.jsonl'), str(root.parent / 'escape.jsonl')):
                with self.subTest(value=value), self.assertRaises(DiagnosticsError):
                    validate_target(str(root), value)
            target.write_text('untouched', encoding="utf-8")
            with self.assertRaises(DiagnosticsError): validate_target(str(root), str(target))
            self.assertEqual(target.read_text(encoding="utf-8"), 'untouched')

    def test_linked_ancestor_rejected_before_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / 'real').mkdir()
            link = root / 'linked'
            try: link.symlink_to(root / 'real', target_is_directory=True)
            except OSError: self.skipTest('local symlink privilege unavailable; Linux acceptance required')
            with self.assertRaises(DiagnosticsError): validate_target(str(root), str(link / 'out.jsonl'))
            self.assertEqual(list((root / 'real').iterdir()), [])


class WriterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name).resolve()
        self.path = self.root / 'application.jsonl'
        self.sink = await ApplicationDiagnostics.open(str(self.root), str(self.path))

    async def asyncTearDown(self):
        await self.sink.close()
        self.assertTrue(self.sink.task.done())
        self.directory.cleanup()

    def records(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    async def test_order_clock_privacy_and_single_terminal(self):
        observer = self.sink.session()
        observer.bind('sess_fixture')
        observer.emit('tool_call_proposed', input_id='input_one', call_id='call_one', tool_name='switch_script')
        await observer.close()
        await observer.close()
        records = self.records()
        self.assertEqual([r['event_seq'] for r in records], [1, 2])
        self.assertEqual([r['event'] for r in records], ['tool_call_proposed', 'application_session_closed'])
        for record in records:
            self.assertEqual(record['schema'], 'sophon.s1.application-observation.v3')
            self.assertEqual(record['identity_scope'], 'gateway_session_input_call_aliases_not_native')
            self.assertEqual(record['clock_domain'], 'backend_monotonic')
            self.assertTrue(record['clock_origin'].startswith('process_'))
            self.assertEqual(record['mono_ms'], round(record['mono_ms'], 3))
            self.assertTrue(record['ts_utc'].endswith('+00:00'))
            for key in ('turn_id', 'generation_id', 'delivery_id'): self.assertIsNone(record[key])
            self.assertEqual(record['speculative_release'], 'unknown')
            self.assertFalse(record['trace_complete'])
        self.assertTrue(records[-1]['diagnostics_complete'])
        self.assertEqual(records[-1]['diagnostics_dropped'], 0)

    async def test_immediate_failure_is_bounded_first_wins_and_terminal_retains_it(self):
        from live.sophon_live.s1_failures import FailureCategory, FAILURE_CATEGORIES
        self.assertEqual(FAILURE_CATEGORIES, frozenset(c.value for c in FailureCategory))
        observer = self.sink.session(); observer.bind('sess_fixture')
        observer.failure('asr_readiness_timeout')
        observer.failure('application_failure')
        await asyncio.wait_for(self.sink.queue.join(), 2)
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['event'], 'session_failure')
        self.assertEqual(records[0]['failure_category'], 'asr_readiness_timeout')
        await observer.close(); await observer.close()
        records = self.records()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[-1]['failure_category'], 'asr_readiness_timeout')
        self.assertFalse(records[-1]['diagnostics_complete'])
        self.assertEqual(records[-1]['diagnostics_error_codes'], ['session_failure'])

    async def test_every_failure_category_is_closed_and_keeps_dual_clock_identity_contract(self):
        from live.sophon_live.s1_failures import FAILURE_CATEGORIES
        self.assertEqual(FAILURE_CATEGORIES, frozenset(('allowance_exhausted', 'input_endpoint_timeout',
            'asr_readiness_timeout', 'script_guard_rejected', 'upstream_closed', 'client_disconnected',
            'session_timeout', 'cancelled', 'application_failure', 'upstream_rejected')))
        for index, category in enumerate(sorted(FAILURE_CATEGORIES)):
            observer=self.sink.session(); observer.bind('sess_'+str(index))
            observer.failure(category); await observer.close()
        records=self.records()
        self.assertEqual(len(records), 20)
        for immediate, terminal in zip(records[::2], records[1::2]):
            self.assertEqual(immediate['event'], 'session_failure')
            self.assertEqual(terminal['event'], 'application_session_closed')
            self.assertEqual(immediate['failure_category'], terminal['failure_category'])
            self.assertEqual(immediate['clock_origin'], terminal['clock_origin'])
            self.assertEqual(immediate['clock_domain'], 'backend_monotonic')
            self.assertLessEqual(immediate['mono_ms'], terminal['mono_ms'])
            self.assertTrue(immediate['ts_utc'].endswith('+00:00'))
            for key in ('input_id','turn_id','generation_id','delivery_id'):
                self.assertIsNone(immediate[key])
            self.assertFalse(immediate['trace_complete'])
            self.assertEqual(immediate['speculative_release'], 'unknown')
            self.assertFalse(terminal['diagnostics_complete'])

    async def test_unknown_failure_category_is_rejected_not_copied(self):
        observer = self.sink.session(); observer.bind('sess_fixture')
        observer.failure('PRIVATE https://secret.invalid/transcript')
        observer.emit('session_failure', failure_category='PRIVATE')
        observer.emit('tool_call_proposed', failure_category='application_failure')
        await observer.close()
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertIsNone(records[-1]['failure_category'])
        self.assertEqual(records[-1]['diagnostics_error_codes'], ['invalid_observation'])
        self.assertNotIn('PRIVATE', self.path.read_text(encoding="utf-8"))

    async def test_queue_overflow_is_incomplete_not_a_game_exception(self):
        observer = self.sink.session(); observer.bind('sess_fixture')
        for _ in range(self.sink.queue.maxsize + 2): observer.emit('tool_call_proposed')
        await observer.close()
        terminal = self.records()[-1]
        self.assertFalse(terminal['diagnostics_complete'])
        self.assertGreater(terminal['diagnostics_dropped'], 0)

    async def test_write_failure_never_leaves_complete_terminal(self):
        observer = self.sink.session(); observer.bind('sess_fixture')
        with patch.object(self.sink, '_write_line', side_effect=OSError('PRIVATE_ERROR')):
            observer.emit('tool_call_proposed')
            await observer.close()
        self.assertFalse(observer.complete)
        self.assertNotIn('PRIVATE_ERROR', self.path.read_text(encoding="utf-8"))
        self.assertFalse(any(r.get('diagnostics_complete') for r in self.records()))

    async def test_exclusive_owned_file_and_posix_mode(self):
        with self.assertRaises((DiagnosticsError, OSError)):
            await ApplicationDiagnostics.open(str(self.root), str(self.path))
        if os.name != 'nt': self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    async def test_result_allowlist_uses_actual_route_result_only(self):
        route = RouteSession('s1_b', 'sess_fixture')
        try:
            switched = await route.execute('switch', 'switch_script', {'target_script':'Script_4'}, input_id='input_one')
            self.assertEqual(result_fields(switched), dict(operation_state='completed', script_after='Script_4', result_status='switched', skill_result=None,
                context_delivery='function_call_output', context_revision=1))
            skill = await route.execute('skill', 'mario_skill', {'skill':'vehicle_query','params':{'vehicle_id':'DEMO_CAR'}}, input_id='input_one')
            fields = result_fields(skill)
            self.assertEqual(fields['skill_result'], dict(source='synthetic_fixture', synthetic=True, vehicle_id='DEMO_CAR', available=True, seats=4))
            for output in ('PRIVATE TEXT', json.dumps(dict(schema='sophon.s1.result.v1',status='skill',context={'current_script':'Script_4'},result={'private':'secret'},error=None))):
                bad = RouteResult(output, 'PRIVATE INSTRUCTIONS', False, 'completed', 0, 0, 0, 0)
                self.assertIsNone(result_fields(bad))
            self.assertIsNone(result_fields(object()))
        finally: await route.close()

    async def test_event_and_size_caps_cannot_claim_complete(self):
        from live.sophon_live import s1_diagnostics as module
        observer=self.sink.session(); observer.bind('sess_fixture')
        with patch.object(module,'MAX_EVENTS',11):
            observer.emit('tool_call_proposed'); observer.emit('tool_call_proposed')
            await observer.close()
        self.assertIn('event_limit',self.records()[-1]['diagnostics_error_codes'])
        other=self.sink.session(); other.bind('sess_other')
        with patch.object(module,'MAX_EVENT_BYTES',10):
            other.emit('tool_call_proposed')
            await other.close()
        self.assertFalse(other.complete)

    async def test_cancelled_close_waits_for_owned_writer_and_flushes(self):
        import threading
        entered=threading.Event(); release=threading.Event()
        original=self.sink._write_line
        def held(data):
            entered.set()
            if not release.wait(3): raise OSError('bounded fixture wait expired')
            original(data)
        observer=self.sink.session(); observer.bind('sess_fixture')
        started=asyncio.Event(); finish=self.sink.finish
        async def marked(value):
            started.set(); await finish(value)
        with patch.object(self.sink,'_write_line',side_effect=held), patch.object(self.sink,'finish',side_effect=marked):
            observer.emit('tool_call_proposed')
            self.assertTrue(await asyncio.to_thread(entered.wait,2))
            closing=asyncio.create_task(observer.close()); await started.wait()
            closing.cancel(); release.set()
            with self.assertRaises(asyncio.CancelledError): await closing
        await self.sink.close()
        self.assertTrue(self.sink.task.done()); self.assertTrue(self.sink.stream.closed)
        self.assertEqual(self.records()[-1]['event'],'application_session_closed')
        self.assertEqual(sum(r['event']=='application_session_closed' for r in self.records()),1)

    async def test_fsync_failure_rolls_back_terminal_success(self):
        observer=self.sink.session(); observer.bind('sess_fixture')
        with patch('live.sophon_live.s1_diagnostics.os.fsync',side_effect=OSError('PRIVATE')):
            await observer.close()
        self.assertFalse(observer.complete)
        self.assertEqual(self.path.read_bytes(),b'')

    async def test_windows_private_dacl_is_protected_owner_only(self):
        if os.name != 'nt': self.skipTest('Windows DACL only; POSIX mode tested separately')
        import ctypes
        from ctypes import wintypes
        advapi=ctypes.WinDLL('advapi32',use_last_error=True)
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        get=advapi.GetNamedSecurityInfoW
        get.argtypes=[wintypes.LPWSTR,wintypes.DWORD,wintypes.DWORD,
            ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(wintypes.LPVOID)]
        get.restype=wintypes.DWORD
        convert=advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
        convert.argtypes=[wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(wintypes.LPWSTR),ctypes.c_void_p]
        convert.restype=wintypes.BOOL
        kernel.LocalFree.argtypes=[wintypes.LPVOID]
        descriptor=wintypes.LPVOID(); text=wintypes.LPWSTR()
        try:
            self.assertEqual(get(str(self.path),1,4,None,None,None,None,ctypes.byref(descriptor)),0)
            self.assertTrue(convert(descriptor,1,4,ctypes.byref(text),None))
            self.assertEqual(text.value,'D:P(A;;FA;;;OW)')
        finally:
            if text: kernel.LocalFree(text)
            if descriptor: kernel.LocalFree(descriptor)


class WindowsTargetTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt', 'Windows junction/ADS/device-path checks')
    def test_junction_and_reserved_paths_rejected_before_writes(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); real=root/'real'; real.mkdir(); link=root/'junction'
            result=subprocess.run(['cmd','/c','mklink','/J',str(link),str(real)],capture_output=True,timeout=5,check=False)
            self.assertEqual(result.returncode,0)
            try:
                with self.assertRaises(DiagnosticsError): validate_target(str(root),str(link/'out.jsonl'))
                self.assertEqual(list(real.iterdir()),[])
            finally: link.rmdir()
            for name in ('CON','NUL.jsonl','out.jsonl:stream','out.jsonl.'):
                with self.subTest(name=name), self.assertRaises(DiagnosticsError): validate_target(str(root),str(root/name))


class ResultContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_revision_script_fields_and_envelope_are_from_executor_only(self):
        from dataclasses import replace
        route=RouteSession('s1_b','sess_fixture'); self.addAsyncCleanup(route.close)
        result=await route.execute('switch','switch_script',{'target_script':'Script_4'},input_id='one')
        for key,value in [('revision',True),('revision',2),('generation',False),
                          ('script',{'logic':'PRIVATE altered'}),('fields',{'vehicle_id':'PRIVATE'})]:
            body=json.loads(result.output); body['context'][key]=value
            self.assertIsNone(result_fields(replace(result,output=json.dumps(body))))
        self.assertIsNone(result_fields(replace(result,revision=True)))
        self.assertIsNone(result_fields(replace(result,generation=False)))
        for key,value in [('result',{'private':'PRIVATE'}),('error','PRIVATE')]:
            body=json.loads(result.output); body[key]=value
            self.assertIsNone(result_fields(replace(result,output=json.dumps(body))))

    async def test_v3_rejects_unbound_context_metadata_and_old_context_ack_event(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); path=root/'observations.jsonl'
            sink=await ApplicationDiagnostics.open(str(root),str(path))
            try:
                observer=sink.session(); observer.bind('sess_fixture')
                for fields in ({'context_revision':1}, {'context_delivery':'function_call_output'},
                    {'context_delivery':'function_call_output','context_revision':True},
                    {'context_delivery':'instructions','context_revision':1}):
                    observer.emit('tool_execution_completed',**fields)
                observer.emit('tool_call_proposed',context_delivery='function_call_output',context_revision=1)
                observer.emit('context_update_completed')
                await observer.close()
                records=[json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(len(records),1)
                self.assertFalse(records[-1]['diagnostics_complete'])
                self.assertEqual(records[-1]['diagnostics_error_codes'],['invalid_observation'])
                self.assertIsNone(records[-1]['context_delivery']); self.assertIsNone(records[-1]['context_revision'])
            finally: await sink.close()


class DirectEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_v4_direct_result_receipt_and_optional_failed_asr_without_private_payload(self):
        from live.tests.test_s1b_direct_readonly import DirectApplicationTests, ARGS
        from live.sophon_live.s1_application import S1ApplicationSession
        from live.tests.test_s1_application import Peer
        from live.sophon_live.s1_policy import DIRECT_POLICY, DIRECT_RESULT_SCHEMA
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); path=root/'direct.jsonl'
            sink=await ApplicationDiagnostics.open(str(root),str(path))
            observation=sink.session()
            route=RouteSession('s1_b','sess_direct',s1b_direct_readonly=True)
            browser,upstream=Peer(),Peer()
            session=S1ApplicationSession(browser,upstream,'s1_b',lambda *args:route,diagnostics=observation)
            try:
                await session.on_upstream(dict(type='session.created',session={'id':'sess_direct'}))
                await session.on_upstream(dict(type='session.updated',session={'tool_execution_policy':DIRECT_POLICY}))
                await session.on_upstream(dict(type='input_audio_buffer.speech_started',item_id='input_one'))
                session.tasks.append(asyncio.create_task(session.execute_tools()))
                await session.on_upstream(dict(type='response.function_call_arguments.done',call_id='one',
                    name='mario_skill',arguments=json.dumps(ARGS),input_item_id='input_one'))
                await DirectApplicationTests.wait_sent(self,upstream,2)
                await session.on_upstream(dict(type='conversation.item.created',item=upstream.sent[0]['item']))
                await session.on_upstream(dict(type='conversation.item.input_audio_transcription.failed',
                    item_id='input_one',error={'message':'PRIVATE diagnostic payload'}))
                async with asyncio.timeout(2):
                    while session.pending_results: await asyncio.sleep(0)
            finally:
                await session.close(); await sink.close()
            records=[json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(records[-1]['diagnostics_complete'])
            self.assertTrue(all(r['schema']=='sophon.s1.application-observation.v4' for r in records))
            self.assertTrue(all(r['tool_execution_policy']==DIRECT_POLICY for r in records))
            accepted=[r for r in records if r['event']=='tool_result_accepted']
            self.assertEqual(len(accepted),1)
            self.assertEqual(accepted[0]['context_revision'],1)
            self.assertEqual(accepted[0]['script_after'],'Script_1')
            self.assertEqual(accepted[0]['result_schema'],DIRECT_RESULT_SCHEMA)
            self.assertEqual(accepted[0]['skill_result']['seats'],4)
            asr=next(r for r in records if r['event']=='asr_observation_failed')
            self.assertEqual(asr['input_id'],'input_one'); self.assertEqual(asr['asr_observation'],'unavailable')
            self.assertNotIn('PRIVATE',path.read_text(encoding="utf-8"))

    async def test_direct_and_legacy_result_schemas_cannot_exchange_script_policy(self):
        from dataclasses import replace
        direct=RouteSession('s1_b','sess_direct',s1b_direct_readonly=True)
        legacy=RouteSession('s1_b','sess_legacy')
        self.addAsyncCleanup(direct.close); self.addAsyncCleanup(legacy.close)
        result=await direct.execute('one','mario_skill',{'skill':'vehicle_query',
            'params':{'vehicle_id':'DEMO_CAR'}},input_id='input_one')
        value=json.loads(result.output); value['schema']='sophon.s1.result.v1'; value.pop('tool_execution_policy')
        self.assertIsNone(result_fields(replace(result,output=json.dumps(value))))
        old=await legacy.execute('one','switch_script',{'target_script':'Script_4'},input_id='input_one')
        self.assertEqual(json.loads(old.output)['schema'],'sophon.s1.result.v1')
        self.assertNotIn('tool_execution_policy',result_fields(old))
