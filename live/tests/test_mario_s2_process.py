"""S2 public Live diagnostics; only literal loopback peers, never inference."""
import asyncio
import copy
from dataclasses import asdict, replace
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import wave
from contextlib import asynccontextmanager

from aiohttp import ClientSession, web

SOURCE = Path(__file__).resolve().parents[1] / 'mario_s2_process.py'
spec = importlib.util.spec_from_file_location('mario_s2_process_test', SOURCE)
s2 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = s2
spec.loader.exec_module(s2)


class ContractTests(unittest.TestCase):
    def test_front_context_has_no_answer_or_public_custom_tool(self):
        contract = s2.load_contract()
        start = s2.session_start(contract)
        session = start['session']
        self.assertEqual(start['type'], 'session.start')
        self.assertEqual(session['query_evidence'], 'query_evidence_v1')
        self.assertEqual(session['delegation'], {'type': 'client'})
        self.assertNotIn('tools', session)
        self.assertNotIn(contract['mock_reply']['response'], json.dumps(start, ensure_ascii=False))
        self.assertNotIn('选配', session['instructions'])
        self.assertEqual(session['audio']['format']['rate'], 24000)


def handshake():
    session = copy.deepcopy(s2.session_start(s2.load_contract())['session'])
    session.update(id='sess_s2', object='live.session', status='active')
    return dict(type='session.started', session=session, event_id='started1')


def wire(text='recognized synthetic question', sid='sess_s2'):
    source = dict(source_id=sid + ':src:1', input_epoch=1, revision=1,
                  input_range=[0, 2400], frame_range=[0, 1], asr_range=[0, 1600],
                  idle_samples=0, rounding_error_num=0, accepted_ns=10,
                  recognized_range=[0, 1600], voiced_range=[0, 1600])
    clock = dict(input_domain=sid + ':accepted_pcm', input_rate=24000,
                 asr_domain=sid + ':asr_16k', asr_rate=16000, unit='sample', origin=0)
    def envelope(seq):
        return dict(version=s2.VERSION, session_id=sid, clock=clock, event_seq=seq, emitted_ns=10+seq)
    piece = dict(type='session.input_transcript.delta', event_id='piece1', delta=text,
                 start_ms=0, end_ms=100, query_evidence=dict(envelope(1), source=source,
                 piece_index=0, piece_count=1, text_sha256=s2.core.digest(text)))
    ref = dict(source=source, status='complete', piece_count=1, text_sha256=s2.core.digest(text))
    complete = dict(type='session.input_transcript.completed', event_id='complete1',
                    query_evidence=dict(envelope(2), **ref))
    snapshot = dict(envelope(3), delegation_id='public_d1', authority=s2.QueryEvidence.authority,
                    status='complete-through-input-horizon', sources=[ref],
                    input_horizon=dict(input_samples=2400, input_frames=1, asr_samples=1600),
                    query=dict(text=text, sha256=s2.core.digest(text)))
    delegation = dict(type='session.delegation.created', event_id='delegation1', offset_ms=0,
                      delegation=dict(id='public_d1', type='delegation', target='client',
                                      task='proposed synthetic lookup task', query_evidence=snapshot))
    return piece, complete, delegation



def empty_tail():
    event = copy.deepcopy(wire()[1])
    event['event_id'] = 'empty_tail2'
    q = event['query_evidence']
    q.update(event_seq=4, emitted_ns=15, status='empty', piece_count=0,
             text_sha256=s2.core.digest(''))
    q['source'].update(source_id='sess_s2:src:2', input_epoch=2, accepted_ns=14,
                       input_range=[2400, 4800], frame_range=[1, 2], asr_range=[1600, 3200],
                       recognized_range=[1600, 3200], voiced_range=[1600, 3200])
    return event


def coordinator():
    c = s2.Coordinator()
    c.handshake(handshake(), s2.session_start(s2.load_contract())['session'])
    return c


def wav(path, samples=2400):
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        f.writeframes(bytes(samples * 2))
    return path


def config(path, **kw):
    values = dict(live_url='ws://127.0.0.1:1/v1/live/sessions', fixture_wav=str(path),
                  test_loopback=True, session_s=6, lease_s=13, tail_s=0, post_wait_s=2)
    values.update(kw)
    return s2.Config(**values).validate()


class SelectionTests(unittest.TestCase):
    def test_actual_query_validator_separates_asr_and_task_reserves_once(self):
        c = coordinator()
        for e in wire(): c.observe(e)
        job = c.reserve()
        self.assertEqual(job.original_asr, 'recognized synthetic question')
        self.assertNotEqual(job.original_asr, job.task)
        self.assertEqual(job.delegation_id, 'public_d1')
        self.assertTrue(c.valid(job))
        self.assertIsNone(c.reserve())

    def test_identical_duplicates_and_reemission_dedup(self):
        c = coordinator()
        p, done, delegate = wire()
        for e in (p, p, done, done, delegate, delegate): c.observe(e)
        job = c.reserve()
        duplicate = copy.deepcopy(delegate)
        duplicate['event_id'] = 'delegation2'
        duplicate['delegation']['query_evidence'].update(event_seq=4, emitted_ns=15)
        c.observe(duplicate)
        self.assertTrue(c.valid(job))
        self.assertEqual(c.duplicates, 2)
        self.assertIsNone(c.reserve())

    def test_conflicting_delegation_never_uses_native_call_id(self):
        for change in ('id', 'task', 'target'):
            c = coordinator()
            for e in wire(): c.observe(e)
            job = c.reserve()
            bad = copy.deepcopy(wire()[2])
            bad['delegation'][change] = 'other'
            with self.assertRaises(s2.Error): c.observe(bad)
            self.assertFalse(c.valid(job))

    def test_missing_query_and_wrong_session_horizon_hash_fail_closed(self):
        for change in ('missing', 'session', 'hash', 'horizon', 'clock', 'version'):
            c = coordinator()
            p, done, d = wire()
            c.observe(p); c.observe(done)
            q = d['delegation']['query_evidence']
            if change == 'missing': del d['delegation']['query_evidence']
            if change == 'session': q['session_id'] = 'other'
            if change == 'hash': q['query']['sha256'] = '0' * 64
            if change == 'horizon': q['input_horizon']['input_samples'] += 1
            if change == 'clock': q['clock']['input_domain'] = 'wall'
            if change == 'version': q['version'] = 'v99'
            with self.subTest(change=change), self.assertRaises(s2.Error): c.observe(d)
            self.assertIsNone(c.reserve())

    def test_stale_query_cancel_close_wrongsession_fence(self):
        for stale in (dict(type='session.closed'), dict(type='session.delegation.cancelled'),
                      dict(type='session.cancelled'), dict(type='session.started'),
                      dict(type='session.usage.updated', session_id='other'), wire('changed ASR')[0]):
            c = coordinator()
            for e in wire(): c.observe(e)
            job = c.reserve()
            with self.assertRaises(s2.Error): c.observe(stale)
            self.assertFalse(c.valid(job))

    def test_validated_empty_tail_preserves_reserved_query_and_ack(self):
        c = coordinator()
        c.fixture_samples = 2400
        for event in wire(): c.observe(event)
        job = c.reserve()
        snapshot = copy.deepcopy((c.window.query, c.window.sources, c.window.horizon))
        c.commentary_id = 'out1'
        c.observe(dict(type='session.commentary.appended', client_event_id='out1'))
        event = empty_tail()
        self.assertEqual(c.observe(event), 'post-query-empty-fixture-tail')
        self.assertEqual(c.observe(event), 'duplicate-query-completed')
        repeated = copy.deepcopy(event)
        repeated['event_id'] = 'empty_tail2_reemitted'
        repeated['query_evidence'].update(event_seq=5, emitted_ns=16)
        self.assertEqual(c.observe(repeated), 'duplicate-query-completed')
        self.assertTrue(c.valid(job))
        self.assertTrue(c.gateway_ack)
        self.assertEqual((c.window.query, c.window.sources, c.window.horizon), snapshot)

    def test_empty_tail_requires_known_fixture_boundary_and_disjoint_coordinates(self):
        for boundary in ('unknown-fixture', 'inside-fixture', 'input', 'frame', 'asr', 'accepted'):
            with self.subTest(boundary=boundary):
                c = coordinator()
                c.fixture_samples = None if boundary == 'unknown-fixture' else 4800 if boundary == 'inside-fixture' else 2400
                for event in wire(): c.observe(event)
                job = c.reserve()
                event = empty_tail()
                source = event['query_evidence']['source']
                if boundary == 'input': source['input_range'] = [2376, 4776]
                if boundary == 'frame': source['frame_range'] = [0, 1]
                if boundary == 'asr':
                    for key in ('asr_range', 'recognized_range', 'voiced_range'):
                        source[key] = [1584, 3184]
                if boundary == 'accepted': source['accepted_ns'] = 9
                c.observe(event)
                self.assertFalse(c.valid(job))

    def test_empty_tail_does_not_exempt_new_text_failed_sources_or_conflicts(self):
        for variant in ('new-text', 'failed', 'cancelled', 'unavailable', 'bad-hash', 'bound-conflict'):
            with self.subTest(variant=variant):
                c = coordinator()
                c.fixture_samples = 2400
                for event in wire(): c.observe(event)
                job = c.reserve()
                event = empty_tail()
                q = event['query_evidence']
                invalid = variant in ('bad-hash', 'bound-conflict')
                if variant == 'new-text':
                    event.update(type='session.input_transcript.delta', delta='new speech', start_ms=100, end_ms=200)
                    q.update(piece_index=0, piece_count=1, text_sha256=s2.core.digest('new speech'))
                    del q['status']
                elif variant == 'bad-hash': q['text_sha256'] = '0' * 64
                elif variant == 'bound-conflict': q['source'] = copy.deepcopy(wire()[1]['query_evidence']['source'])
                else: q['status'] = variant
                if invalid:
                    with self.assertRaises(s2.Error): c.observe(event)
                else:
                    c.observe(event)
                self.assertFalse(c.valid(job))

    def test_false_ack_and_pre_ack_fact_not_accepted(self):
        c = coordinator()
        c.commentary_id = 'out1'
        fact = dict(type='session.output_transcript.delta', delta=s2.load_contract()['mock_reply']['response'])
        c.observe(dict(type='session.commentary.appended', client_event_id='wrong'))
        c.observe(fact)
        self.assertFalse(c.gateway_ack)
        self.assertEqual(c.answer, '')
        c.observe(dict(type='session.commentary.appended', client_event_id='out1'))
        self.assertTrue(c.gateway_ack)
        self.assertEqual(c.answer, '')
        c.observe(fact)
        self.assertIn('选配', c.answer)


@asynccontextmanager
async def peer(variant='success', trigger=None):
    state = dict(connections=0, audio_bytes=0, terminals=[], start=None, closed=asyncio.Event())
    async def handle(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        state['connections'] += 1
        sent = False
        try:
            async for msg in ws:
                value = json.loads(msg.data)
                kind = value['type']
                if kind == 'session.start':
                    state['start'] = value
                    ack = handshake()
                    if variant == 'missing-capability': del ack['session']['query_evidence']
                    if variant == 'wrong-audio': ack['session']['audio']['format']['rate'] = 16000
                    await ws.send_json(ack)
                elif kind == 'session.input_audio.append':
                    import base64
                    state['audio_bytes'] += len(base64.b64decode(value['audio'], validate=True))
                    if sent: continue
                    sent = True
                    await ws.send_json(dict(type='session.future.diagnostic', event_id='future1'))
                    if variant == 'no-delegation': continue
                    p, done, d = wire()
                    if variant == 'missing-query': del d['delegation']['query_evidence']
                    if variant == 'wrong-session': d['delegation']['query_evidence']['session_id'] = 'other'
                    if variant == 'bad-hash': d['delegation']['query_evidence']['query']['sha256'] = '0' * 64
                    for e in (p, done, d): await ws.send_json(e)
                    if variant == 'duplicate': await ws.send_json(d)
                    if variant == 'conflict':
                        bad = copy.deepcopy(d)
                        bad['delegation']['task'] = 'conflict'
                        await ws.send_json(bad)
                    if variant in ('cancel', 'new-asr', 'disconnect'):
                        await asyncio.wait_for(trigger.wait(), 2)
                        if variant == 'disconnect':
                            await ws.close()
                            break
                        stale = (dict(type='session.delegation.cancelled') if variant == 'cancel'
                                 else wire('changed synthetic ASR')[0])
                        await ws.send_json(stale)
                elif kind == 'session.commentary.append':
                    state['terminals'].append(value)
                    fact = dict(type='session.output_transcript.delta',
                                delta=s2.load_contract()['mock_reply']['response'])
                    if variant == 'uncertain-answer': fact['delta'] = '不确定后排座椅通风是选配还是标配。'
                    if variant == 'pre-ack-fact': await ws.send_json(fact)
                    await ws.send_json(dict(type='session.commentary.appended', event_id='ack1',
                        client_event_id='wrong' if variant == 'false-ack' else value['event_id']))
                    if variant == 'empty-tail': await ws.send_json(empty_tail())
                    if variant != 'pre-ack-fact': await ws.send_json(fact)
                    await ws.send_json(dict(type='session.output_audio.delta', delta='AAA='))
        finally:
            state['closed'].set()
        return ws
    app = web.Application()
    app.router.add_get('/v1/live/sessions', handle)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=.3)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 0)
    await site.start()
    state['url'] = f'ws://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/v1/live/sessions'
    try:
        yield state
    finally:
        await runner.cleanup()


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = wav(Path(self.tmp.name) / 'silence.wav')

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def run_peer(self, state, **kw):
        cfg = config(self.wav, live_url=state['url'], **kw)
        result = await s2.run_diagnostic(cfg, cfg.audio())
        await asyncio.wait_for(state['closed'].wait(), 1)
        self.assertEqual(result['cleanup_pending'], 0)
        for field in ('sophon_closed', 'model_http_closed', 'mock_listener_closed'):
            self.assertTrue(result[field])
        self.assertEqual(result['upstream_connections'], 1)
        self.assertEqual(state['connections'], 1)
        self.assertEqual(result['model_counts']['availability_get'], 0)
        self.assertEqual(result['model_counts']['real_post'], 0)
        return result

    async def test_public_delegation_real_mock_http_single_terminal_same_id_matched_ack_answer(self):
        for variant in ('success', 'duplicate'):
            async with peer(variant) as state:
                r = await self.run_peer(state)
                self.assertEqual(r['status'], 'observed-mock-roundtrip', {k: r[k] for k in ('error', 'timeline', 'model_counts')})
                self.assertEqual(r['model_counts']['mock_post'], 1)
                self.assertEqual(r['terminal_attempts'], 1)
                self.assertTrue(r['gateway_ack'])
                self.assertTrue(r['post_ack_known_fact_answer'])
                self.assertEqual(r['native_attachment'], 'UNVERIFIED')
                self.assertEqual(r['semantic_commit'], 'UNVERIFIED')
                self.assertEqual(r['first_unverified_boundary'], 'native-attachment')
                self.assertEqual(r['original_asr'], 'recognized synthetic question')
                self.assertNotEqual(r['original_asr'], r['proposed_task'])
                self.assertEqual(len(state['terminals']), 1)
                t = state['terminals'][0]
                self.assertEqual(set(t), {'type', 'delegation_id', 'content', 'event_id'})
                self.assertEqual(t['delegation_id'], 'public_d1')
                self.assertEqual(t['content'], s2.load_contract()['mock_reply']['response'])
                self.assertEqual(t['event_id'], r['commentary_event_id'])
                self.assertEqual(state['audio_bytes'], 4800)
                unknown = [e for e in r['timeline'] if e['type'] == 'session.future.diagnostic']
                self.assertEqual(len(unknown), 1)
                self.assertEqual(unknown[0]['disposition'], 'unknown-or-unselected-public-event')
                self.assertEqual(r['duplicate_delegations'], int(variant == 'duplicate'))
                timeline = json.dumps(r['timeline'], ensure_ascii=False)
                self.assertNotIn(r['original_asr'], timeline)
                self.assertNotIn('AAA=', timeline)

    async def test_empty_tail_after_ack_allows_separately_observed_answer(self):
        async with peer('empty-tail') as state:
            result = await self.run_peer(state, tail_s=.1)
            self.assertEqual(result['status'], 'observed-mock-roundtrip', result['error'])
            self.assertEqual(result['model_counts']['mock_post'], 1)
            self.assertEqual(result['terminal_attempts'], 1)
            self.assertTrue(result['post_ack_known_fact_answer'])
            self.assertTrue(result['gateway_ack'])
            self.assertEqual(result['tail_sent_bytes'], 4800)
            self.assertEqual(len(state['terminals']), 1)
            self.assertIn('post-query-empty-fixture-tail', [event['disposition'] for event in result['timeline']])

    async def test_uncertain_post_ack_answer_is_not_fixture_fact(self):
        async with peer('uncertain-answer') as state:
            r = await self.run_peer(state)
            self.assertTrue(r['gateway_ack'])
            self.assertEqual(r['model_counts']['mock_post'], 1)
            self.assertFalse(r['post_ack_known_fact_answer'])
            self.assertEqual(r['status'], 'incomplete-mock-roundtrip')

    async def test_capability_failure_never_sends_pcm(self):
        for variant in ('missing-capability', 'wrong-audio'):
            async with peer(variant) as state:
                r = await self.run_peer(state)
                self.assertEqual(r['status'], 'failed')
                self.assertEqual(state['audio_bytes'], 0)
                self.assertEqual(r['input_sent_bytes'], 0)
                self.assertEqual(r['model_counts']['mock_post'], 0)
                self.assertEqual(r['first_unverified_boundary'], 'session.started/capability')
                actual = r['observed_handshake']['session']
                if variant == 'missing-capability': self.assertNotIn('query_evidence', actual)
                else: self.assertEqual(actual['audio']['format']['rate'], 16000)

    async def test_missing_query_wrongsession_hash_conflict_never_terminal(self):
        for variant in ('missing-query', 'wrong-session', 'bad-hash', 'conflict'):
            async with peer(variant) as state:
                r = await self.run_peer(state)
                self.assertEqual(r['status'], 'failed')
                self.assertEqual(state['terminals'], [])
                self.assertEqual(r['model_counts']['mock_post'], 0)

    async def test_no_public_delegation_is_unknown_checkpoint_not_no_thinker_proposal(self):
        async with peer('no-delegation') as state:
            r = await self.run_peer(state)
            self.assertEqual(r['status'], 'no-public-delegation')
            self.assertEqual(r['thinker_proposal'], 'UNKNOWN')
            self.assertEqual(r['first_unverified_boundary'], 'public-delegation-observation')
            self.assertEqual(r['model_counts']['mock_post'], 0)

    async def test_false_ack_or_fact_only_before_ack_never_answer_acceptance(self):
        for variant in ('false-ack', 'pre-ack-fact'):
            async with peer(variant) as state:
                r = await self.run_peer(state)
                self.assertEqual(r['status'], 'incomplete-mock-roundtrip')
                self.assertFalse(r['post_ack_known_fact_answer'])
                self.assertEqual(r['gateway_ack'], variant == 'pre-ack-fact')
                self.assertEqual(r['native_attachment'], 'UNVERIFIED')

    async def test_inflight_mock_http_cancel_newasr_disconnect_fences_stale_reply(self):
        for variant in ('cancel', 'new-asr', 'disconnect'):
            async with controlled_mock(delay=.5) as http:
                async with peer(variant, trigger=http['started']) as state:
                    r = await self.run_peer(state)
                    self.assertEqual(r['status'], 'failed')
                    self.assertEqual(r['model_counts']['mock_post'], 1)
                    self.assertEqual(len(http['posts']), 1)
                    self.assertEqual(state['terminals'], [])
                    self.assertFalse(r['terminal_sent'])
                    payload = json.loads(http['posts'][0]['messages'][1]['content'])
                    self.assertEqual(payload['original_asr'], 'recognized synthetic question')
                    self.assertEqual(payload['task'], 'proposed synthetic lookup task')

    async def test_invalid_http_completion_does_not_send_terminal(self):
        for variant in ('http-error', 'actions', 'malformed', 'redirect'):
            async with controlled_mock(variant=variant) as http:
                async with peer() as state:
                    r = await self.run_peer(state)
                    self.assertEqual(r['status'], 'failed')
                    self.assertEqual(len(http['posts']), 1)
                    self.assertEqual(state['terminals'], [])

    async def test_owner_cancel_cleans_owned_tasks_and_sockets(self):
        async with controlled_mock(delay=.5) as http:
            async with peer() as state:
                cfg = config(self.wav, live_url=state['url'])
                task = asyncio.create_task(s2.run_diagnostic(cfg, cfg.audio()))
                await asyncio.wait_for(http['started'].wait(), 3)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError): await task
                await asyncio.wait_for(state['closed'].wait(), 1)
                self.assertEqual(state['terminals'], [])
                self.assertFalse(any(t.get_name().startswith('s2-') and not t.done()
                                     for t in asyncio.all_tasks()))

    async def test_windows_subprocess_s2_mock_smoke_twice(self):
        for iteration in range(2):
            async with peer('duplicate') as state:
                cfg = config(self.wav, live_url=state['url'])
                path = Path(self.tmp.name) / f'config-{iteration}.json'
                path.write_text(json.dumps(asdict(cfg)), encoding='utf-8')
                evidence = os.environ.get('SOPHON_S2_TEST_EVIDENCE')
                root = (Path(tempfile.mkdtemp(prefix='s2-process-', dir=s2.core.private_path(evidence)))
                        if evidence else Path(self.tmp.name))
                out = root / f'process-{iteration}'
                process = await asyncio.create_subprocess_exec(sys.executable, '-I', str(SOURCE),
                    '--serve', '--config', str(path), '--out', str(out),
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                    cwd=str(SOURCE.parents[1]))
                try:
                    async with asyncio.timeout(8):
                        while not (out / 'ready.json').exists():
                            if process.returncode is not None: self.fail('process exited before readiness')
                            await asyncio.sleep(.02)
                    ready = json.loads((out / 'ready.json').read_text(encoding="utf-8"))
                    self.assertEqual(ready['schema'], s2.SCHEMA)
                    self.assertEqual(ready['host'], '127.0.0.1')
                    self.assertEqual(state['connections'], 0)
                    if evidence: (root / 'ready-receipt.json').write_text(json.dumps(ready), encoding="utf-8")
                    async with ClientSession() as client:
                        url = f"http://127.0.0.1:{ready['port']}/run"
                        async with client.post(url, json={'type': 'wrong'}) as r:
                            self.assertEqual(r.status, 400)
                        async with client.post(url, json={'type': 'run'}, headers={'Origin': 'null'}) as r:
                            self.assertEqual(r.status, 403)
                        first = asyncio.create_task(client.post(url, json={'type': 'run'}))
                        async with asyncio.timeout(3):
                            while not (out / 'claim.json').exists(): await asyncio.sleep(.01)
                        async with client.post(url, json={'type': 'run'}) as duplicate:
                            self.assertEqual(duplicate.status, 409)
                        response = await asyncio.wait_for(first, 8)
                        async with response:
                            self.assertEqual(response.status, 200)
                            result = await response.json()
                    stdout, stderr = await asyncio.wait_for(process.communicate(), 8)
                    self.assertEqual(process.returncode, 0)
                    self.assertEqual(stdout, b'')
                    self.assertEqual(stderr, b'')
                    self.assertEqual(result['status'], 'observed-mock-roundtrip')
                    self.assertEqual(result['model_counts']['mock_post'], 1)
                    self.assertEqual(result['model_counts']['real_post'], 0)
                    self.assertEqual(result['cleanup_pending'], 0)
                    self.assertFalse((out / 'ready.json').exists())
                    self.assertTrue(json.loads((out / 'closed.json').read_text(encoding="utf-8"))['listener_closed'])
                    self.assertEqual(json.loads((out / 'result.json').read_text(encoding="utf-8")), result)
                    self.assertEqual(len(state['terminals']), 1)
                finally:
                    if process.returncode is None:
                        process.terminate()
                        await asyncio.wait_for(process.communicate(), 5)


@asynccontextmanager
async def controlled_mock(delay=0, variant='success'):
    """Replace only local HTTP transport setup, not client/parser/selection."""
    from unittest.mock import patch
    state = dict(posts=[], started=asyncio.Event())
    async def prepare(model):
        async def complete(request):
            state['posts'].append(await request.json())
            state['started'].set()
            await asyncio.sleep(delay)
            if variant == 'http-error': return web.Response(status=503)
            if variant == 'redirect': return web.Response(status=307, headers={'Location': '/not-followed'})
            if variant == 'malformed': return web.Response(text='invalid JSON')
            content = model.mock_content
            if variant == 'actions': content = '{"response":"MOCK","actions":[{"skill":"unsafe"}]}'
            return web.json_response(s2.core.mock_envelope(content=content))
        app = web.Application(client_max_size=65536)
        app.router.add_post('/v1/chat/completions', complete)
        model.runner = web.AppRunner(app, access_log=None, shutdown_timeout=.2)
        await model.runner.setup()
        site = web.TCPSite(model.runner, '127.0.0.1', 0)
        await site.start()
        model.base = f'http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/v1'
    with patch.object(s2.core.ModelClient, 'prepare', prepare):
        yield state


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wav = wav(Path(self.tmp.name) / 'silence.wav')

    def tearDown(self):
        self.tmp.cleanup()

    def test_mode_endpoint_and_time_bounds(self):
        for changes in (dict(mario_mode='auto'), dict(mario_mode='real'), dict(protocol='realtime'),
                        dict(mario_base_url='http://127.0.0.1:123/v1'), dict(session_s=121),
                        dict(lease_s=181), dict(model_timeout_s=31), dict(tail_s=float('nan')),
                        dict(test_loopback=1), dict(nonsensitive_test=False),
                        dict(live_url='ws://localhost:1/v1/live/sessions'),
                        dict(live_url='ws://127.0.0.1:1/v1/realtime'),
                        dict(live_url='ws://127.0.0.1:1/v1/live/sessions?secret=x'),
                        dict(live_url='ws://127.0.0.1:1/v1/live/sessions', test_loopback=False)):
            with self.subTest(changes=changes), self.assertRaises(s2.Error): config(self.wav, **changes)
        self.assertEqual(config(self.wav).audio().info['samples'], 2400)
        remote = config(self.wav, live_url='wss://fixture.invalid/v1/live/sessions', test_loopback=False)
        with self.assertRaises(s2.Error): remote.audio()  # Loopback silence exception cannot escape.

    def test_fixed_source_hash_and_private_audio_reject_tampering(self):
        from unittest.mock import patch
        bad = Path(self.tmp.name) / 'contract.json'
        bad.write_text('{}', encoding="utf-8")
        with patch.object(s2, 'CONTRACT', bad), self.assertRaises(s2.Error): s2.load_contract()
        with self.assertRaises(s2.Error): s2.core.private_path(SOURCE)
        with self.assertRaises(s2.Error): config(SOURCE).audio()

    def receipt(self, path):
        return dict(schema='sophon-s2-owned-fixture-v18', owner='html-v18-windows-s2', nonsensitive=True,
                    contract_sha256=s2.CONTRACT_SHA256, utterance_sha256=s2.core.digest(s2.load_contract()['question']),
                    origin=dict(method='Windows System.Speech stock voice', voice='fixture-stock-voice',
                                cloud=False, human_recording=False), audio=s2.replay.load_wav(path).info)

    def test_real_receipt_loader_binds_wav_pcm_question_contract_and_origin(self):
        # Controlled local fixture exercises validation, not actual TTS provenance.
        owned = wav(Path(self.tmp.name) / 'owned.wav', samples=4800)
        receipt = self.receipt(owned)
        path = Path(self.tmp.name) / 'receipt.json'
        cfg = config(owned, fixture_receipt=str(path))
        path.write_text(json.dumps(receipt), encoding='utf-8')
        self.assertEqual(cfg.audio().info, receipt['audio'])
        for mutation in ('question', 'contract', 'pcm', 'wav', 'cloud', 'human', 'owner', 'voice'):
            bad = copy.deepcopy(receipt)
            if mutation == 'question': bad['utterance_sha256'] = '0' * 64
            if mutation == 'contract': bad['contract_sha256'] = '0' * 64
            if mutation == 'pcm': bad['audio']['pcm_sha256'] = '0' * 64
            if mutation == 'wav': bad['audio']['sha256'] = '0' * 64
            if mutation == 'cloud': bad['origin']['cloud'] = True
            if mutation == 'human': bad['origin']['human_recording'] = True
            if mutation == 'owner': bad['owner'] = 'other'
            if mutation == 'voice': bad['origin']['voice'] = ''
            path.write_text(json.dumps(bad), encoding='utf-8')
            with self.subTest(mutation=mutation), self.assertRaises(s2.Error): cfg.audio()
        path.write_text('{"schema":"one","schema":"two"}', encoding="utf-8")
        with self.assertRaises(s2.replay.ReplayError): cfg.audio()
        path.write_bytes(b'x' * 16385)
        with self.assertRaises(s2.replay.ReplayError): cfg.audio()

    def test_private_link_escape_rejected(self):
        target = Path(self.tmp.name) / 'target'
        target.mkdir()
        wav(target / 'silence.wav')
        link = Path(self.tmp.name) / 'linked'
        if sys.platform == 'win32':
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        else:
            link.symlink_to(target, target_is_directory=True)
        try:
            with self.assertRaises(s2.replay.ReplayError): config(link / 'silence.wav').audio()
        finally:
            if sys.platform == 'win32': os.rmdir(link)
            else: link.unlink()


class LimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_event_metadata_audio_limits_and_unknown_type_capture(self):
        from unittest.mock import patch
        import base64
        cases = (
            ('events', dict(type='session.future.bounded'), 4096, 'live-event-limit'),
            ('metadata', dict(type='session.future.bounded', ignored='x' * 800000), 4, 'live-metadata-limit'),
            ('audio', dict(type='session.output_audio.delta', delta=base64.b64encode(bytes(524288)).decode()),
             65, 'live-output-pcm-limit'),
            ('bad-audio', dict(type='session.output_audio.delta', delta='!'), 1, 'invalid-live-output-pcm'),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = wav(Path(tmp) / 'silent.wav')
            for name, ev, count, expected in cases:
                with self.subTest(name=name):
                    packets = iter([json.dumps(handshake())] + [json.dumps(ev)] * count)
                    class Wire:
                        closed = False
                        async def send(self, raw): pass
                        async def recv(self):
                            try: return next(packets)
                            except StopIteration: await asyncio.Future()
                        async def close(self): self.closed = True
                    transport = Wire()
                    async def connect(*args, **kw): return transport
                    cfg = config(path)
                    with patch.object(s2.core, 'connect_upstream', connect):
                        r = await s2.run_diagnostic(cfg, cfg.audio())
                    self.assertEqual(r['error'], expected)
                    self.assertEqual(r['status'], 'failed')
                    self.assertTrue(transport.closed)
                    self.assertEqual(r['cleanup_pending'], 0)
                    self.assertEqual(r['model_counts']['mock_post'], 0)
                    self.assertLessEqual(len(r['timeline']), 4096)
                    self.assertNotIn('x' * 100, json.dumps(r['timeline']))


class StaleSnapshotTests(unittest.TestCase):
    def test_new_source_before_dispatch_rejects_old_horizon_snapshot(self):
        c = coordinator()
        p, done, d = wire()
        c.observe(p); c.observe(done)
        new = copy.deepcopy(p)
        new['event_id'] = 'piece2'
        q = new['query_evidence']
        q.update(event_seq=3, emitted_ns=14)
        q['source'].update(source_id='sess_s2:src:2', input_epoch=2,
                           input_range=[2400, 4800], frame_range=[1, 2], asr_range=[1600, 3200],
                           recognized_range=[1600, 3200], voiced_range=[1600, 3200])
        new.update(start_ms=100, end_ms=200)
        c.observe(new)
        d['delegation']['query_evidence'].update(event_seq=4, emitted_ns=15)
        with self.assertRaises(s2.Error): c.observe(d)
        self.assertIsNone(c.reserve())

    def test_custom_mock_requires_forced_mock_and_strict_empty_actions(self):
        from types import SimpleNamespace
        for mode in ('auto', 'real'):
            with self.assertRaises(s2.Error):
                s2.core.ModelClient(SimpleNamespace(mario_mode=mode), mock_content='{"response":"MOCK","actions":[]}')
        with self.assertRaises(s2.Error):
            s2.core.ModelClient(SimpleNamespace(mario_mode='mock'), mock_content='{"response":"MOCK","actions":[{}]}')
