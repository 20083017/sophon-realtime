"""Offline dual-path transport checks; no deployment endpoints or model inference."""
import asyncio
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from live import mario_diagnostic_gateway as gateway
from live import mario_diagnostic_client as client
import test_mario_model_process as s1tests
import test_mario_s2_process as s2tests


class ContractTests(unittest.TestCase):
    def test_forced_mock_and_protocol_routing(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = s1tests.silent_wav(Path(tmp) / 'silence.wav')
            cfg = s1tests.config(wav)
            self.assertEqual(gateway.validate_config('s1', cfg), cfg)
            for mode in ('auto', 'real'):
                with self.assertRaises(gateway.core.DiagnosticError):
                    gateway.validate_config('s1', replace(cfg, mario_mode=mode))
            with self.assertRaises(gateway.core.DiagnosticError):
                gateway.validate_config('s2', cfg)

    def test_tool_name_is_visible_before_filter_without_arguments(self):
        event = {'type': 'response.function_call_arguments.done', 'name': 'mario_request',
                 'call_id': 'call_one', 'arguments': '{"task":"synthetic task"}'}
        summary = gateway.event_summary(event)
        self.assertEqual(summary['name'], 'mario_request')
        self.assertEqual(summary['call_id'], 'call_one')
        self.assertNotIn('arguments', summary)
        nested = gateway.event_summary({'type': 'response.output_item.done',
                                        'item': {'id': 'item_one', 'name': 'delegate'}})
        self.assertEqual(nested['item_name'], 'delegate')

    def test_frontend_ready_literal_loopback_only(self):
        valid = dict(schema=gateway.SCHEMA, host='127.0.0.1', port=12345, protocol='s1',
                     path='/v1/realtime', pid=123, parent_pid=1)
        self.assertEqual(client.ready_url(valid, 's1'), 'ws://127.0.0.1:12345/v1/realtime')
        for field, value in [('host', 'localhost'), ('port', 0), ('port', True),
                             ('path', '/v1/live/sessions'), ('protocol', 's2'), ('pid', 0)]:
            with self.subTest(field=field), self.assertRaises(gateway.core.DiagnosticError):
                client.ready_url(dict(valid, **{field: value}), 's1')



from contextlib import asynccontextmanager
from aiohttp import ClientSession, WSServerHandshakeError


async def wait_ready(path, timeout=8):
    async with asyncio.timeout(timeout):
        while not path.exists():
            await asyncio.sleep(.02)
    return json.loads(path.read_text(encoding='utf-8'))


class BindingTests(unittest.TestCase):
    def test_private_paths_and_selected_deployment_binding_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wav = s1tests.silent_wav(root / 'silence.wav')
            for protocol in ('s1', 's2'):
                cfg = (s1tests.config(wav, realtime_url='wss://fixture.invalid/v1/realtime',
                        test_loopback=False, insecure_test_tls=True, mario_base_url='https://fixture.invalid/v1') if protocol == 's1' else
                       s2tests.config(wav, live_url='wss://fixture.invalid/v1/live/sessions',
                        test_loopback=False, insecure_test_tls=True))
                config_path = root / (protocol + '.json')
                config_path.write_text(json.dumps(asdict(cfg)), encoding='utf-8')
                with self.assertRaises(gateway.core.DiagnosticError):
                    gateway.load_config(protocol, config_path)
                binding = root / 'binding.json'
                field = 'realtime_ws_url' if protocol == 's1' else 'live_ws_url'
                url = cfg.realtime_url if protocol == 's1' else cfg.live_url
                binding.write_text(json.dumps(dict(role='sophon-deployment', **{field: url})), encoding="utf-8")
                loaded = gateway.load_config(protocol, config_path, binding)
                self.assertFalse(loaded.connection_options()['ssl'].check_hostname)
                binding.write_text(json.dumps(dict(role='sophon-deployment', **{field: url + '/wrong'})), encoding="utf-8")
                with self.assertRaises(gateway.core.DiagnosticError):
                    gateway.load_config(protocol, config_path, binding)
            with self.assertRaises(gateway.core.DiagnosticError):
                gateway.core.private_path(ROOT / 'live' / '..' / 'live' / 'mario_diagnostic_gateway.py')


class InputTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        wav = s1tests.silent_wav(Path(self.tmp.name) / 'silence.wav')
        self.audio = gateway.core.replay.load_wav(wav)

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_input_rejects_prehandshake_pcm(self):
        source = gateway.FrontendInput(self.audio, 0)
        with self.assertRaisesRegex(gateway.core.DiagnosticError, 'before-handshake'):
            source.accept(self.audio.pcm)

    async def test_input_exact_fixture_tail_and_single_eof(self):
        source = gateway.FrontendInput(self.audio, .1)
        source.ready = True
        source.accept(self.audio.pcm)
        source.accept(bytes(4800))
        source.accept({'type': 'diagnostic.eof'})
        got = [x async for x in gateway.core.input_chunks(self.audio, .1, source.chunks())]
        self.assertEqual(got, [(self.audio.pcm, False), (bytes(4800), True)])
        for bad in (bytes(4800), {'type': 'diagnostic.eof'}):
            with self.assertRaises(gateway.core.DiagnosticError): source.accept(bad)

    async def test_input_rejects_changed_truncated_extended_and_forged_events(self):
        for bad in (bytes(4798), b'\x01\x00' * 2400, {'type': 'response.create'},
                    {'type': 'session.commentary.append'}, {'type': 'diagnostic.eof', 'extra': 1},
                    {'type': 'diagnostic.eof'}):
            source = gateway.FrontendInput(self.audio, 0)
            source.ready = True
            with self.subTest(bad=type(bad)), self.assertRaises(gateway.core.DiagnosticError):
                source.accept(bad)

    async def test_engine_source_validation_is_not_mocked(self):
        async def bad_source(values):
            for value in values: yield value
        for values in ([], [(b'x', False)], [(self.audio.pcm, True)],
                       [(self.audio.pcm, False), (b'', False)]):
            with self.assertRaises(gateway.core.DiagnosticError):
                _ = [x async for x in gateway.core.input_chunks(self.audio, 0, bad_source(values))]


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wav = s1tests.silent_wav(self.root / 'silence.wav')
        self.sequence = 0

    async def asyncTearDown(self):
        self.tmp.cleanup()

    @asynccontextmanager
    async def application(self, protocol, variant='success', trigger=None, **options):
        self.sequence += 1
        out = self.root / ('gateway' + str(self.sequence))
        peer = s1tests.sophon_peer(variant=variant, trigger=trigger) if protocol == 's1' else s2tests.peer(variant, trigger)
        async with peer as state:
            cfg = (s1tests.config(self.wav, realtime_url=state['url'], **options) if protocol == 's1'
                   else s2tests.config(self.wav, live_url=state['url'], **options))
            task = asyncio.create_task(gateway.serve(protocol, cfg, out))
            try:
                ready = await wait_ready(out / 'ready.json')
                yield cfg, state, out, ready, task
            finally:
                if not task.done(): task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def run_client(self, protocol, cfg, out):
        return await client.run(protocol, cfg, out / 'ready.json', out.parent / (out.name + '-client'))

    async def test_both_routes_duplicate_exactly_once_original_ids_and_private_evidence(self):
        for protocol in ('s1', 's2'):
            async with self.application(protocol, 'duplicate') as (cfg, state, out, ready, task):
                result = await self.run_client(protocol, cfg, out)
                await asyncio.wait_for(task, 10)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                self.assertIn(result['status'], ('completed-mock', 'observed-mock-roundtrip'), (result.get('error'), result.get('error_class'), result.get('transport_close_code'), private.get('error')))
                self.assertEqual(private['model_counts'], dict(availability_get=0, real_post=0, mock_post=1))
                self.assertEqual(private['cleanup_pending'], 0)
                self.assertEqual(state['connections'], 1)
                self.assertEqual(result['tool_dispatches'], 0)
                self.assertNotEqual(private['recognized_synthetic_transcripts'], private['proposed_tasks'])
                self.assertFalse((out / 'ready.json').exists())
                if protocol == 's1':
                    self.assertEqual(state['outputs'][0]['call_id'], 'call1')
                    self.assertEqual(state['creates'], 1)
                    self.assertEqual(private['duplicate_calls'], 1)
                    self.assertEqual(len(private['continuation_metadata']), 1)
                else:
                    self.assertEqual(state['terminals'][0]['delegation_id'], 'public_d1')
                    self.assertEqual(private['terminal_attempts'], 1)
                    self.assertEqual(private['duplicate_delegations'], 1)
                    self.assertEqual(private['native_attachment'], 'UNVERIFIED')
                self.assertNotIn('AAA=', json.dumps(private))
                self.assertNotIn('original fictional ASR', json.dumps(result))

    async def test_handshake_failure_retains_actual_reply_before_pcm(self):
        for protocol, variant in (('s1', 'bad-ack'), ('s2', 'missing-capability')):
            async with self.application(protocol, variant) as (cfg, state, out, ready, task):
                result = await self.run_client(protocol, cfg, out)
                await asyncio.wait_for(task, 10)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(result['input_sent_bytes'], 0)
                self.assertTrue(private['observed_handshakes'])
                self.assertEqual(private['model_counts']['mock_post'], 0)
                if protocol == 's2':
                    self.assertNotIn('query_evidence', private['observed_handshakes'][0]['session'])
                    self.assertEqual(state['audio_bytes'], 0)
                else:
                    self.assertEqual(private['observed_handshakes'][-1]['session']['tools'], [])
                    self.assertEqual(state['sent_audio_bytes'], 0)

    async def test_false_continuation_and_ack_do_not_claim_success(self):
        for protocol, variant in (('s1', 'unrelated-continuation'), ('s2', 'false-ack')):
            async with self.application(protocol, variant, post_wait_s=.15) as (cfg, state, out, ready, task):
                result = await self.run_client(protocol, cfg, out)
                await asyncio.wait_for(task, 10)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                self.assertNotIn(result['status'], ('completed-mock', 'observed-mock-roundtrip'))
                self.assertFalse(private['continuation_completed'] if protocol == 's1' else private['gateway_ack'])

    async def test_s2_invalid_query_never_posts_or_appends(self):
        async with self.application('s2', 'missing-query') as (cfg, state, out, ready, task):
            result = await self.run_client('s2', cfg, out)
            await asyncio.wait_for(task, 10)
            private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
            self.assertEqual(private['model_counts']['mock_post'], 0)
            self.assertEqual(state['terminals'], [])
            self.assertEqual(result['status'], 'failed')

    async def test_browser_query_wrongpath_and_second_frontend_rejected(self):
        async with self.application('s1', 'no-call', post_wait_s=.15) as (cfg, state, out, ready, task):
            url = client.ready_url(ready, 's1')
            async with ClientSession() as session:
                for target, headers, status in ((url, {'Origin': 'null'}, 403),
                        (url + '?x=1', {}, 403), (url.replace('/v1/realtime', '/v1/live/sessions'), {}, 404)):
                    with self.assertRaises(WSServerHandshakeError) as caught:
                        await session.ws_connect(target, headers=headers)
                    self.assertEqual(caught.exception.status, status)
                ws = await session.ws_connect(url)
                with self.assertRaises(WSServerHandshakeError) as caught:
                    await session.ws_connect(url)
                self.assertEqual(caught.exception.status, 409)
                await ws.close()
            await asyncio.wait_for(task, 10)
            self.assertLessEqual(state['connections'], 1)
            self.assertEqual(state['outputs'], [])

    async def test_frontend_disconnect_fences_before_model_publication_both_protocols(self):
        for protocol in ('s1', 's2'):
            async with self.application(protocol, 'no-call' if protocol == 's1' else 'no-delegation') as (cfg, state, out, ready, task):
                async with ClientSession() as session:
                    ws = await session.ws_connect(client.ready_url(ready, protocol))
                    async for msg in ws:
                        if msg.json()['type'] == 'diagnostic.ready': break
                    await ws.close()
                await asyncio.wait_for(task, 10)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                closed = json.loads((out / 'closed.json').read_text(encoding="utf-8"))
                self.assertIn(private['status'], ('failed', 'cancelled'))
                self.assertTrue(private['engine_task_closed'])
                self.assertEqual(closed['cleanup_pending'], 0)
                self.assertTrue(closed['frontend_closed'])
                self.assertEqual(state['outputs'] if protocol == 's1' else state['terminals'], [])
                await asyncio.wait_for(state['closed'].wait(), 2)

    async def test_engine_cancel_closes_owned_listener_and_socket(self):
        for protocol in ('s1', 's2'):
            async with self.application(protocol, 'no-call' if protocol == 's1' else 'no-delegation') as (cfg, state, out, ready, task):
                async with ClientSession() as session:
                    ws = await session.ws_connect(client.ready_url(ready, protocol))
                    async for msg in ws:
                        if msg.json()['type'] == 'diagnostic.ready': break
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    await ws.close()
                closed = json.loads((out / 'closed.json').read_text(encoding="utf-8"))
                self.assertEqual(closed['cleanup_pending'], 0)
                self.assertFalse((out / 'ready.json').exists())
                await asyncio.wait_for(state['closed'].wait(), 2)

    async def test_disconnect_during_actual_http_mock_fences_publication(self):
        for protocol in ('s1', 's2'):
            async with s2tests.controlled_mock(delay=.1) as mock:
                async with self.application(protocol) as (cfg, state, out, ready, task):
                    async with ClientSession() as session:
                        ws = await session.ws_connect(client.ready_url(ready, protocol))
                        async for msg in ws:
                            if msg.json()['type'] == 'diagnostic.ready': break
                        await ws.send_bytes(cfg.audio().pcm)
                        await asyncio.wait_for(mock['started'].wait(), 3)
                        await ws.close()
                    await asyncio.wait_for(task, 10)
                    private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                    self.assertEqual(private['model_counts']['mock_post'], 1)
                    self.assertEqual(private['cleanup_pending'], 0)
                    self.assertTrue(private['mock_listener_closed'])
                    self.assertTrue(private['model_http_closed'])
                    self.assertTrue(private['sophon_closed'])
                    self.assertEqual(state['outputs'] if protocol == 's1' else state['terminals'], [])
                    self.assertNotIn(private['status'], ('completed-mock', 'observed-mock-roundtrip'))

    async def test_upstream_cancel_during_actual_http_mock_fences_publication(self):
        for protocol in ('s1', 's2'):
            async with s2tests.controlled_mock(delay=.1) as mock:
                async with self.application(protocol, 'cancel', trigger=mock['started']) as (cfg, state, out, ready, task):
                    result = await self.run_client(protocol, cfg, out)
                    await asyncio.wait_for(task, 10)
                    private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                    self.assertEqual(private['cleanup_pending'], 0)
                    self.assertEqual(state['outputs'] if protocol == 's1' else state['terminals'], [])
                    self.assertEqual(result['status'], 'failed')

    async def test_bad_frontend_pcm_fails_without_forwarding(self):
        for protocol in ('s1', 's2'):
            async with self.application(protocol) as (cfg, state, out, ready, task):
                async with ClientSession() as session:
                    ws = await session.ws_connect(client.ready_url(ready, protocol))
                    async for msg in ws:
                        if msg.json()['type'] == 'diagnostic.ready': break
                    await ws.send_bytes(b'\x01\x00' * 2400)
                    async for msg in ws:
                        if msg.json()['type'] == 'diagnostic.result': break
                    await ws.close()
                await asyncio.wait_for(task, 10)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                self.assertEqual(private['error'], 'frontend-pcm-contract-mismatch')
                self.assertEqual(private['input_sent_bytes'], 0)
                self.assertEqual(private['model_counts']['mock_post'], 0)
                self.assertEqual(state['sent_audio_bytes'] if protocol == 's1' else state['audio_bytes'], 0)

    async def test_frontend_idle_after_handshake_hits_session_timeout(self):
        for protocol in ('s1', 's2'):
            async with self.application(protocol, session_s=1, lease_s=7, post_wait_s=2) as (cfg, state, out, ready, task):
                async with ClientSession() as session:
                    ws = await session.ws_connect(client.ready_url(ready, protocol))
                    async for msg in ws:
                        if msg.json()['type'] == 'diagnostic.result': break
                    await ws.close()
                await asyncio.wait_for(task, 5)
                private = json.loads((out / 'result.json').read_text(encoding="utf-8"))
                self.assertEqual(private['error'], 'session-or-transport-timeout')
                self.assertEqual(private['cleanup_pending'], 0)
                self.assertEqual(private['input_sent_bytes'], 0)
                self.assertEqual(private['model_counts']['mock_post'], 0)
                self.assertTrue(json.loads((out / 'closed.json').read_text(encoding="utf-8"))['listener_closed'])

    async def test_idle_lease_closes_without_upstream_or_frontend(self):
        cfg = s1tests.config(self.wav, session_s=1, lease_s=6.1)
        out = self.root / 'idle'
        task = asyncio.create_task(gateway.serve('s1', cfg, out))
        await wait_ready(out / 'ready.json')
        await asyncio.wait_for(task, 9)
        closed = json.loads((out / 'closed.json').read_text(encoding="utf-8"))
        self.assertFalse(closed['frontend_claimed'])
        self.assertTrue(closed['listener_closed'])
        self.assertFalse((out / 'result.json').exists())


class ProcessTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_actual_windows_processes_twice_per_protocol(self):
        base = os.environ.get('SOPHON_DUAL_PATH_TEST_EVIDENCE')
        temp = None if base else tempfile.TemporaryDirectory()
        root = (Path(tempfile.mkdtemp(dir=gateway.core.private_path(base), prefix='dual-path-'))
                if base else Path(temp.name))
        wav = s1tests.silent_wav(root / 'silence.wav')
        try:
            for protocol in ('s1', 's2'):
                for repeat in (1, 2):
                    name = protocol + '-' + str(repeat)
                    run = root / name
                    run.mkdir()
                    async with (s1tests.sophon_peer(variant='duplicate') if protocol == 's1' else s2tests.peer('duplicate')) as state:
                        cfg = (s1tests.config(wav, realtime_url=state['url']) if protocol == 's1'
                               else s2tests.config(wav, live_url=state['url']))
                        config_path = run / 'config.json'
                        config_path.write_text(json.dumps(asdict(cfg)), encoding='utf-8')
                        gateway_out, client_out = run / 'gateway', run / 'client'
                        children = []
                        ready = None
                        with (run / 'gateway.log').open('wb') as gateway_log, (run / 'client.log').open('wb') as client_log:
                            try:
                                gp = await asyncio.create_subprocess_exec(sys.executable, '-I',
                                    str(ROOT / 'live/mario_diagnostic_gateway.py'), '--serve', '--protocol', protocol,
                                    '--config', str(config_path), '--out', str(gateway_out),
                                    stdout=gateway_log, stderr=gateway_log, cwd=str(ROOT))
                                children.append(gp)
                                ready = await wait_ready(gateway_out / 'ready.json')
                                self.assertTrue(ready['pid'] == gp.pid or sys.platform == 'win32' and ready['parent_pid'] == gp.pid)
                                cp = await asyncio.create_subprocess_exec(sys.executable, '-I',
                                    str(ROOT / 'live/mario_diagnostic_client.py'), '--connect', '--protocol', protocol,
                                    '--config', str(config_path), '--ready', str(gateway_out / 'ready.json'),
                                    '--out', str(client_out), stdout=client_log, stderr=client_log, cwd=str(ROOT))
                                children.append(cp)
                                await wait_ready(client_out / 'started.json')
                                self.assertNotEqual(cp.pid, gp.pid)
                                self.assertEqual(await asyncio.wait_for(cp.wait(), 30), 0, str(run))
                                self.assertEqual(await asyncio.wait_for(gp.wait(), 30), 0, str(run))
                                gr = json.loads((gateway_out / 'result.json').read_text(encoding="utf-8"))
                                cr = json.loads((client_out / 'result.json').read_text(encoding="utf-8"))
                                self.assertTrue(cr['pid'] == cp.pid or sys.platform == 'win32' and cr['parent_pid'] == cp.pid)
                                self.assertEqual(cr['gateway_pid'], ready['pid'])
                                self.assertEqual(gr['gateway_pid'], ready['pid'])
                                self.assertNotEqual(cr['pid'], ready['pid'])
                                self.assertFalse(s1tests.pid_alive(cr['pid']))
                                self.assertFalse(s1tests.pid_alive(ready['pid']))
                                self.assertEqual(gr['model_counts'], dict(availability_get=0, real_post=0, mock_post=1))
                                self.assertEqual(gr['cleanup_pending'], 0)
                                self.assertEqual(cr['cleanup_pending'], 0)
                                self.assertTrue(cr['websocket_closed'])
                                self.assertTrue(cr['eof_sent'])
                                self.assertEqual(state['connections'], 1)
                                if protocol == 's1':
                                    self.assertEqual(len(state['outputs']), 1)
                                    self.assertEqual(state['outputs'][0]['call_id'], 'call1')
                                    self.assertEqual(state['creates'], 1)
                                    self.assertEqual(gr['continuation_metadata'][0]['diagnostic_correlation'],
                                        gr['returned_continuation_metadata'][0]['diagnostic_correlation'])
                                else:
                                    self.assertEqual(len(state['terminals']), 1)
                                    self.assertEqual(state['terminals'][0]['delegation_id'], 'public_d1')
                                    self.assertTrue(gr['gateway_ack'])
                                with self.assertRaises(OSError):
                                    await asyncio.wait_for(asyncio.open_connection('127.0.0.1', ready['port']), 1)
                                self.assertFalse((gateway_out / 'ready.json').exists())
                                self.assertTrue(json.loads((gateway_out / 'closed.json').read_text(encoding="utf-8"))['listener_closed'])
                                core_receipt = dict(protocol=protocol, repeat=repeat, synthetic_upstream=True,
                                    platform=sys.platform, python=sys.version, executable=sys.executable,
                                    parent_pid=os.getpid(), gateway_launcher_pid=gp.pid, client_launcher_pid=cp.pid,
                                    gateway_pid=ready['pid'], client_pid=cr['pid'],
                                    gateway_exit=gp.returncode, client_exit=cp.returncode,
                                    both_children_exited=True, listener_probe_refused=True, status=gr['status'])
                                (run / 'process-evidence.json').write_text(json.dumps(core_receipt, indent=2), encoding='utf-8')
                            finally:
                                # venv redirectors can outlive/leave an executing Python child.
                                owned = []
                                if ready is not None:
                                    owned.append(ready['pid'])
                                if (client_out / 'started.json').exists():
                                    owned.append(json.loads((client_out / 'started.json').read_text(encoding="utf-8"))['pid'])
                                for pid in owned:
                                    if s1tests.pid_alive(pid):
                                        os.kill(pid, 15)
                                for proc in children:
                                    if proc.returncode is None:
                                        proc.kill()
                                    await asyncio.wait_for(proc.wait(), 5)
        finally:
            if not base:
                temp.cleanup()


if __name__ == '__main__':
    unittest.main()
