"""Windows-local model diagnostic tests. Never contact external endpoints."""
import asyncio
from dataclasses import replace
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'mario_model_process.py'
spec = importlib.util.spec_from_file_location('mario_model_process_test', SOURCE)
diag = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = diag
spec.loader.exec_module(diag)


def event(kind, **fields):
    return dict(type=kind, **fields)


def call(**fields):
    value = dict(call_id='call1', response_id='response1', item_id='function1',
                 name='mario_request', arguments=json.dumps({'task': 'generated diagnostic task'}))
    value.update(fields)
    return event('response.function_call_arguments.done', **value)


def user(coord, text='original fictional ASR', item='user1'):
    coord.observe(event('input_audio_buffer.speech_started', item_id=item))
    coord.observe(event('input_audio_buffer.speech_stopped', item_id=item))
    coord.observe(event('conversation.item.input_audio_transcription.completed',
                        item_id=item, content_index=0, transcript=text))


class SelectionTests(unittest.TestCase):
    def test_original_query_and_task_are_distinct_and_reserved_once(self):
        coord = diag.Coordinator()
        user(coord)
        coord.observe(call())
        job = coord.reserve()
        self.assertEqual(job.original_asr, 'original fictional ASR')
        self.assertEqual(job.task, 'generated diagnostic task')
        self.assertEqual(job.call_id, 'call1')
        coord.observe(call())
        self.assertIsNone(coord.reserve())
        self.assertTrue(coord.valid(job))

    def test_call_waits_for_completed_stopped_original_asr(self):
        coord = diag.Coordinator()
        coord.observe(event('input_audio_buffer.speech_started', item_id='user1'))
        coord.observe(call())
        self.assertIsNone(coord.reserve())
        coord.observe(event('conversation.item.input_audio_transcription.completed',
                            item_id='user1', content_index=0, transcript='original'))
        self.assertIsNone(coord.reserve())
        coord.observe(event('input_audio_buffer.speech_stopped', item_id='user1'))
        self.assertEqual(coord.reserve().original_asr, 'original')

    def test_missing_asr_and_unowned_call_never_dispatch(self):
        coord = diag.Coordinator()
        coord.observe(call())
        user(coord)
        self.assertIsNone(coord.reserve())

    def test_conflicting_call_and_transcript_rejected(self):
        for conflict in (call(arguments='{"task":"changed"}'), call(call_id='call2'),
                         event('conversation.item.input_audio_transcription.completed',
                               item_id='user1', content_index=0, transcript='changed')):
            with self.subTest(kind=conflict['type']):
                coord = diag.Coordinator()
                user(coord)
                coord.observe(call())
                job = coord.reserve()
                with self.assertRaises(diag.DiagnosticError):
                    coord.observe(conflict)
                self.assertFalse(coord.valid(job))

    def test_new_asr_and_cancellation_fence_stale_reply(self):
        for stale in (event('input_audio_buffer.speech_started', item_id='user2'),
                      event('response.cancelled', response_id='response1'),
                      event('response.done', response={'id': 'response1', 'status': 'cancelled'}),
                      event('conversation.item.deleted', item_id='user1')):
            coord = diag.Coordinator()
            user(coord)
            coord.observe(call())
            job = coord.reserve()
            coord.observe(stale)
            self.assertFalse(coord.valid(job))

    def test_multiple_original_candidates_are_never_replaced_by_latest_asr(self):
        coord = diag.Coordinator()
        user(coord, text='first original', item='user1')
        user(coord, text='second original', item='user2')
        coord.observe(call())
        self.assertIsNone(coord.reserve())

    def test_cancellation_before_call_permanently_fences_single_fixture(self):
        for cancelled in (event('response.cancelled', response_id='response1'),
                          event('response.done', response={'id': 'response1', 'status': 'cancelled'})):
            coord = diag.Coordinator()
            user(coord)
            coord.observe(cancelled)
            coord.observe(call())
            self.assertIsNone(coord.reserve())

    def test_strict_arguments(self):
        for args in ('{"task":"x","task":"y"}', '{"task":""}', '{"query":"x"}',
                     '{"task":NaN}', '{"task":"' + 'x' * 4097 + '"}'):
            coord = diag.Coordinator()
            user(coord)
            with self.assertRaises(diag.DiagnosticError):
                coord.observe(call(arguments=args))


class ReplyTests(unittest.TestCase):
    def test_strict_completion_parser(self):
        good = diag.mock_envelope()
        self.assertTrue(diag.parse_completion(good).response)
        for data in ({}, {'choices': []}, diag.mock_envelope(content='not JSON'),
                     diag.mock_envelope(finish='length'),
                     diag.mock_envelope(content='{"response":"x","actions":[{"skill":"script_jump","params":{"target_script":"diagnostic"}}]}'),
                     diag.mock_envelope(content='{"response":"x","actions":[],"response":"y"}')):
            with self.subTest(data=data):
                with self.assertRaises(diag.DiagnosticError):
                    diag.parse_completion(data)




from contextlib import asynccontextmanager
import wave
from aiohttp import ClientSession, web


def silent_wav(path):
    with wave.open(str(path), 'wb') as output:
        output.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        output.writeframes(bytes(4800))
    return path


def config(wav, **values):
    defaults = dict(realtime_url='ws://127.0.0.1:1/v1/realtime',
                    mario_base_url='http://127.0.0.1:1/v1', mario_model='fixture-model',
                    fixture_wav=str(wav), test_loopback=True, mario_mode='mock',
                    session_s=8, lease_s=16, tail_s=0, post_wait_s=2)
    defaults.update(values)
    return diag.Config(**defaults).validate()


@asynccontextmanager
async def http_model(*, get_status=200, post_status=200, get_delay=0, post_delay=0,
                     envelope=None, uncertain=False, invalid_json=False):
    state = {'gets': 0, 'posts': [], 'started': asyncio.Event()}
    async def models(request):
        state['gets'] += 1
        await asyncio.sleep(get_delay)
        return web.json_response({'data': [{'id': 'fixture-model'}]}, status=get_status)
    async def completion(request):
        state['posts'].append(await request.json())
        state['started'].set()
        if uncertain:
            request.transport.close()
            return web.Response()
        await asyncio.sleep(post_delay)
        if invalid_json:
            return web.Response(text='malformed JSON')
        return web.json_response(diag.mock_envelope() if envelope is None else envelope, status=post_status)
    app = web.Application()
    app.router.add_get('/v1/models', models)
    app.router.add_post('/v1/chat/completions', completion)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=.3)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    state['base'] = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/v1'
    try:
        yield state
    finally:
        await runner.cleanup()


class HTTPTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = silent_wav(Path(self.tmp.name) / 'silence.wav')
        coord = diag.Coordinator()
        user(coord)
        coord.observe(call())
        self.job = coord.reserve()

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_forced_mock_never_contacts_configured_model(self):
        async with http_model() as upstream:
            async with diag.ModelClient(config(self.wav, mario_base_url=upstream['base'])) as model:
                await model.prepare()
                response = await model.complete(self.job)
                self.assertIn('MOCK', response.response)
                self.assertEqual(model.counts, {'availability_get': 0, 'real_post': 0, 'mock_post': 1})
                self.assertEqual(model.mode, 'mock')
                self.assertTrue(model.base.startswith('http://127.0.0.1:'))
            self.assertEqual(upstream['gets'], 0)
            self.assertEqual(upstream['posts'], [])
            self.assertTrue(model.session.closed)

    async def test_auto_success_sends_separate_asr_and_task_once(self):
        async with http_model() as upstream:
            cfg = config(self.wav, mario_base_url=upstream['base'], mario_mode='auto')
            async with diag.ModelClient(cfg) as model:
                await model.prepare()
                await model.complete(self.job)
                self.assertEqual(model.mode, 'real')
                self.assertEqual(model.counts, {'availability_get': 1, 'real_post': 1, 'mock_post': 0})
            payload = upstream['posts'][0]
            self.assertEqual(json.loads(payload['messages'][1]['content']),
                             {'original_asr': self.job.original_asr, 'task': self.job.task})
            self.assertEqual(payload['max_tokens'], 1536)
            self.assertFalse(payload['stream'])

    async def test_auto_unreachable_and_timeout_are_labelled_mock(self):
        # A closed OS-selected port, not a remote destination or fixed service.
        import socket
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        cfg = config(self.wav, mario_mode='auto', mario_base_url=f'http://127.0.0.1:{port}/v1')
        async with diag.ModelClient(cfg) as model:
            await model.prepare()
            await model.complete(self.job)
            self.assertEqual(model.reason, 'availability-unreachable')
            self.assertEqual(model.counts['mock_post'], 1)
        async with http_model(get_delay=.12) as upstream:
            cfg = config(self.wav, mario_mode='auto', mario_base_url=upstream['base'], availability_timeout_s=.02)
            async with diag.ModelClient(cfg) as model:
                await model.prepare()
                self.assertEqual(model.reason, 'availability-timeout')
                await model.complete(self.job)
            self.assertEqual(len(upstream['posts']), 0)

    async def test_auth_and_schema_never_become_mock(self):
        for status in (401, 403, 302, 500):
            async with http_model(get_status=status) as upstream:
                cfg = config(self.wav, mario_mode='auto', mario_base_url=upstream['base'])
                async with diag.ModelClient(cfg) as model:
                    with self.assertRaisesRegex(diag.DiagnosticError, 'availability-http'):
                        await model.prepare()
                    self.assertNotEqual(model.mode, 'mock')
                    self.assertIsNone(model.runner)
        async with http_model() as upstream:
            cfg = config(self.wav, mario_mode='auto', mario_base_url=upstream['base'], mario_model='missing-model')
            async with diag.ModelClient(cfg) as model:
                with self.assertRaisesRegex(diag.DiagnosticError, 'schema'):
                    await model.prepare()
                self.assertIsNone(model.runner)

    async def test_post_uncertain_timeout_auth_malformed_never_fallback_or_retry(self):
        cases = [dict(uncertain=True), dict(post_delay=.15), dict(post_status=401),
                 dict(post_status=302), dict(invalid_json=True),
                 dict(envelope=diag.mock_envelope(finish='length')),
                 dict(envelope=diag.mock_envelope(content='{"response":"x","actions":[{}]}'))]
        for options in cases:
            with self.subTest(options=options):
                async with http_model(**options) as upstream:
                    cfg = config(self.wav, mario_mode='auto', mario_base_url=upstream['base'], model_timeout_s=.04)
                    async with diag.ModelClient(cfg) as model:
                        await model.prepare()
                        with self.assertRaises(diag.DiagnosticError):
                            await model.complete(self.job)
                        self.assertEqual(model.mode, 'real')
                        self.assertIsNone(model.runner)
                        self.assertEqual(model.counts['real_post'], 1)
                        self.assertEqual(model.counts['mock_post'], 0)
                    self.assertEqual(len(upstream['posts']), 1)

    async def test_tls_failure_not_fallback(self):
        async with http_model() as upstream:
            cfg = replace(config(self.wav), mario_mode='auto',
                          mario_base_url=upstream['base'].replace('http:', 'https:'))
            async with diag.ModelClient(cfg) as model:
                with self.assertRaisesRegex(diag.DiagnosticError, 'tls-error'):
                    await model.prepare()
                self.assertIsNone(model.runner)

    async def test_concurrency_one_and_cancellation_cleanup(self):
        async with http_model(post_delay=.2) as upstream:
            cfg = config(self.wav, mario_mode='real', mario_base_url=upstream['base'])
            async with diag.ModelClient(cfg) as model:
                await model.prepare()
                task = asyncio.create_task(model.complete(self.job))
                await asyncio.wait_for(upstream['started'].wait(), 1)
                with self.assertRaisesRegex(diag.DiagnosticError, 'concurrency'):
                    await model.complete(self.job)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertFalse(model.busy)
            self.assertTrue(model.session.closed)


@asynccontextmanager
async def sophon_peer(*, variant='success', trigger=None):
    state = {'connections': 0, 'sent_audio_bytes': 0, 'outputs': [], 'creates': 0,
             'closed': asyncio.Event(), 'call_sent': asyncio.Event()}
    async def handle(request):
        state['connections'] += 1
        ws = web.WebSocketResponse(max_msg_size=diag.MAX_MESSAGE)
        await ws.prepare(request)
        if request.path != '/v1/realtime':
            raise AssertionError('wrong protocol')
        await ws.send_json(event('session.created', session={'id': 'fixture-session'}))
        fired = False
        try:
            async for message in ws:
                if message.type != web.WSMsgType.TEXT:
                    break
                value = json.loads(message.data)
                kind = value['type']
                if kind == 'session.update':
                    state['update'] = value
                    ack = value['session'].copy()
                    if variant == 'bad-ack':
                        ack['tools'] = []
                    await ws.send_json(event('session.updated', session=ack))
                elif kind == 'input_audio_buffer.append':
                    import base64
                    state['sent_audio_bytes'] += len(base64.b64decode(value['audio']))
                    if fired:
                        continue
                    fired = True
                    if variant == 'disconnect':
                        await ws.close()
                        break
                    wire = [event('input_audio_buffer.speech_started', item_id='user1'),
                            event('input_audio_buffer.speech_stopped', item_id='user1')]
                    if variant != 'missing-asr':
                        wire.append(event('conversation.item.input_audio_transcription.completed',
                                          item_id='user1', content_index=0, transcript='original fictional ASR'))
                    if variant != 'no-call':
                        wire.append(call())
                    if variant == 'duplicate':
                        wire.append(call())
                    if variant == 'conflict':
                        wire.append(call(arguments='{"task":"changed"}'))
                    for ev in wire:
                        await ws.send_json(ev)
                    state['call_sent'].set()
                    if trigger is not None:
                        await asyncio.wait_for(trigger.wait(), 2)
                    if variant in ('cancel', 'new-asr', 'late-disconnect'):
                        if variant == 'late-disconnect':
                            await ws.close()
                            break
                        await ws.send_json(event('response.cancelled', response_id='response1') if variant == 'cancel'
                                           else event('input_audio_buffer.speech_started', item_id='user2'))
                elif kind == 'conversation.item.create':
                    state['outputs'].append(value['item'])
                elif kind == 'response.create':
                    state['creates'] += 1
                    await ws.send_json(event('response.created', response={'id': 'continuation1', 'metadata': {} if variant == 'unrelated-continuation'
                                                         else value.get('response', {}).get('metadata', {})}))
                    await ws.send_json(event('response.output_audio.delta', response_id='continuation1', delta='AAA='))
                    await ws.send_json(event('response.done', response={'id': 'continuation1', 'status': 'completed'}))
        finally:
            state['closed'].set()
        return ws
    app = web.Application()
    app.router.add_get('/v1/realtime', handle)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=.3)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    state['url'] = f'ws://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/v1/realtime'
    try:
        yield state
    finally:
        await runner.cleanup()


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = silent_wav(Path(self.tmp.name) / 'silence.wav')

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def run_peer(self, peer, **options):
        cfg = config(self.wav, realtime_url=peer['url'], **options)
        result = await diag.run_diagnostic(cfg, cfg.audio())
        await asyncio.wait_for(peer['closed'].wait(), 1)
        self.assertEqual(result['cleanup_pending'], 0)
        self.assertTrue(result['sophon_closed'])
        self.assertTrue(result['model_http_closed'])
        self.assertTrue(result['mock_listener_closed'])
        self.assertEqual(result['upstream_connections'], 1)
        self.assertEqual(peer['connections'], 1)
        return result

    async def test_real_coordinator_http_success_and_duplicate_correlation(self):
        async with http_model() as model:
            async with sophon_peer(variant='duplicate') as peer:
                result = await self.run_peer(peer, mario_mode='real', mario_base_url=model['base'])
                self.assertEqual(result['status'], 'completed-real-model-api')
                self.assertEqual(result['duplicate_calls'], 1)
                self.assertEqual(result['function_outputs_sent'], 1)
                self.assertTrue(result['continuation_completed'])
                self.assertEqual(result['output_audio_bytes'], 2)
                self.assertEqual(peer['outputs'][0]['call_id'], 'call1')
                self.assertEqual(peer['outputs'][0]['type'], 'function_call_output')
                output = json.loads(peer['outputs'][0]['output'])
                self.assertEqual(output['mode'], 'real')
                self.assertFalse(output['mock'])
                self.assertEqual(output['actions'], [])
                self.assertEqual(peer['creates'], 1)
                self.assertEqual(peer['sent_audio_bytes'], 4800)
                self.assertNotEqual(result['correlation']['original_asr_sha256'], result['correlation']['task_sha256'])
                self.assertNotIn('original fictional ASR', json.dumps(result))
                self.assertNotIn(model['base'], json.dumps(result))
                payload = json.loads(model['posts'][0]['messages'][1]['content'])
                self.assertEqual(payload['original_asr'], 'original fictional ASR')
                self.assertEqual(payload['task'], 'generated diagnostic task')
                instructions = peer['update']['session']['instructions']
                self.assertNotEqual(instructions, diag.probe.session_update('P2', case_id='resolved_rear')['session']['instructions'])

    async def test_no_call_missing_asr_conflict_bad_ack_and_disconnect(self):
        for variant, status in [('no-call', 'no-call'), ('missing-asr', 'missing-original-asr'),
                                ('conflict', 'failed'), ('bad-ack', 'failed'), ('disconnect', 'failed')]:
            with self.subTest(variant=variant):
                async with sophon_peer(variant=variant) as peer:
                    result = await self.run_peer(peer)
                    self.assertEqual(result['status'], status)
                    self.assertEqual(peer['outputs'], [])
                    self.assertEqual(peer['creates'], 0)
                    self.assertEqual(result['model_counts']['real_post'], 0)
                    if variant == 'bad-ack':
                        self.assertEqual(peer['sent_audio_bytes'], 0)

    async def test_model_in_flight_cancellation_new_asr_and_disconnect_never_send_stale(self):
        for variant in ('cancel', 'new-asr', 'late-disconnect'):
            with self.subTest(variant=variant):
                async with http_model(post_delay=.2) as model:
                    async with sophon_peer(variant=variant, trigger=model['started']) as peer:
                        result = await self.run_peer(peer, mario_mode='real', mario_base_url=model['base'])
                        self.assertEqual(result['status'], 'failed')
                        self.assertEqual(len(model['posts']), 1)
                        self.assertEqual(peer['outputs'], [])
                        self.assertEqual(result['function_outputs_sent'], 0)
                        self.assertFalse(result['continuation_completed'])

    async def test_unrelated_response_cannot_complete_roundtrip(self):
        async with sophon_peer(variant='unrelated-continuation') as peer:
            result = await self.run_peer(peer, post_wait_s=1)
            self.assertEqual(result['function_outputs_sent'], 1)
            self.assertFalse(result['continuation_completed'])
            self.assertNotIn(result['status'], ('completed-mock', 'completed-real-model-api'))

    async def test_buffered_and_mid_send_cancellation_fence_publication(self):
        from unittest.mock import patch
        for variant in ('buffered', 'mid-send'):
            with self.subTest(variant=variant):
                queue = asyncio.Queue()
                queue.put_nowait(event('session.created', session={'id': 'fixture-session'}))
                sent = []
                fired = False
                class Wire:
                    async def recv(self):
                        return json.dumps(await queue.get())
                    async def send(self, raw):
                        nonlocal fired
                        value = json.loads(raw)
                        sent.append(value)
                        if value['type'] == 'session.update':
                            queue.put_nowait(event('session.updated', session=value['session']))
                        if value['type'] == 'input_audio_buffer.append' and not fired:
                            fired = True
                            for item in (event('input_audio_buffer.speech_started', item_id='user1'),
                                         event('input_audio_buffer.speech_stopped', item_id='user1'),
                                         event('conversation.item.input_audio_transcription.completed', item_id='user1',
                                               content_index=0, transcript='original fictional ASR'), call()):
                                queue.put_nowait(item)
                        if variant == 'mid-send' and value['type'] == 'conversation.item.create':
                            queue.put_nowait(event('response.cancelled', response_id='response1'))
                            await asyncio.sleep(0)
                    async def close(self):
                        pass
                async def connect(*args, **kwargs):
                    return Wire()
                async def complete(model, job):
                    if variant == 'buffered':
                        queue.put_nowait(event('rate_limits.updated'))
                        queue.put_nowait(event('response.cancelled', response_id='response1'))
                    return diag.parse_completion(diag.mock_envelope())
                cfg = config(self.wav, post_wait_s=.2)
                with patch.object(diag, 'connect_upstream', connect), patch.object(diag.ModelClient, 'complete', complete):
                    result = await diag.run_diagnostic(cfg, cfg.audio())
                self.assertEqual(result['status'], 'failed')
                self.assertEqual(result['response_create_sent'], 0)
                if variant == 'buffered':
                    self.assertEqual(result['function_outputs_sent'], 0)
                self.assertFalse(any(item['type'] == 'response.create' for item in sent))
                self.assertEqual(result['cleanup_pending'], 0)

    async def test_owner_cancellation_closes_upstream_and_http(self):
        async with http_model(post_delay=.3) as model:
            async with sophon_peer() as peer:
                cfg = config(self.wav, realtime_url=peer['url'], mario_mode='real', mario_base_url=model['base'])
                task = asyncio.create_task(diag.run_diagnostic(cfg, cfg.audio()))
                await asyncio.wait_for(model['started'].wait(), 2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await asyncio.wait_for(peer['closed'].wait(), 1)
                self.assertEqual(peer['outputs'], [])
                self.assertFalse(any(t.get_name().startswith('diagnostic-') and not t.done()
                                     for t in asyncio.all_tasks()))

    async def test_windows_subprocess_mock_smoke_twice(self):
        for iteration in range(2):
            with self.subTest(iteration=iteration):
                async with http_model() as remote_trap:
                    async with sophon_peer() as peer:
                        cfg = config(self.wav, realtime_url=peer['url'], mario_base_url=remote_trap['base'],
                                     tail_s=.2, post_wait_s=2)
                        path = Path(self.tmp.name) / f'config-{iteration}.json'
                        path.write_text(json.dumps({field: getattr(cfg, field) for field in cfg.__dataclass_fields__}),
                                        encoding='utf-8')
                        evidence = os.environ.get('SOPHON_MODEL_TEST_EVIDENCE')
                        artifact_root = (Path(tempfile.mkdtemp(prefix='mock-process-',
                            dir=diag.private_path(evidence))) if evidence else Path(self.tmp.name))
                        out = artifact_root / f'process-{iteration}'
                        process = await asyncio.create_subprocess_exec(sys.executable, '-I', str(SOURCE),
                            '--serve', '--config', str(path), '--out', str(out),
                            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                            cwd=str(SOURCE.parents[1]))
                        ready = None
                        try:
                            async with asyncio.timeout(5):
                                while not (out / 'ready.json').exists():
                                    if process.returncode is not None:
                                        self.fail('process exited before ready')
                                    await asyncio.sleep(.02)
                            ready = json.loads((out / 'ready.json').read_text(encoding="utf-8"))
                            self.assertTrue(ready['pid'] == process.pid or
                                            sys.platform == 'win32' and ready['parent_pid'] == process.pid)
                            self.assertEqual(ready['host'], '127.0.0.1')
                            if evidence:
                                (artifact_root / 'ready-receipt.json').write_text(json.dumps(ready), encoding="utf-8")
                            self.assertEqual(peer['connections'], 0)
                            self.assertEqual(remote_trap['gets'], 0)
                            async with ClientSession() as client:
                                url = f"http://127.0.0.1:{ready['port']}/run"
                                async with client.post(url, json={'type': 'wrong'}) as rejected:
                                    self.assertEqual(rejected.status, 400)
                                async with client.post(url, json={'type': 'run'}, headers={'Origin': 'null'}) as rejected:
                                    self.assertEqual(rejected.status, 403)
                                pending = asyncio.create_task(client.post(url, json={'type': 'run'}))
                                await asyncio.wait_for(peer['call_sent'].wait(), 2)
                                async with client.post(url, json={'type': 'run'}) as duplicate:
                                    self.assertEqual(duplicate.status, 409)
                                response = await asyncio.wait_for(pending, 3)
                                async with response:
                                    result = await response.json()
                            self.assertEqual(result['status'], 'completed-mock')
                            self.assertEqual(result['model_counts'], {'availability_get': 0, 'real_post': 0, 'mock_post': 1})
                            self.assertTrue(json.loads(peer['outputs'][0]['output'])['mock'])
                            self.assertEqual(peer['connections'], 1)
                            self.assertEqual(len(remote_trap['posts']), 0)
                            stdout, stderr = await asyncio.wait_for(process.communicate(), 8)
                            self.assertEqual(process.returncode, 0, stderr.decode(errors='replace'))
                            self.assertEqual(stdout, b'')
                            self.assertEqual(stderr, b'')
                            self.assertFalse((out / 'ready.json').exists())
                            self.assertEqual(json.loads((out / 'result.json').read_text(encoding="utf-8")), result)
                            closed = json.loads((out / 'closed.json').read_text(encoding="utf-8"))
                            self.assertTrue(closed['listener_closed'])
                            self.assertEqual(closed['cleanup_pending'], 0)
                            self.assertEqual(closed['pid'], ready['pid'])
                            self.assertFalse(pid_alive(ready['pid']))
                            if evidence:
                                (artifact_root / 'subprocess-receipt.json').write_text(json.dumps({
                                    'launcher_pid': process.pid, 'owned_pid': ready['pid'],
                                    'returncode': process.returncode, 'owned_pid_exited': True,
                                    'stdout_bytes': len(stdout), 'stderr_bytes': len(stderr),
                                    'sophon_peer': 'synthetic-loopback', 'mario_peer': 'owned-loopback-http-mock',
                                    'remote_requests': 0, 'status': result['status']}), encoding="utf-8")
                            await asyncio.wait_for(peer['closed'].wait(), 1)
                            with self.assertRaises(OSError):
                                await asyncio.wait_for(asyncio.open_connection('127.0.0.1', ready['port']), .5)
                        finally:
                            if ready is not None and pid_alive(ready['pid']):
                                os.kill(ready['pid'], 15)
                            if process.returncode is None:
                                process.terminate()
                                await asyncio.wait_for(process.communicate(), 5)


def pid_alive(pid):
    if sys.platform != 'win32':
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, pid)
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 258
    finally:
        kernel.CloseHandle(handle)


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wav = silent_wav(self.root / 'silence.wav')

    def tearDown(self):
        self.tmp.cleanup()

    def test_config_bounds_urls_and_closed_fields(self):
        valid = config(self.wav)
        self.assertEqual(valid.audio().info['sha256'], diag.LOOPBACK_SILENCE_SHA256)
        bad = [dict(realtime_url='ws://localhost:1/v1/realtime'),
               dict(realtime_url='ws://example.invalid/v1/realtime'),
               dict(realtime_url='ws://127.0.0.1:1/v1/live/sessions'),
               dict(realtime_url='ws://127.0.0.1:1/v1/realtime?token=x'),
               dict(realtime_url='ws://user@127.0.0.1:1/v1/realtime'),
               dict(mario_base_url='http://example.invalid/v1'),
               dict(mario_base_url='http://127.0.0.1:1/v1#secret'), dict(session_s=121),
               dict(lease_s=181), dict(model_timeout_s=31), dict(availability_timeout_s=6),
               dict(model_timeout_s=float('nan')), dict(test_loopback=1),
               dict(nonsensitive_test=False), dict(insecure_test_tls=True),
               dict(mario_mode='fallback-on-anything'), dict(mario_model='bad id')]
        for change in bad:
            with self.subTest(change=change):
                with self.assertRaises(diag.DiagnosticError):
                    replace(valid, **change).validate()
        path = self.root / 'config.json'
        for raw in ('{}', '{"unexpected":1}', '{"mario_mode":"real","mario_mode":"mock"}'):
            path.write_text(raw, encoding="utf-8")
            with self.assertRaises((diag.DiagnosticError, diag.replay.ReplayError)):
                diag.Config.load(path)

    def test_configured_cleartext_model_needs_explicit_nonsensitive_optin(self):
        cfg = replace(config(self.wav), test_loopback=False,
                      realtime_url='wss://example.invalid/v1/realtime',
                      mario_base_url='http://example.invalid:9193/v1')
        with self.assertRaises(diag.DiagnosticError):
            cfg.validate()
        enabled = replace(cfg, allow_nonsensitive_model_http=True)
        self.assertIs(enabled.validate(), enabled)
        for change in (dict(nonsensitive_test=False), dict(allow_nonsensitive_model_http=1),
                       dict(mario_base_url='http://user@example.invalid/v1'),
                       dict(mario_base_url='http://example.invalid/v1?token=private')):
            with self.subTest(change=change):
                with self.assertRaises(diag.DiagnosticError):
                    replace(enabled, **change).validate()

    def test_silence_exception_never_allows_remote_audio(self):
        cfg = replace(config(self.wav), test_loopback=False, realtime_url='wss://example.invalid/v1/realtime',
                      mario_base_url='https://example.invalid/v1')
        cfg.validate()
        with self.assertRaises(diag.replay.ReplayError):
            cfg.audio()
        with self.assertRaises(diag.probe.ProbeError):
            replace(cfg, case_id='resolved_rear').audio()
        raw = bytearray(self.wav.read_bytes())
        raw[-1] = 1
        self.wav.write_bytes(raw)
        with self.assertRaises(diag.replay.ReplayError):
            config(self.wav).audio()

    def test_realpath_link_escape_and_private_checkout_boundary(self):
        with self.assertRaises(diag.DiagnosticError):
            diag.private_path(SOURCE.parent / 'private-config.json')
        target = self.root / 'target'
        target.mkdir()
        (target / 'config.json').write_text('{}', encoding="utf-8")
        linked = self.root / 'linked'
        if sys.platform == 'win32':
            import _winapi
            _winapi.CreateJunction(str(target), str(linked))
        else:
            linked.symlink_to(target, target_is_directory=True)
        with self.assertRaises(diag.replay.ReplayError):
            diag.private_path(linked / 'config.json')

    def test_import_help_offline_and_argument_failure_no_listener(self):
        for args, expected in [([], 0), (['--help'], 0), (['--serve'], 2),
                               (['--config', 'not-opened.json'], 2), (['--unknown'], 2)]:
            completed = subprocess.run([sys.executable, '-I', str(SOURCE), *args],
                                       capture_output=True, timeout=10, check=False)
            self.assertEqual(completed.returncode, expected)
            if not args:
                self.assertEqual(json.loads(completed.stdout)['network_connections'], 0)


async def wait_ready(out):
    async with asyncio.timeout(5):
        while True:
            try:
                return json.loads((out / 'ready.json').read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                await asyncio.sleep(.01)


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wav = silent_wav(self.root / 'silence.wav')

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_idle_listener_lease_closes_without_any_upstream_request(self):
        async with http_model() as model:
            async with sophon_peer() as peer:
                cfg = config(self.wav, realtime_url=peer['url'], mario_base_url=model['base'],
                             mario_mode='auto', session_s=1, lease_s=6.1)
                out = self.root / 'idle'
                task = asyncio.create_task(diag.serve(cfg, out))
                ready = await wait_ready(out)
                self.assertEqual(ready['upstream_connections'], 0)
                await asyncio.wait_for(task, 9)
                self.assertEqual(peer['connections'], 0)
                self.assertEqual(model['gets'], 0)
                self.assertEqual(model['posts'], [])
                self.assertFalse((out / 'ready.json').exists())
                self.assertFalse((out / 'claim.json').exists())
                self.assertTrue(json.loads((out / 'closed.json').read_text(encoding="utf-8"))['listener_closed'])

    async def test_control_disconnect_cancels_owned_run_and_never_delivers_stale_output(self):
        async with http_model(post_delay=.6) as model:
            async with sophon_peer() as peer:
                cfg = config(self.wav, realtime_url=peer['url'], mario_mode='real', mario_base_url=model['base'])
                out = self.root / 'disconnect'
                service = asyncio.create_task(diag.serve(cfg, out))
                ready = await wait_ready(out)
                try:
                    async with ClientSession() as client:
                        pending = asyncio.create_task(client.post(f"http://127.0.0.1:{ready['port']}/run",
                                                                 json={'type': 'run'}))
                        await asyncio.wait_for(model['started'].wait(), 3)
                        pending.cancel()
                        with self.assertRaises(asyncio.CancelledError):
                            await pending
                    await asyncio.wait_for(service, 4)
                    self.assertEqual(json.loads((out / 'result.json').read_text(encoding="utf-8"))['status'], 'cancelled')
                    self.assertEqual(peer['outputs'], [])
                    self.assertFalse((out / 'ready.json').exists())
                    await asyncio.wait_for(peer['closed'].wait(), 1)
                finally:
                    if not service.done():
                        service.cancel()
                    await asyncio.gather(service, return_exceptions=True)

    async def test_existing_output_and_unpinned_audio_fail_before_listener(self):
        cfg = config(self.wav)
        with self.assertRaises(FileExistsError):
            await diag.serve(cfg, self.root)
        invalid = self.root / 'invalid.wav'
        invalid.write_bytes(b'not-a-wave')
        out = self.root / 'must-not-exist'
        with self.assertRaises(diag.replay.ReplayError):
            await diag.serve(replace(cfg, fixture_wav=str(invalid)), out)
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
