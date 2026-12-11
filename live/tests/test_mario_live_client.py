"""ASR ownership and real isolated business loop; external I/O only mocked."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from live.sophon_live.mario_live_client import ASRWindow, ClientError, MarioLiveClient


def transcript(text='customer original', start=0, end=100):
    return {'type': 'session.input_transcript.delta', 'delta': text,
            'start_ms': start, 'end_ms': end, 'event_id': 'asr_' + str(start)}


def delegation(did='item_one', task='different thinker task'):
    return {'type': 'session.delegation.created', 'offset_ms': 200,
            'delegation': {'id': did, 'type': 'delegation', 'target': 'client', 'task': task}}


class WindowTests(unittest.TestCase):
    def test_original_query_and_source_not_task(self):
        w = ASRWindow(1000); w.add(transcript())
        self.assertEqual(w.query, 'customer original')
        self.assertEqual(w.sources[0]['event_id'], 'asr_0')
        self.assertEqual(w.sources[0]['start_ms'], 0)
        self.assertEqual(w.authority, 'inferred-single-fixture; not semantic-commit')

    def test_exact_source_replay_not_appended(self):
        w = ASRWindow(1000)
        self.assertTrue(w.add(transcript()))
        self.assertFalse(w.add(transcript()))
        self.assertEqual(w.query, 'customer original')

    def test_overlap_source_conflict_and_outside_input_rejected(self):
        for event in (transcript('conflicting'), transcript('later', 50, 150),
                      transcript('outside', 2200, 2300)):
            w = ASRWindow(1000); w.add(transcript())
            with self.assertRaises(ClientError): w.add(event)

    def test_missing_query_not_replaced_by_task(self):
        w = ASRWindow(1000)
        self.assertEqual(w.query, '')
        self.assertEqual(w.sources, [])

    def test_missing_timestamps_explicitly_recorded(self):
        w = ASRWindow(1000)
        w.add({'type': 'session.input_transcript.delta', 'delta': 'actual text'})
        self.assertIsNone(w.sources[0]['start_ms'])
        self.assertIsNone(w.sources[0]['event_id'])

    def test_bounded_utf8_and_source_metadata(self):
        w = ASRWindow(1000)
        for event in (transcript('x' * 8193), transcript('\ud800'),
                      transcript('', 0, 100), transcript('bad', True, 100)):
            with self.assertRaises(ClientError): w.add(event)


class RealClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        from live.sophon_live.mario_bridge import DevBindings, MarioFactory
        self.bindings = DevBindings.from_config(json.loads(os.environ['MARIO_TEST_BINDINGS']))
        self.temp = tempfile.TemporaryDirectory(dir=self.bindings.fixtures_root)
        self.responses, self.calls, self.sent = [], [], []
        self.entered, self.release = asyncio.Event(), None
        async def http(request):
            self.calls.append(json.loads(request.content)); self.entered.set()
            if self.release is not None:
                try: await self.release.wait()
                except asyncio.CancelledError: await self.release.wait()
            value = self.responses.pop(0)
            if isinstance(value, Exception): raise value
            return httpx.Response(200, json=value)
        self.factory = await MarioFactory.open(self.bindings, transport=httpx.MockTransport(http),
                                               resource_root=Path(self.temp.name))
        async def send(event, *, active=None):
            if active is None or active():
                self.sent.append(event); return True
            return False
        self.send = send
        self.client = await MarioLiveClient.open(self.factory, 'sess_client', send, input_duration_ms=1000, query_evidence='query_evidence_v1', input_rate=24000)
        self.client.input_finished()
        self.clients = [self.client]
        self.templates, self.replays = {}, {}

    async def asyncTearDown(self):
        if self.release: self.release.set()
        for c in self.clients:
            await c.close(); await c.close()
            self.assertFalse(c.bridge.drivers)
        await self.factory.close()
        self.assertFalse(self.factory.library.active_tasks)
        self.temp.cleanup()

    def reply(self, text='settled business reply', target=None, finish='stop'):
        actions = [] if target is None else [{'skill': 'script_jump', 'params': {'target_script': target}}]
        self.responses.append({'choices': [{'message': {'content': json.dumps({'response': text, 'actions': actions})},
                                           'finish_reason': finish}]})

    async def feed(self, client=None, text='customer original'):
        # v16 consumer fixtures explicitly include negotiated source completion;
        # real gateway production is independently checked in test_live_query_contract.
        from live.tests.test_live_query_contract import wire_fixture
        client = client or self.client
        piece, complete, event = wire_fixture(text, sid=client.session_id)
        base, stamp = client.window.sequence, max(client.window.emitted_ns, 10)
        for index, item in enumerate((piece, complete, event), 1):
            q = item.get('query_evidence') or item['delegation']['query_evidence']
            q.update(event_seq=base+index, emitted_ns=stamp+index)
            item['event_id'] = 'fixture_' + str(base+index)
        await client.on_event(piece); await client.on_event(complete)
        self.templates[client] = event

    async def created(self, did='item_one', task='different thinker task', client=None):
        import copy
        from live.tests.test_live_query_contract import wire_fixture
        client = client or self.client
        key = (client, did, task)
        if key in self.replays:
            event = self.replays[key]
        else:
            event = copy.deepcopy(self.templates.get(client) or wire_fixture(sid=client.session_id)[2])
            q = event['delegation']['query_evidence']
            if client not in self.templates:
                q.update(status='unavailable', sources=[], query=None)
            q.update(delegation_id=did, event_seq=client.window.sequence+1,
                     emitted_ns=max(client.window.emitted_ns+1, 20))
            event['event_id'] = 'deleg_' + str(len(self.replays))
            event['delegation'].update(id=did, task=task)
            self.replays[key] = event
        await client.on_event(event)

    async def ready(self):
        await self.feed()
        await self.created()
        await self.client.drain()

    def state(self, client=None):
        return self.factory.library.manager.get_session((client or self.client).bridge.uid)

    async def test_original_asr_history_task_context_and_ack_ids(self):
        self.reply(); await self.ready()
        self.assertEqual(self.state().global_history[0].user_text, 'customer original')
        self.assertNotIn('different thinker task', self.calls[0]['messages'][0]['content'])
        receipt = self.client.snapshot()
        self.assertEqual(receipt['delegations'][0]['task_sha256'], hashlib.sha256(b'different thinker task').hexdigest())
        self.assertEqual(receipt['state']['revision'], 1)
        event = self.sent[0]
        self.assertEqual(event['type'], 'session.commentary.append')
        self.assertEqual(event['delegation_id'], 'item_one')
        self.assertFalse(self.client.accepted)
        await self.client.on_event({'type': 'session.commentary.appended', 'client_event_id': 'other'})
        self.assertFalse(self.client.accepted)
        await self.client.on_event({'type': 'session.commentary.appended', 'client_event_id': event['event_id']})
        self.assertTrue(self.client.accepted)
        self.assertEqual(self.client.snapshot()['delegations'][0]['ack_event_id'], event['event_id'])

    async def test_repeated_id_and_new_id_same_content_no_second_call(self):
        self.reply(); await self.ready()
        await self.created()
        await self.created('item_replay')
        await self.client.drain()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(self.sent), 1)

    async def test_conflicting_id_fails_closed_without_model(self):
        await self.created()
        with self.assertRaises(ClientError): await self.created(task='changed task')
        await self.client.drain()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state().revision, 0)

    async def test_missing_query_fails_closed_no_business_state(self):
        self.client.query_wait_s = 0.01
        await self.created(); await self.client.drain()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state().revision, 0)
        self.assertEqual(self.client.snapshot()['status'], 'missing-query')

    async def test_query_can_arrive_after_delegation_without_task_substitution(self):
        self.reply()
        await self.created(); await asyncio.sleep(0)
        await self.feed(); await self.client.drain()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state().revision, 0)
        self.assertEqual(self.client.status, 'missing-query')

    async def test_overlapping_asr_rejects_before_call(self):
        await self.feed()
        with self.assertRaises(ClientError): await self.client.on_event(transcript('conflict'))
        self.assertEqual(self.calls, [])

    async def test_new_asr_during_model_invalidates_and_drains_suppressing_provider(self):
        self.reply(); self.release = asyncio.Event()
        await self.feed(); await self.created()
        await self.entered.wait()
        with self.assertRaises(ClientError): await self.client.on_event(transcript('new turn', 200, 300))
        self.release.set(); await self.client.drain()
        self.assertEqual(self.state().revision, 0)
        self.assertEqual(self.sent, [])

    async def test_superseding_task_invalidates_without_second_request(self):
        self.reply(); self.release = asyncio.Event()
        await self.feed(); await self.created()
        await self.entered.wait()
        with self.assertRaises(ClientError): await self.created('replacement', 'other task')
        self.release.set(); await self.client.drain()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.state().revision, 0)
        self.assertFalse(self.sent)

    async def test_cancel_close_late_provider_no_send_or_commit(self):
        self.reply(); self.release = asyncio.Event()
        await self.feed(); await self.created()
        await self.entered.wait()
        task = asyncio.create_task(self.client.close()); await asyncio.sleep(0)
        self.release.set(); await task
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.state())
        self.assertEqual(self.client.snapshot()['state']['revision'], 0)

    async def test_truncation_and_late_failure_preserve_factual_commits(self):
        self.reply('opening', 'Script_4'); self.reply('invalid', finish='length')
        await self.ready()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.state().revision, 1)
        self.assertEqual(self.state().current_script, 'Script_4')
        self.assertEqual(self.state().global_history[0].mario_text, 'opening')
        self.assertEqual(self.sent, [])
        self.assertEqual(self.client.snapshot()['status'], 'business-failed')

    async def test_http_exception_no_commentary_or_commit(self):
        self.responses.append(RuntimeError('private provider detail')); await self.ready()
        self.assertEqual(self.state().revision, 0)
        self.assertEqual(self.sent, [])
        self.assertNotIn('private', json.dumps(self.client.snapshot()))

    async def test_budget_exhaustion_no_http_or_state(self):
        ledger = Path(self.temp.name)/'budget.json'
        ledger.write_text(json.dumps({'maximum': 6, 'attempts': [{} for _ in range(6)]}), encoding="utf-8")
        await self.ready()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state().revision, 0)
        self.assertFalse(self.sent)

    async def test_two_sessions_isolated_uids_and_revisions(self):
        other = await MarioLiveClient.open(self.factory, 'sess_two', self.send, input_duration_ms=1000, query_evidence='query_evidence_v1', input_rate=24000)
        self.clients.append(other); other.input_finished()
        self.reply('first'); await self.ready(); self.reply('second')
        await self.feed(other, 'second original'); await self.created('second', client=other)
        await other.drain()
        self.assertNotEqual(other.bridge.uid, self.client.bridge.uid)
        self.assertEqual(self.state(other).global_history[0].user_text, 'second original')
        self.assertEqual(self.state().global_history[0].user_text, 'customer original')

    async def test_replay_uses_actual_bridge_preserves_pcm_and_correlates_ack(self):
        from live.tests.test_live_replay import replay, Socket, Clock, wav_bytes
        import base64
        self.reply()
        clock = Clock()
        from live.tests.test_live_query_contract import wire_fixture
        socket = Socket(after_audio=list(wire_fixture(sid='fake-session'))); socket.clock = clock
        socket.ack['session']['query_evidence'] = 'query_evidence_v1'
        send = socket.send
        async def ws_send(raw):
            event = json.loads(raw)
            await send(raw)
            if event['type'] == 'session.commentary.append':
                socket.queue.put_nowait(json.dumps({'type': 'session.commentary.appended',
                                                    'client_event_id': event['event_id']}))
                socket.queue.put_nowait(json.dumps({'type': 'session.output_audio.delta',
                                                    'delta': base64.b64encode(b'\x00\x10').decode()}))
        socket.send = ws_send
        async def connect(url, **options): return socket
        async def sleep(delay):
            clock.now += delay
            await asyncio.sleep(0.003)
        path = Path(self.temp.name)/'input.wav'; path.write_bytes(wav_bytes())
        audio = replay.load_wav(path)
        run = await replay.run_replay(audio, Path(self.temp.name)/'out',
                    'wss://example.invalid/v1/live/sessions', tail_s=30,
                    mario_factory=self.factory, connector=connect, clock=clock, sleep=sleep, query_evidence=True)
        receipt = replay.inspect_run(run)
        self.assertEqual(receipt['status'], 'complete')
        self.assertEqual(receipt['mario']['state']['revision'], 1)
        records = receipt['mario']['delegations']
        self.assertEqual(records[0]['commentary_event_id'], records[0]['ack_event_id'])
        pcm = b''.join(base64.b64decode(e['audio']) for e, _ in socket.sent
                       if e['type'] == 'session.input_audio.append')
        self.assertEqual(pcm[:len(audio.pcm)], audio.pcm)
        self.assertEqual(set(pcm[len(audio.pcm):]), {0})
        self.assertLess(receipt['counts']['tail_sent_samples'], 30 * 24000)
        self.assertTrue(socket.closed)

    async def test_replay_missing_query_does_not_turn_task_into_business_success(self):
        from live.tests.test_live_replay import replay, Socket, Clock, wav_bytes
        clock = Clock(); socket = Socket(after_audio=[delegation()]); socket.clock = clock
        socket.ack['session']['query_evidence'] = 'query_evidence_v1'
        async def connect(url, **options): return socket
        async def sleep(delay):
            clock.now += delay
            await asyncio.sleep(0)
        path = Path(self.temp.name)/'input.wav'; path.write_bytes(wav_bytes())
        with self.assertRaises(replay.ReplayError):
            await replay.run_replay(replay.load_wav(path), Path(self.temp.name)/'out',
                    'wss://example.invalid/v1/live/sessions', tail_s=0,
                    mario_factory=self.factory, connector=connect, clock=clock, sleep=sleep, query_evidence=True)
        self.assertEqual(self.calls, [])
        self.assertTrue(socket.closed)

    async def test_send_lock_fence_prevents_stale_commentary(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def send(event, *, active=None):
            entered.set(); await release.wait()
            if active is not None and not active(): return False
            self.sent.append(event); return True
        other = await MarioLiveClient.open(self.factory, 'sess_lock', send, input_duration_ms=1000, query_evidence='query_evidence_v1', input_rate=24000)
        self.clients.append(other); other.input_finished(); self.reply()
        await self.feed(other); await self.created(client=other)
        await entered.wait(); other.invalidate('cancelled'); release.set()
        await other.drain()
        self.assertFalse(self.sent)
        # Generation was already factually committed before transport cancellation.
        self.assertEqual(self.state(other).revision, 1)

    async def test_actual_gateway_snapshot_reaches_real_history_not_thinker_task(self):
        import base64
        import numpy as np
        from types import SimpleNamespace
        from live.sophon_live.gateway import LiveSession
        from live.tests.test_mario_integration import MemoryEngine, MemoryWS
        g = LiveSession(MemoryWS(), SimpleNamespace(), lambda _: 'actual fake ASR original', asyncio.Lock())
        g.id = self.client.session_id; g.rate = 24000; g.query_evidence = 'query_evidence_v1'
        g.started = True; g.engine = MemoryEngine()
        async def send_audio(a): pass
        g.engine.send_audio = send_audio
        self.reply()
        try:
            await g.on_event({'type':'session.input_audio.append',
                              'audio':base64.b64encode(np.full(7200,6000,dtype='<i2').tobytes()).decode()})
            await g._delegate({'call_id':'actual_call','arguments':{'task':'not the original query'}})
            for event in g.ws.events: await self.client.on_event(event)
            await self.client.drain()
            self.assertEqual(self.state().global_history[0].user_text,'actual fake ASR original')
            self.assertNotIn('not the original query',self.calls[0]['messages'][0]['content'])
            self.assertEqual(self.client.snapshot()['asr_sources'][0]['source_id'],g.id+':src:1')
            self.assertEqual(len(self.calls),1)
        finally: await g.close('offline-done')

    async def test_observed_overlapping_asr_window_cannot_be_revived_by_delegation(self):
        other = await MarioLiveClient.open(self.factory, 'sess_overlap', self.send, input_duration_ms=6729.5)
        self.clients.append(other); other.input_finished()
        # Reproduce actual timestamp geometry, not private live transcript text.
        await other.on_event(transcript('offline sample', 3240, 3608))
        with self.assertRaises(ClientError):
            await other.on_event(transcript('overlap sample', 3200, 3535))
        with self.assertRaises(ClientError):
            await other.on_event(delegation())
        await other.drain()
        receipt = other.snapshot()
        self.assertEqual(receipt['asr_rejection']['start_ms'], 3200)
        self.assertEqual(receipt['asr_rejection']['end_ms'], 3535)
        self.assertEqual(receipt['state']['revision'], 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.sent, [])


class PublicSourceTests(unittest.IsolatedAsyncioTestCase):
    """Execute only the actual source-only ASR method; no gateway imports/model."""
    def producer(self):
        import ast
        import re
        from types import SimpleNamespace
        path = Path(__file__).resolve().parents[1] / 'sophon_live/gateway.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'LiveSession')
        method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_asr')
        split = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'split_pieces')
        cjk = next(n for n in tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'CJK' for t in n.targets))
        namespace = {'asyncio': asyncio, 're': re, 'log': SimpleNamespace(info=lambda *a: None)}
        exec(compile(ast.Module(body=[cjk, split, method], type_ignores=[]), str(path), 'exec'), namespace)
        cut = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '_cut_user')
        origin = next(n.value for n in ast.walk(cut) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 't0' for t in n.targets))
        return namespace['_asr'], compile(ast.Expression(origin), str(path), 'eval')

    async def test_actual_producer_chunks_are_ordered_subdivisions_without_source_finality(self):
        from types import SimpleNamespace
        method, _ = self.producer()
        events = []
        async def send(event): events.append(event)
        owner = SimpleNamespace(id='offline-source', asr_lock=asyncio.Lock(), asr=lambda _: '甲乙丙丁戊己庚辛壬癸子丑。', send=send,
                                closed=False, _diag=SimpleNamespace(event=lambda *args, **kwargs: None))
        async with asyncio.timeout(3):
            await method(owner, SimpleNamespace(size=1), 3240, 5820)
        self.assertEqual(len(events), 7)
        self.assertEqual([(e['start_ms'], e['end_ms']) for e in events],
                         [(3240 + 368*i, 3240 + 368*(i+1)) for i in range(7)])
        self.assertEqual(set(events[0]), {'type', 'delta', 'start_ms', 'end_ms'})
        window = ASRWindow(6729.5)
        for i, event in enumerate(events):
            # LiveSession.send adds an event ID, not a segment/revision identity.
            self.assertTrue(window.add(dict(event, event_id='ev_offline_' + str(i))))
        self.assertEqual(window.query, '甲乙丙丁戊己庚辛壬癸子丑。')
        self.assertEqual(window.authority, 'inferred-single-fixture; not semantic-commit')

    async def test_zero_origin_clock_expression_can_make_disjoint_cuts_overlap(self):
        from types import SimpleNamespace
        _, expression = self.producer()
        first = eval(expression, {}, {'self': SimpleNamespace(user_t0=0, timeline_ms=3200)})
        second = eval(expression, {}, {'self': SimpleNamespace(user_t0=3200, timeline_ms=7000)})
        self.assertEqual((first + 40, first + 2620), (40, 2620))
        self.assertLess(first + 2620, second)
        self.assertEqual(second, 3200)
        # v16 fixes the local zero origin; the old overlap guard remains.
        # This does NOT establish these were the loaded
        # server's cuts, nor authority to merge the observed live ASR.
        window = ASRWindow(6729.5)
        window.add(transcript('offline first', 3240, 3608))
        with self.assertRaises(ClientError): window.add(transcript('offline second', 3200, 3535))


class AdditionalWindowTests(unittest.TestCase):
    def test_identical_duplicate_at_query_byte_limit_is_idempotent(self):
        window = ASRWindow(1000)
        event = transcript('x' * 8192)
        self.assertTrue(window.add(event))
        self.assertFalse(window.add(event))
        self.assertEqual(len(window.query), 8192)
        self.assertEqual(len(window.sources), 1)

    def test_same_window_distinct_ids_and_prefix_revision_have_no_public_authority(self):
        for text in ('first', 'first revised'):
            window = ASRWindow(1000)
            window.add(transcript('first'))
            event = dict(transcript(text), event_id='distinct-event')
            with self.assertRaises(ClientError): window.add(event)
            self.assertEqual(window.query, 'first')
            self.assertEqual(len(window.sources), 1)


class OfflineFactory:
    """Real bridge/runtime, unavailable external library; no substitute business."""
    def __init__(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        self.bridges = set()
        self.library = SimpleNamespace(
            manager=SimpleNamespace(get_session=lambda uid: None), last_outcomes={},
            run=AsyncMock(side_effect=AssertionError('Business must not execute in this ownership test.')),
            release_session=AsyncMock())

    async def create(self, session_id, emit):
        from live.sophon_live.mario_bridge import SessionBridge
        bridge = SessionBridge(self, 'offline_' + session_id, session_id, emit)
        self.bridges.add(bridge)
        return bridge


class OfflineOwnershipTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_suppressing_owned_source_drain_has_a_bound_and_retained_owner(self):
        factory = OfflineFactory()
        async def send(*args, **kwargs): raise AssertionError('No commentary allowed.')
        client = await MarioLiveClient.open(factory, 'offline_close', send, input_duration_ms=1000)
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        async def source():
            entered.set()
            for _ in range(32):
                try:
                    await release.wait()
                    break
                except asyncio.CancelledError:
                    cancelled.set()
        client.worker = asyncio.create_task(source(), name='offline-owned-source')
        client.close_timeout_s = 0.03
        attempt = None
        try:
            async with asyncio.timeout(3): await entered.wait()
            attempt = asyncio.create_task(client.close())
            done, _ = await asyncio.wait((attempt,), timeout=0.2)
            self.assertIn(attempt, done, 'Client close exceeded its drain budget.')
            with self.assertRaises(TimeoutError): await attempt
            self.assertTrue(cancelled.is_set())
            self.assertTrue(client.closed)
            self.assertTrue(client.invalidated)
            self.assertFalse(client._close_task.done())
            self.assertTrue(client.snapshot()['cleanup_pending'])
            factory.library.run.assert_not_called()
        finally:
            release.set()
            if attempt is not None:
                await asyncio.gather(attempt, return_exceptions=True)
            # The 30 ms budget above tests the stalled-owner fence, not the
            # scheduler-dependent final teardown after releasing that owner.
            client.close_timeout_s = MarioLiveClient.close_timeout_s
            async with asyncio.timeout(3): await client.close()
        self.assertFalse(factory.bridges)
        self.assertFalse(client.snapshot()['cleanup_pending'])

    async def test_early_wait_wakeup_does_not_expire_cleanup_budget(self):
        from unittest.mock import patch
        factory = OfflineFactory()
        async def send(*args, **kwargs): raise AssertionError('No commentary allowed.')
        client = await MarioLiveClient.open(factory, 'offline_early_timer', send, input_duration_ms=1000)
        original_wait = asyncio.wait
        calls = 0
        async def early_wait(tasks, *, timeout):
            nonlocal calls
            calls += 1
            if calls == 1:
                return set(), set(tasks)
            return await original_wait(tasks, timeout=timeout)
        try:
            with patch('live.sophon_live.mario_live_client.asyncio.wait', side_effect=early_wait):
                await client.close()
            self.assertGreaterEqual(calls, 2)
            self.assertFalse(client.snapshot()['cleanup_pending'])
            self.assertFalse(factory.bridges)
            factory.library.run.assert_not_called()
        finally:
            if client._close_task is not None:
                async with asyncio.timeout(3):
                    await asyncio.shield(client._close_task)

    async def test_missing_query_and_ambiguous_revision_never_enter_business_two_sessions(self):
        factory = OfflineFactory()
        async def send(*args, **kwargs): raise AssertionError('No commentary allowed.')
        first = await MarioLiveClient.open(factory, 'offline_missing', send, input_duration_ms=1000)
        second = await MarioLiveClient.open(factory, 'offline_revision', send, input_duration_ms=1000)
        first.query_wait_s = 0.01
        try:
            first.input_finished()
            await first.on_event(delegation())
            async with asyncio.timeout(3): await first.drain()
            self.assertEqual(first.status, 'missing-query')
            await second.on_event(transcript('offline prefix'))
            with self.assertRaises(ClientError):
                await second.on_event(dict(transcript('offline prefix revision'), event_id='different-source'))
            with self.assertRaises(ClientError): await second.on_event(delegation())
            self.assertTrue(second.invalidated)
            self.assertEqual(second.window.query, 'offline prefix')
            factory.library.run.assert_not_called()
            self.assertNotEqual(first.bridge.uid, second.bridge.uid)
        finally:
            async with asyncio.timeout(3):
                await first.close()
                await second.close()
        self.assertFalse(factory.bridges)

    async def test_unresolved_original_asr_is_bounded_memory_only_not_task_or_business(self):
        factory = OfflineFactory()
        async def send(*args, **kwargs): raise AssertionError('No commentary allowed.')
        client = await MarioLiveClient.open(factory, 'offline_raw_context', send, input_duration_ms=1000)
        try:
            await client.on_event(transcript('accepted original prefix'))
            with self.assertRaises(ClientError):
                await client.on_event(dict(transcript('unresolved original piece'), event_id='distinct'))
            self.assertEqual(client.window.query, 'accepted original prefix')
            self.assertEqual(client.unresolved_asr_text, 'unresolved original piece')
            with self.assertRaises(ClientError): await client.on_event(delegation())
            receipt = json.dumps(client.snapshot())
            self.assertNotIn('accepted original prefix', receipt)
            self.assertNotIn('unresolved original piece', receipt)
            self.assertNotIn('different thinker task', receipt)
            self.assertEqual(client.rejected_source['sha256'],
                             hashlib.sha256(b'unresolved original piece').hexdigest())
            factory.library.run.assert_not_called()
        finally: await client.close()

    async def test_oversize_unresolved_text_not_retained(self):
        factory = OfflineFactory()
        async def send(*args, **kwargs): raise AssertionError('No commentary allowed.')
        client = await MarioLiveClient.open(factory, 'offline_oversize', send, input_duration_ms=1000)
        try:
            with self.assertRaises(ClientError): await client.on_event(transcript('x' * 8193))
            self.assertIsNone(client.unresolved_asr_text)
            self.assertIsNone(client.rejected_source['sha256'])
            factory.library.run.assert_not_called()
        finally: await client.close()
