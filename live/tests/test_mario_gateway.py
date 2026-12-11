"""Outer Live transport/ownership tests; no sockets or model/library startup."""
import asyncio
import base64
import copy
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from live import mario_gateway as gateway
from live import replay
from live.tests.test_live_query_contract import wire_fixture


def start(version=None, rate=24000):
    event = {'type': 'session.start', 'session': {
        'model': 'gpt-live-1', 'audio': {'format': {'type': 'audio/pcm', 'rate': rate},
                                     'output': {'voice': 'marin'}},
        'delegation': {'type': 'client'}, 'store': False}}
    if version:
        event['session']['query_evidence'] = version
    return event


def started(version=None, sid='sess_contract', rate=24000):
    event = start(version, rate)
    event['type'] = 'session.started'
    event['session'].update(id=sid, object='live.session', status='active')
    return event


class FakeWS:
    def __init__(self, events=()):
        self.incoming = asyncio.Queue()
        self.sent, self.closed = [], False
        self.block_send = None
        for event in events:
            self.feed(event)

    def feed(self, event):
        self.incoming.put_nowait(json.dumps(event) if isinstance(event, dict) else event)

    async def recv(self):
        result = await self.incoming.get()
        if isinstance(result, Exception):
            raise result
        return result

    async def send(self, raw):
        if self.block_send:
            await self.block_send.wait()
        self.sent.append(raw)

    async def close(self):
        self.closed = True


class FakeBridge:
    def __init__(self, emit):
        self.emit, self.submissions = emit, []
        self.epoch, self.closed = 1, False
        self.pending, self.entered, self.cancelled = None, asyncio.Event(), False

    def valid(self, epoch, revision):
        return not self.closed and epoch == self.epoch and revision == 1

    def invalidate(self):
        self.epoch += 1

    def submit(self, event, *, turn_id, business_context):
        self.submissions.append((event, business_context))

    async def drain(self):
        if not self.submissions or self.closed:
            return
        self.entered.set()
        if self.pending:
            try:
                await self.pending.wait()
            except asyncio.CancelledError:
                self.cancelled = True
                self.pending = None
                raise
        event, context = self.submissions[-1]
        await self.emit({'type': 'session.commentary.append', 'content': 'fixture business reply'},
                        self.epoch, 1, event['delegation']['id'])

    async def close(self):
        self.closed = True


class FakeFactory:
    def __init__(self):
        self.bridges = []
        self.library = SimpleNamespace(manager=SimpleNamespace(get_session=lambda uid: None), last_outcomes={})

    async def create(self, sid, emit):
        bridge = FakeBridge(emit)
        bridge.factory, bridge.uid = self, "fixture_" + str(len(self.bridges))
        self.bridges.append(bridge)
        return bridge


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sessions, self.tasks = [], []

    async def asyncTearDown(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        for session in self.sessions:
            await session.close()

    async def ready(self, *, version=None, echo=True, factory=None, config=None):
        downstream = FakeWS([start(version)])
        upstream = FakeWS([started(version if echo else None)])
        calls = []
        async def connect(url, **options):
            calls.append((url, options))
            return upstream
        config = config or gateway.GatewayConfig('wss://example.invalid/v1/live/sessions',
                                                mode='mario' if factory else 'record-only')
        app = gateway.GatewayApp(config, connector=connect, factory=factory)
        session = gateway.RelaySession(app, downstream)
        self.sessions.append(session)
        task = asyncio.create_task(session.run())
        self.tasks.append(task)
        await self.until(lambda: downstream.sent or task.done())
        return session, downstream, upstream, task, calls

    async def until(self, predicate):
        async with asyncio.timeout(3):
            while not predicate():
                await asyncio.sleep(0)

    async def test_audio_24k_identity_start_and_actual_ids(self):
        session, down, up, task, calls = await self.ready()
        self.assertEqual(json.loads(up.sent[0]), start())
        self.assertEqual(json.loads(down.sent[0]), started())
        pcm = b'\x00\x01\xff\x7f' * 40
        event = {'type': 'session.input_audio.append', 'audio': base64.b64encode(pcm).decode()}
        down.feed(event)
        output = {'type': 'session.output_audio.delta', 'delta': base64.b64encode(pcm).decode()}
        up.feed(output)
        await self.until(lambda: len(up.sent) == 2 and len(down.sent) == 2)
        self.assertEqual(json.loads(up.sent[1]), event)
        self.assertEqual(json.loads(down.sent[1]), output)
        self.assertEqual(session.receipt()['protocol_session_id'], 'sess_contract')
        self.assertEqual(len(calls), 1)
        down.feed({'type': 'session.close'})
        await self.until(lambda: len(up.sent) == 3)
        up.feed({'type': 'session.closed'})
        await asyncio.wait_for(task, 3)
        self.assertTrue(down.closed and up.closed)
        self.assertFalse(session.receipt()['cleanup_pending'])

    async def test_legacy_query_advisory_no_mario_and_audio_works(self):
        factory = FakeFactory()
        session, down, up, task, _ = await self.ready(factory=factory)
        piece, completed, delegation = wire_fixture()
        piece.pop('query_evidence')
        up.feed(piece); up.feed(delegation)
        up.feed({'type': 'session.output_audio.delta', 'delta': 'AAE='})
        await self.until(lambda: len(down.sent) == 4)
        self.assertEqual(factory.bridges, [])
        self.assertEqual(session.business_status, 'unsupported-query-evidence')
        self.assertIsNone(json.loads(down.sent[0])['session'].get('query_evidence'))

    async def test_versioned_query_dispatches_real_coordinator_not_task(self):
        factory = FakeFactory()
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
        for event in wire_fixture(): up.feed(event)
        await self.until(lambda: len(up.sent) >= 2)
        event, context = factory.bridges[0].submissions[0]
        self.assertEqual(context.original_query, 'customer original')
        self.assertNotEqual(context.original_query, event['delegation']['task'])
        commentary = json.loads(up.sent[1])
        self.assertEqual(commentary['type'], 'session.commentary.append')
        up.feed({'type': 'session.commentary.appended', 'client_event_id': 'unknown'})
        await self.until(lambda: len(down.sent) >= 5)
        self.assertFalse(session.broker.accepted)
        up.feed({'type': 'session.commentary.appended', 'client_event_id': commentary['event_id']})
        await self.until(lambda: session.broker.accepted)
        self.assertEqual(session.broker.records[0]['delegation_id'], 'item_one')

    async def test_duplicate_delegation_no_reexecution(self):
        factory = FakeFactory()
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
        events = wire_fixture()
        for event in (*events, events[-1]): up.feed(event)
        await self.until(lambda: session.broker.duplicates == 1 and len(factory.bridges[0].submissions) == 1)
        self.assertEqual(len(factory.bridges[0].submissions), 1)

    async def test_missing_completion_no_dispatch_audio_continues(self):
        factory = FakeFactory()
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
        p, c, d = wire_fixture()
        up.feed(p); up.feed(d)
        up.feed({'type': 'session.output_audio.delta', 'delta': 'AAE='})
        await self.until(lambda: len(down.sent) == 4)
        self.assertEqual(factory.bridges[0].submissions, [])
        self.assertEqual(session.business_status, 'invalid-query-evidence')

    async def test_competing_frontend_commentary_denied(self):
        session, down, up, task, _ = await self.ready(factory=FakeFactory())
        down.feed({'type': 'session.commentary.append', 'content': 'competing', 'event_id': 'stale'})
        await asyncio.wait_for(task, 3)
        self.assertEqual(len(up.sent), 1)
        self.assertEqual(session.failure, 'frontend-business-result-denied')

    async def test_mismatched_echo_not_claimed_as_capability(self):
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', echo=False, factory=FakeFactory())
        self.assertIsNone(session.broker)
        self.assertIsNone(json.loads(down.sent[0])['session'].get('query_evidence'))
        self.assertEqual(session.business_status, 'unsupported-query-evidence')

    async def test_disconnect_cancels_model_wait_and_closes_resources(self):
        factory = FakeFactory()
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
        bridge = factory.bridges[0]; bridge.pending = asyncio.Event()
        for event in wire_fixture(): up.feed(event)
        await asyncio.wait_for(bridge.entered.wait(), 3)
        up.feed({'type': 'session.output_audio.delta', 'delta': 'AAE='})
        await self.until(lambda: len(down.sent) == 5)
        down.feed(ConnectionError())
        await asyncio.wait_for(task, 3)
        self.assertTrue(bridge.cancelled and bridge.closed and down.closed and up.closed)
        self.assertTrue(all(t.done() for t in session.tasks))

    async def test_upstream_disconnect_closes_downstream(self):
        session, down, up, task, _ = await self.ready()
        up.feed(ConnectionError())
        await asyncio.wait_for(task, 3)
        self.assertTrue(down.closed and up.closed)

    async def test_invalid_start_does_not_connect(self):
        calls = []
        async def connect(*args, **kwargs): calls.append(args)
        app = gateway.GatewayApp(gateway.GatewayConfig('wss://example.invalid/v1/live/sessions'), connector=connect)
        bad = start(); bad['session']['upstream_url'] = 'wss://other.invalid/v1/live/sessions'
        down = FakeWS([bad])
        session = gateway.RelaySession(app, down); self.sessions.append(session)
        await session.run()
        self.assertEqual(calls, [])
        self.assertEqual(session.failure, 'invalid-start')

    async def test_session_isolation(self):
        factory = FakeFactory()
        a, ad, au, at, _ = await self.ready(version='query_evidence_v1', factory=factory)
        b, bd, bu, bt, _ = await self.ready(version='query_evidence_v1', factory=factory)
        self.assertNotEqual(a.relay_id, b.relay_id)
        self.assertIsNot(a.broker, b.broker)
        for event in wire_fixture(): au.feed(event)
        await self.until(lambda: len(au.sent) == 2)
        self.assertEqual(len(bu.sent), 1)
        self.assertEqual(factory.bridges[1].submissions, [])

    async def test_wrong_session_generation_and_conflicting_duplicate_fenced(self):
        for corruption in ('session', 'generation', 'duplicate'):
            factory = FakeFactory()
            session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
            p, c, d = wire_fixture()
            if corruption == 'session': p['query_evidence']['session_id'] = 'other'
            if corruption == 'generation': p['query_evidence']['source']['revision'] = 2
            up.feed(p); up.feed(c); up.feed(d)
            if corruption == 'duplicate':
                bad = copy.deepcopy(d); bad['delegation']['task'] = 'changed'; up.feed(bad)
            await self.until(lambda: session.business_status == 'invalid-query-evidence')
            self.assertLessEqual(len(factory.bridges[0].submissions), 1)

    async def test_handshake_and_session_timeouts(self):
        config = gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', handshake_s=.03, lifetime_s=.06)
        down = FakeWS(); app = gateway.GatewayApp(config)
        session = gateway.RelaySession(app, down); self.sessions.append(session)
        await asyncio.wait_for(session.run(), 3)
        self.assertEqual(session.failure, 'timeout')
        session, down, up, task, _ = await self.ready(config=config)
        await asyncio.wait_for(task, 3)
        self.assertEqual(session.failure, 'timeout')

    async def test_queue_overflow_fails_closed(self):
        session, down, up, task, _ = await self.ready()
        for _ in range(32): session.to_upstream.put_nowait(('{}', None, None))
        with self.assertRaises(gateway.GatewayError):
            await session.send_business({'type': 'session.commentary.append'}, active=lambda: True)

    async def test_expired_business_result_not_enqueued(self):
        session, down, up, task, _ = await self.ready()
        self.assertFalse(await session.send_business({'type': 'session.commentary.append'}, active=lambda: False))
        self.assertEqual(session.to_upstream.qsize(), 0)

    async def test_metadata_pcm_message_caps(self):
        session, down, up, task, _ = await self.ready()
        session.metadata_bytes = gateway.MAX_METADATA
        up.feed({'type': 'session.usage.updated'})
        await asyncio.wait_for(task, 3)
        self.assertEqual(session.failure, 'metadata-limit')
        with self.assertRaises(gateway.GatewayError): gateway.decode('x' * (gateway.MAX_MESSAGE + 1))
        with self.assertRaises(gateway.GatewayError): gateway.decode(b'\x00')
        session.input_bytes = gateway.MAX_PCM
        with self.assertRaises(gateway.GatewayError):
            session.account({'type': 'session.input_audio.append', 'audio': 'AAE='}, upstream=False)

    async def test_duplicate_started_rejected(self):
        session, down, up, task, _ = await self.ready()
        up.feed(started())
        await asyncio.wait_for(task, 3)
        self.assertEqual(session.failure, 'duplicate-start')

    async def test_concurrency_rejection_no_second_upstream(self):
        app = gateway.GatewayApp(gateway.GatewayConfig('wss://example.invalid/v1/live/sessions'))
        app.sessions.add(object()); down = FakeWS([start()])
        await app.handle(down)
        self.assertTrue(down.closed)
        self.assertEqual(json.loads(down.sent[0])['error']['code'], 'session-limit')


class PolicyTests(unittest.TestCase):
    def test_upstream_url_allowlist(self):
        for url in ('ws://127.0.0.1/v1/live/sessions', 'wss://example.invalid/v1/live/session',
                    'wss://example.invalid/v1/live/sessions?x=1', 'wss://example.invalid/v1/live/sessions#x',
                    'wss://user@example.invalid/v1/live/sessions', 'https://example.invalid/v1/live/sessions'):
            with self.subTest(url=url), self.assertRaises(gateway.GatewayError): gateway.GatewayConfig(url)

    def test_strict_tls_no_client_auth_forward(self):
        options = gateway.GatewayConfig('wss://example.invalid/v1/live/sessions').connection_options()
        self.assertTrue(options['ssl'].check_hostname)
        self.assertEqual(options['additional_headers'], {})
        self.assertIsNone(options['proxy'])
        self.assertEqual(options['max_queue'], 32)

    def test_token_missing_and_loopback_credentials_denied(self):
        with patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(gateway.GatewayError):
                gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', token_env='REAL_TOKEN').connection_options()
        for url in ('ws://127.0.0.1:8781/v1/live/sessions', 'ws://[::1]:8781/v1/live/sessions'):
            self.assertIsNone(replay.connection_options(url, None, None, allow_loopback_ws=True)['ssl'])
            for kwargs in ({'token_env': 'REAL_TOKEN'}, {'ca_file': 'unused'}, {'insecure_test_tls': True}):
                with self.assertRaises(replay.ReplayError):
                    replay.connection_options(url, kwargs.get('token_env'), kwargs.get('ca_file'),
                                              allow_loopback_ws=True, insecure_test_tls=kwargs.get('insecure_test_tls', False))

    def test_loopback_opt_in_exact_literals_only(self):
        for url in ('ws://localhost:8781/v1/live/sessions', 'ws://127.0.0.2:8781/v1/live/sessions',
                    'ws://example.invalid/v1/live/sessions', 'ws://2130706433/v1/live/sessions'):
            with self.assertRaises(replay.ReplayError): replay.connection_options(url, None, None, allow_loopback_ws=True)
        with self.assertRaises(replay.ReplayError):
            replay.connection_options('ws://127.0.0.1:8781/v1/live/sessions', None, None)

    def test_invalid_start_rates_voice_history_preserved(self):
        event = start('query_evidence_v1')
        event['session'].update(instructions='unchanged', input=[{'role': 'user', 'content': [{'type': 'text', 'text': 'prior'}]}])
        before = copy.deepcopy(event)
        self.assertEqual(gateway.validate_start(event), 24000)
        self.assertEqual(event, before)
        for key, value in (('voice', 'other'), ('rate', True), ('rate', 48000)):
            bad = start()
            if key == 'voice': bad['session']['audio']['output'][key] = value
            else: bad['session']['audio']['format'][key] = value
            with self.assertRaises(gateway.GatewayError): gateway.validate_start(bad)

    def test_no_unsafe_bind_or_bounds(self):
        for kwargs in ({'host': '0.0.0.0'}, {'host': 'localhost'}, {'concurrency': 3},
                       {'lease_s': 601}, {'lifetime_s': 121}, {'handshake_s': 16}, {'close_s': 6}):
            with self.assertRaises(gateway.GatewayError):
                gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', **kwargs)


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = GatewayTests.asyncSetUp
    asyncTearDown = GatewayTests.asyncTearDown
    ready = GatewayTests.ready
    until = GatewayTests.until

    async def test_app_shutdown_during_upstream_handshake(self):
        entered = asyncio.Event()
        async def connect(*args, **kwargs):
            entered.set()
            await asyncio.Event().wait()
        app = gateway.GatewayApp(gateway.GatewayConfig('wss://example.invalid/v1/live/sessions'), connector=connect)
        down = FakeWS([start()])
        task = asyncio.create_task(app.handle(down)); self.tasks.append(task)
        await asyncio.wait_for(entered.wait(), 3)
        await asyncio.wait_for(app.close(), 3)
        self.assertTrue(task.done() and down.closed)
        self.assertFalse(app.sessions)

    async def test_real_bridge_runtime_with_fake_external_business_interface(self):
        from unittest.mock import AsyncMock
        from live.sophon_live.mario_bridge import SessionBridge
        state = SimpleNamespace(revision=1, current_script=1, global_round_count=1,
                                script_summaries={}, global_history=[])
        calls = []
        async def business(uid, query, *, active):
            self.assertTrue(active())
            calls.append((uid, query))
            return SimpleNamespace(revision=1, text='fixture library result')
        factory = SimpleNamespace(bridges=set())
        factory.library = SimpleNamespace(manager=SimpleNamespace(get_session=lambda uid: state),
            last_outcomes={}, run=business, release_session=AsyncMock())
        async def create(sid, emit):
            bridge = SessionBridge(factory, 'fixture_actual_uid', sid, emit)
            factory.bridges.add(bridge)
            return bridge
        factory.create = create
        session, down, up, task, _ = await self.ready(version='query_evidence_v1', factory=factory)
        for event in wire_fixture(): up.feed(event)
        await self.until(lambda: len(up.sent) == 2)
        self.assertEqual(calls, [('fixture_actual_uid', 'customer original')])
        self.assertEqual(json.loads(up.sent[1])['content'], 'fixture library result')
        down.feed(ConnectionError())
        await asyncio.wait_for(task, 3)
        self.assertFalse(factory.bridges)
        factory.library.release_session.assert_awaited_once()

    async def test_backpressure_does_not_accumulate_unbounded_audio(self):
        session, down, up, task, _ = await self.ready()
        up.block_send = asyncio.Event()
        for _ in range(35):
            down.feed({'type': 'session.input_audio.append', 'audio': 'AAE='})
        await asyncio.wait_for(task, 3)
        self.assertEqual(session.failure, 'queue-limit')
        self.assertTrue(all(t.done() for t in session.tasks))
        self.assertTrue(up.closed and down.closed)

    async def test_actual_raw_event_bytes_preserved(self):
        session, down, up, task, _ = await self.ready()
        raw = ' { "type" : "session.output_transcript.delta", "delta": "unchanged" } '
        up.feed(raw)
        await self.until(lambda: len(down.sent) == 2)
        self.assertEqual(down.sent[-1], raw)

    async def test_invalid_upstream_echo_closes_both_without_forwarding(self):
        down, up = FakeWS([start()]), FakeWS([started(rate=16000)])
        async def connect(*a, **k): return up
        app = gateway.GatewayApp(gateway.GatewayConfig('wss://example.invalid/v1/live/sessions'), connector=connect)
        session = gateway.RelaySession(app, down); self.sessions.append(session)
        await session.run()
        self.assertEqual(session.failure, 'invalid-upstream-start')
        self.assertEqual(down.sent, [])
        self.assertTrue(down.closed and up.closed)

    async def test_cleanup_timeout_retains_owned_pending_task(self):
        config = gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', close_s=.03)
        session, down, up, task, _ = await self.ready(config=config)
        release = asyncio.Event()
        async def slow_close():
            await release.wait()
            up.closed = True
        up.close = slow_close
        down.feed(ConnectionError())
        await self.until(lambda: task.done())
        self.assertIsInstance(task.exception(), gateway.GatewayError)
        self.assertTrue(session.receipt()['cleanup_pending'])
        release.set()
        await gateway.join_owned(session.cleanup_tasks, 3)
        # The retained failed close receipt stays failed; no false cleanup success.
        self.sessions.remove(session)
        self.assertTrue(up.closed)



class ReplayLoopbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_loopback_replay_output_and_inspection_roundtrip(self):
        import os
        from pathlib import Path
        import tempfile
        from live.tests.test_live_replay import Socket, Clock, wav_bytes
        with tempfile.TemporaryDirectory(dir=os.environ.get('SOPHON_GATEWAY_TEST_ROOT')) as root:
            root = Path(root)
            wav = root / 'fixture.wav'; wav.write_bytes(wav_bytes())
            audio = replay.load_wav(wav)
            pcm = b'\x01\x00' * 2400
            ws = Socket(after_audio=[{'type': 'session.output_audio.delta',
                                      'delta': base64.b64encode(pcm).decode()}])
            clock = Clock()
            async def connect(url, **options):
                self.assertIsNone(options['ssl'])
                self.assertEqual(options['additional_headers'], {})
                self.assertIsNone(options['proxy'])
                return ws
            run = await replay.run_replay(audio, root / 'output',
                'ws://127.0.0.1:8781/v1/live/sessions', allow_loopback_ws=True,
                connector=connect, clock=clock, sleep=clock.sleep, tail_s=0)
            manifest = replay.inspect_run(run)
            self.assertEqual(manifest['status'], 'complete')
            self.assertEqual(manifest['tls']['mode'], 'loopback-test')
            self.assertEqual(manifest['tls']['server_identity'], 'loopback-literal-only')
            self.assertEqual(replay.load_wav(run / 'response.wav', response=True).pcm, pcm)
            self.assertEqual(manifest['playback'], 'unknown')
            path = run / 'manifest.json'
            manifest['tls']['encryption'] = 'wss-requested'
            path.write_text(json.dumps(manifest), encoding='utf-8')
            with self.assertRaises(replay.ReplayError): replay.inspect_run(run)

    async def test_loopback_flag_not_an_offline_network_escape(self):
        from unittest.mock import patch
        with patch('sys.stderr'), patch.object(replay, 'load_wav') as load:
            self.assertEqual(replay.main(['dry-run', '--case', 'zh_chat1', '--out', 'unused',
                                          '--allow-loopback-ws']), 1)
            load.assert_not_called()


class ConnectorTests(unittest.IsolatedAsyncioTestCase):
    async def test_connector_refuses_redirect_without_retry_or_payload_logs(self):
        from types import ModuleType
        calls = []
        ws = FakeWS()
        class Connect:
            def __init__(self, url, **options):
                calls.append((url, options, self))
            def __await__(self):
                async def result(): return ws
                return result().__await__()
        package = ModuleType('websockets'); package.__path__ = []
        subpackage = ModuleType('websockets.asyncio'); subpackage.__path__ = []
        client = ModuleType('websockets.asyncio.client'); client.connect = Connect
        with patch.dict('sys.modules', {'websockets': package, 'websockets.asyncio': subpackage,
                                       'websockets.asyncio.client': client}):
            result = await gateway.connect_upstream('wss://example.invalid/v1/live/sessions')
        self.assertIs(result, ws)
        self.assertEqual(len(calls), 1)
        redirect = ConnectionError('untrusted payload, never logged')
        self.assertIs(calls[0][2].process_redirect(redirect), redirect)
        logger = calls[0][1]['logger']
        self.assertFalse(logger.propagate)
        self.assertTrue(logger.handlers)


class GatewayTestTLSTests(unittest.IsolatedAsyncioTestCase):
    def config(self, **kwargs):
        from pathlib import Path
        options = dict(insecure_test_tls=True, nonsensitive_test=True,
                       test_wav=str(Path(replay.__file__).resolve().parent / 'cases/zh_chat1.wav'))
        options.update(kwargs)
        return gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', **options)

    def test_strict_default_and_explicit_local_test_context(self):
        import ssl
        strict = gateway.GatewayConfig('wss://example.invalid/v1/live/sessions').connection_options()
        self.assertTrue(strict['ssl'].check_hostname)
        self.assertEqual(strict['ssl'].verify_mode, ssl.CERT_REQUIRED)
        options = self.config().connection_options()
        self.assertFalse(options['ssl'].check_hostname)
        self.assertEqual(options['ssl'].verify_mode, ssl.CERT_NONE)
        self.assertEqual(options['additional_headers'], {})
        self.assertIsNone(options['proxy'])
        self.assertEqual(ssl.create_default_context().verify_mode, ssl.CERT_REQUIRED)

    def test_test_tls_requires_ack_fixture_and_single_transport_policy(self):
        for changes in ({'nonsensitive_test': False}, {'test_wav': None}, {'test_wav': 'other.wav'},
                        {'token_env': 'ANY'}, {'ca_file': 'any.pem'}, {'concurrency': 2},
                        {'mode': 'mario'}, {'insecure_test_tls': 1}):
            with self.subTest(changes=changes), self.assertRaises(gateway.GatewayError):
                self.config(**changes)

    def test_no_dangling_test_options_under_strict_tls(self):
        for kwargs in ({'nonsensitive_test': True}, {'test_wav': 'any.wav'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(gateway.GatewayError):
                gateway.GatewayConfig('wss://example.invalid/v1/live/sessions', **kwargs)

    def test_pinned_fixture_hash_checked_not_just_filename(self):
        audio = replay.load_wav(self.config().test_wav)
        info = dict(audio.info, sha256='0' * 64)
        with patch.object(replay, 'load_wav', return_value=replay.Audio(audio.pcm, info)):
            with self.assertRaises(gateway.GatewayError): self.config()

    def test_only_known_pcm_then_at_most_five_seconds_silence(self):
        app = gateway.GatewayApp(self.config())
        session = gateway.RelaySession(app, FakeWS())
        pcm = app.test_audio.pcm
        def event(data):
            return {'type': 'session.input_audio.append', 'audio': base64.b64encode(data).decode()}
        session.account(event(pcm[:4800]), upstream=False)
        before = session.input_bytes
        with self.assertRaises(gateway.GatewayError):
            session.account(event(b'\x01\x00' * 2400), upstream=False)
        self.assertEqual(session.input_bytes, before)
        session.account(event(pcm[4800:]), upstream=False)
        session.account(event(b'\0' * (24000 * 2 * 5)), upstream=False)
        with self.assertRaises(gateway.GatewayError): session.account(event(b'\0\0'), upstream=False)

    async def test_arbitrary_history_or_rate_rejected_before_upstream(self):
        for change in ('instructions', 'input', 'query_evidence', 'rate'):
            event = start()
            if change == 'rate': event['session']['audio']['format']['rate'] = 16000
            else: event['session'][change] = {'input': [], 'instructions': 'private',
                                             'query_evidence': 'query_evidence_v1'}[change]
            calls = []
            async def connect(*args, **kwargs): calls.append(args); return FakeWS()
            app = gateway.GatewayApp(self.config(), connector=connect)
            session = gateway.RelaySession(app, FakeWS([event]))
            await session.run()
            self.assertEqual(calls, [])
            self.assertEqual(session.failure, 'test-fixture-start-required')

    async def test_instructions_event_denied_without_forwarding(self):
        app = gateway.GatewayApp(self.config())
        session = gateway.RelaySession(app, FakeWS([{'type': 'session.instructions.append', 'instructions': 'private'}]))
        with self.assertRaises(gateway.GatewayError): await session.read_downstream()
        self.assertTrue(session.to_upstream.empty())

    async def test_single_accepted_session_quota_survives_cleanup(self):
        calls, records = [], []
        async def connect(*args, **kwargs): calls.append(args); raise ConnectionError('private URL')
        app = gateway.GatewayApp(self.config(), connector=connect, record=records.append)
        await app.handle(FakeWS([start()]))
        self.assertFalse(app.sessions)
        second = FakeWS([start()]); await app.handle(second)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(records), 1)
        self.assertTrue(second.closed)
        self.assertEqual(json.loads(second.sent[0])['error']['code'], 'session-limit')
        self.assertEqual(records[0]['upstream_connection_attempts'], 1)

    async def test_tls_error_receipt_no_retry_no_private_error(self):
        import ssl
        calls, records = [], []
        async def connect(*args, **kwargs):
            calls.append(args); raise ssl.SSLCertVerificationError('private URL and transcript')
        app = gateway.GatewayApp(self.config(), connector=connect, record=records.append)
        await app.handle(FakeWS([start()]))
        self.assertEqual(len(calls), 1)
        receipt = records[0]
        self.assertEqual(receipt['failure'], 'transport-closed')
        self.assertFalse(receipt['cleanup_pending'])
        self.assertNotIn('private', json.dumps(receipt))
        self.assertFalse(receipt['upstream_tls']['server_identity_verified'])
        self.assertEqual(receipt['downstream_transport'], 'ws-loopback-only')

    async def test_observed_upstream_tls_is_not_downstream_verification(self):
        up = FakeWS([started()])
        tls = SimpleNamespace(version=lambda: 'TLSv1.3', cipher=lambda: ('TEST', 'TLSv1.3', 256))
        up.transport = SimpleNamespace(get_extra_info=lambda key: tls if key == 'ssl_object' else None)
        async def connect(*args, **kwargs): return up
        app = gateway.GatewayApp(self.config(), connector=connect)
        session = gateway.RelaySession(app, FakeWS([start()]))
        await session.handshake()
        await session.close()
        receipt = session.receipt()
        self.assertEqual(receipt['upstream_tls']['version'], 'TLSv1.3')
        self.assertFalse(receipt['upstream_tls']['server_identity_verified'])
        self.assertFalse(receipt['mario_dispatched'])
        self.assertEqual(receipt['delegations'], [])

    async def test_fake_serve_current_api_lease_and_exclusive_artifacts(self):
        import os, tempfile
        from pathlib import Path
        from types import ModuleType
        package = ModuleType('websockets'); package.__path__ = []
        subpackage = ModuleType('websockets.asyncio'); subpackage.__path__ = []
        server = ModuleType('websockets.asyncio.server')
        calls = []
        class Serve:
            def __init__(self, handler, host, port, **kwargs): calls.append((handler, host, port, kwargs))
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
        server.serve = Serve
        with tempfile.TemporaryDirectory(dir=os.environ.get('SOPHON_GATEWAY_TEST_ROOT')) as d:
            log, pid = Path(d) / 'gateway.jsonl', Path(d) / 'gateway.pid.json'
            with patch.dict('sys.modules', {'websockets': package, 'websockets.asyncio': subpackage,
                                           'websockets.asyncio.server': server}):
                await gateway.serve(self.config(lease_s=.02), mario_config=None, log=log, pid_file=pid)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1:3], ('127.0.0.1', 8781))
            self.assertEqual(calls[0][3]['max_size'], 1024 * 1024)
            self.assertEqual(json.loads(pid.read_text(encoding="utf-8"))['pid'], os.getpid())
            self.assertEqual(log.read_bytes(), b'')
            with patch.dict('sys.modules', {'websockets': package, 'websockets.asyncio': subpackage,
                                           'websockets.asyncio.server': server}):
                with self.assertRaises(FileExistsError):
                    await gateway.serve(self.config(lease_s=.02), mario_config=None, log=log, pid_file=pid)

    def test_test_mode_rejects_extra_payload_fields(self):
        session = gateway.RelaySession(gateway.GatewayApp(self.config()), FakeWS())
        for event in (dict(start(), event_id='arbitrary payload'),
                      {'type': 'session.close', 'content': 'private'},
                      {'type': 'session.input_audio.append', 'audio': '', 'extra': 'private'}):
            with self.subTest(event_type=event['type']), self.assertRaises(gateway.GatewayError):
                session.account(event, upstream=False)
        self.assertEqual(session.input_bytes, 0)
