"""Versioned Live producer/consumer checks. Only ASR and transport are faked."""
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from live.sophon_live.mario_live_client import ClientError, QueryEvidence, digest

VERSION = 'query_evidence_v1'


def clock(sid='sess_contract', rate=24000):
    return {'input_domain': sid + ':accepted_pcm', 'input_rate': rate,
            'asr_domain': sid + ':asr_16k', 'asr_rate': 16000, 'unit': 'sample', 'origin': 0}


def wire_fixture(text='customer original', sid='sess_contract'):
    """Nonprivate wire fixture, not a replacement producer/ownership algorithm."""
    source = {'source_id': sid + ':src:1', 'input_epoch': 1, 'revision': 1,
              'input_range': [0, 7200], 'frame_range': [0, 1], 'asr_range': [0, 4800],
              'idle_samples': 0, 'rounding_error_num': 0, 'accepted_ns': 10,
              'recognized_range': [0, 4800], 'voiced_range': [0, 4800]}
    def envelope(seq):
        return {'version': VERSION, 'session_id': sid, 'clock': clock(sid),
                'event_seq': seq, 'emitted_ns': 10 + seq}
    piece = {'type': 'session.input_transcript.delta', 'event_id': 'piece_1', 'delta': text,
             'start_ms': 0, 'end_ms': 300, 'query_evidence': dict(envelope(1), source=source,
             piece_index=0, piece_count=1, text_sha256=digest(text))}
    result = {'source': source, 'status': 'complete', 'piece_count': 1, 'text_sha256': digest(text)}
    completed = {'type': 'session.input_transcript.completed', 'event_id': 'completed_1',
                 'query_evidence': dict(envelope(2), **result)}
    snapshot = dict(envelope(3), delegation_id='item_one', status='complete-through-input-horizon',
                    authority='asr-only; not semantic-commit', sources=[result],
                    input_horizon={'input_samples': 7200, 'input_frames': 1, 'asr_samples': 4800},
                    query={'text': text, 'sha256': digest(text)})
    delegation = {'type': 'session.delegation.created', 'event_id': 'delegation_1', 'offset_ms': 0,
                  'delegation': {'id': 'item_one', 'type': 'delegation', 'target': 'client',
                                 'task': 'different thinker task', 'query_evidence': snapshot}}
    return piece, completed, delegation


class EvidenceTests(unittest.TestCase):
    def owner(self, sid='sess_contract'):
        return QueryEvidence(sid, 24000)

    def test_complete_actual_sources_separate_query_and_task(self):
        owner = self.owner(); p, c, d = wire_fixture()
        owner.add(p); owner.complete(c)
        self.assertEqual(owner.bind(d), 'customer original')
        self.assertNotEqual(owner.query, d['delegation']['task'])

    def test_no_completion_never_ready(self):
        owner = self.owner(); p, c, d = wire_fixture(); owner.add(p)
        with self.assertRaises(ClientError): owner.bind(d)

    def test_duplicate_is_idempotent_conflict_or_revision_rejected(self):
        owner = self.owner(); p, c, d = wire_fixture()
        self.assertTrue(owner.add(p)); self.assertFalse(owner.add(p))
        for change in ('delta', 'revision', 'hash'):
            bad = copy.deepcopy(p)
            if change == 'delta': bad['delta'] = 'replacement'
            if change == 'revision': bad['query_evidence']['source']['revision'] = 2
            if change == 'hash': bad['query_evidence']['text_sha256'] = '0' * 64
            with self.assertRaises(ClientError): owner.add(bad)

    def test_session_clock_range_hash_and_version_fail_closed(self):
        for change in ('session', 'clock', 'range', 'drift', 'version', 'missing'):
            owner = self.owner(); p, c, d = wire_fixture()
            q = p['query_evidence']
            if change == 'session': q['session_id'] = 'other'
            if change == 'clock': q['clock']['asr_domain'] = 'wall'
            if change == 'range': q['source']['asr_range'] = [5, 0]
            if change == 'drift': q['source']['rounding_error_num'] = 12
            if change == 'version': q['version'] = 'v99'
            if change == 'missing': del p['query_evidence']
            with self.subTest(change=change), self.assertRaises(ClientError): owner.add(p)


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import numpy as np
        from live.sophon_live import gateway
        from live.tests.test_mario_integration import MemoryEngine, MemoryWS
        self.np, self.gateway, self.sessions = np, gateway, []
        class Engine(MemoryEngine):
            async def send_audio(self, a):
                self.samples = getattr(self, 'samples', 0) + a.size
            async def start(self, **kwargs):
                pass
        self.Engine, self.WS = Engine, MemoryWS
        self.session = self.new_session()

    def new_session(self, asr=lambda a: 'customer original', rate=24000):
        session = self.gateway.LiveSession(self.WS(), SimpleNamespace(engine='unused', bridge='unused'), asr, asyncio.Lock())
        session.engine = self.Engine(); session.started = True
        session.query_evidence = VERSION; session.rate = rate
        self.sessions.append(session)
        return session

    async def asyncTearDown(self):
        for s in self.sessions:
            await asyncio.wait_for(s.close('offline-done'), 3)
            await s.close('repeat')
            self.assertFalse(s._owned)
            self.assertTrue(s.engine.closed)

    async def feed(self, n=7200, session=None, value=6000):
        import base64
        s = session or self.session
        raw = self.np.full(n, value, dtype='<i2').tobytes()
        await s.on_event({'type': 'session.input_audio.append', 'audio': base64.b64encode(raw).decode()})

    async def delegate(self, call='call_one', session=None):
        s = session or self.session
        await s._delegate({'call_id': call, 'arguments': {'task': 'different thinker task'}})
        return next(e for e in reversed(s.ws.events) if e['type'] == 'session.delegation.created')

    def consume(self, session=None):
        s = session or self.session; observer = QueryEvidence(s.id, s.rate)
        for e in s.ws.events:
            if e['type'] == 'session.input_transcript.delta': observer.add(e)
            elif e['type'] == 'session.input_transcript.completed': observer.complete(e)
            elif e['type'] == 'session.delegation.created': observer.bind(e)
        return observer

    async def test_acceptance_id_precedes_async_asr_and_zero_sample_origin(self):
        s = self.session; s.timeline_ms = 9000
        await self.feed()
        self.assertEqual(s._source['source_id'], s.id + ':src:1')
        self.assertEqual(s._source['asr_range'], [0, 4800])
        self.assertFalse(s._sources)
        event = await self.delegate()
        self.assertEqual(self.consume().query, 'customer original')
        self.assertEqual(event['delegation']['query_evidence']['input_horizon'],
                         {'input_samples': 7200, 'input_frames': 1, 'asr_samples': 4800})
        self.assertEqual(s.ws.events[0]['start_ms'], 0)

    async def test_first_output_cut_is_bound_without_old_question_fallback(self):
        s = self.session
        await self.feed(); pump = s._spawn(s._engine_events())
        await s.engine.q.put({'t': 'text', 'rid': 'response_one', 'delta': 'lead in'})
        for _ in range(4): await asyncio.sleep(0)
        self.assertFalse(s.user_audio)
        event = await self.delegate()
        self.assertEqual(event['delegation']['query_evidence']['status'], 'complete-through-input-horizon')
        self.assertEqual(self.consume().query, 'customer original')
        event2 = await self.delegate('call_two')
        self.assertEqual(event2['delegation']['query_evidence']['status'], 'unavailable')
        self.assertFalse(pump.done())

    async def test_done_response_cannot_authorize_unrelated_later_delegation(self):
        s = self.session; await self.feed()
        s._spawn(s._engine_events())
        for e in ({'t': 'text', 'rid': 'r', 'delta': 'lead'}, {'t': 'done', 'rid': 'r'}):
            await s.engine.q.put(e)
        for _ in range(4): await asyncio.sleep(0)
        event = await self.delegate()
        self.assertEqual(event['delegation']['query_evidence']['status'], 'unavailable')

    async def test_two_cuts_have_distinct_source_ids_and_complete_ordered_assembly(self):
        s = self.session; s.asr = lambda a: 'recognized cut '
        await self.feed(); task1 = s._cut_user(); await task1
        await self.feed(); await self.delegate()
        owner = self.consume()
        self.assertEqual(owner.query, 'recognized cut recognized cut ')
        self.assertEqual([x['source_id'] for x in owner.sources], [s.id + ':src:1', s.id + ':src:2'])
        self.assertEqual([x['asr_range'] for x in owner.sources], [[0,4800],[4800,9600]])

    async def test_split_piece_index_count_hash_actual_producer(self):
        self.session.asr = lambda a: '甲' * 800
        await self.feed(); await self.delegate(); owner = self.consume()
        pieces = [e for e in self.session.ws.events if e['type'] == 'session.input_transcript.delta']
        self.assertEqual([p['query_evidence']['piece_index'] for p in pieces], [0,1,2])
        self.assertTrue(all(p['query_evidence']['piece_count'] == 3 for p in pieces))
        self.assertEqual(owner.query, '甲' * 800)
        self.assertTrue(all(len(json.dumps(e, ensure_ascii=False).encode()) <= 4096 for e in pieces))

    async def test_24k_rounding_and_idle_are_actual_separate_sample_coordinates(self):
        s = self.session
        for _ in range(3): await self.feed(2401)
        s._user(self.np.zeros(1600, self.np.float32))  # same idle-feed acceptance owner
        await self.delegate(); self.consume()
        source = next(iter(s._sources.values()))['source']
        self.assertEqual(source['input_range'], [0,7203])
        self.assertEqual(source['frame_range'], [0,3])
        self.assertEqual(source['idle_samples'], 1600)
        self.assertEqual(source['asr_range'][1], s.engine.samples + 1600)
        self.assertEqual(source['rounding_error_num'], (source['asr_range'][1]-1600)*24000-7203*16000)
        self.assertNotEqual(source['asr_range'][1], 7203)

    async def test_empty_no_input_missing_asr_and_failed_asr_explicit(self):
        for kind in ('no-input', 'silence', 'missing', 'failed'):
            s = self.session
            if kind == 'missing': s.asr = None
            if kind == 'failed':
                def fail(a): raise RuntimeError('private provider failure')
                s.asr = fail
            if kind != 'no-input': await self.feed(value=0 if kind == 'silence' else 6000)
            event = await self.delegate('call_' + kind)
            q = event['delegation']['query_evidence']
            self.assertEqual(q['status'], {'no-input':'unavailable','silence':'empty','missing':'unavailable','failed':'failed'}[kind])
            self.assertIsNone(q['query'])
            self.assertNotIn('private', json.dumps(s.ws.events))

    async def test_timeout_then_late_completion_cannot_rebind_published_delegation(self):
        s = self.session; await self.feed(); await s.asr_lock.acquire()
        with patch.object(self.gateway, 'QUERY_WAIT_S', 0.02):
            old = await self.delegate()
        frozen = json.dumps(old, sort_keys=True)
        self.assertEqual(old['delegation']['query_evidence']['status'], 'timeout')
        s.asr_lock.release(); await s.asr_task
        self.assertEqual(json.dumps(old, sort_keys=True), frozen)
        self.assertEqual(self.consume().query, '')
        newer = await self.delegate('late_call')
        self.assertEqual(newer['delegation']['query_evidence']['status'], 'unavailable')

    async def test_zero_length_input_creates_no_owner(self):
        await self.feed(0)
        self.assertIsNone(self.session._source)
        self.assertEqual(self.session.input_frames, 0)
        self.assertEqual(self.session.asr_samples, 0)

    async def test_two_sessions_never_share_source_or_clocks(self):
        other = self.new_session(); await self.feed(); await self.feed(session=other)
        await self.delegate(); await self.delegate(session=other)
        self.assertNotEqual(self.consume().sources, self.consume(other).sources)
        event = next(e for e in other.ws.events if e['type'] == 'session.input_transcript.delta')
        with self.assertRaises(ClientError): QueryEvidence(self.session.id, 24000).add(event)

    async def test_engine_duplicate_conflict_and_bounded_archive(self):
        s = self.session; await self.feed(); await self.delegate()
        await s._delegate({'call_id':'call_one','arguments':{'task':'different thinker task'}})
        self.assertEqual(len(s.deleg), 1)
        await s._delegate({'call_id':'call_one','arguments':{'task':'replacement'}})
        self.assertEqual(s.ws.events[-1]['type'], 'error')
        for i in range(9):
            await self.feed(value=0); await s._cut_user()
        self.assertLessEqual(len(s._sources), 8)
        self.assertLessEqual(len(s._query_unbound), 8)
        self.assertTrue(s._query_overflow)

    async def test_old_client_shape_and_zero_origin_bugfix_only(self):
        s = self.session; s.query_evidence = None
        s.user_t0 = 0; s.timeline_ms = 3200
        s.user_audio = [self.np.full(4800, 0.2, self.np.float32)]
        await s._cut_user(); await self.delegate()
        events = s.ws.events
        self.assertEqual(events[0]['start_ms'], 0)
        self.assertTrue(all('query_evidence' not in e and e['type'] != 'session.input_transcript.completed' for e in events))
        self.assertEqual(set(events[0]), {'type','delta','start_ms','end_ms','event_id'})
        self.assertEqual(set(events[-1]['delegation']), {'id','type','target','task'})

    async def test_negotiation_default_echo_unknown_and_internal_mode_rejected(self):
        s = self.session
        for requested, ok in ((None,True), (VERSION,True), ('v99',False)):
            s.started = False
            sess = {'audio': {'format': {'type':'audio/pcm','rate':24000}}}
            if requested is not None: sess['query_evidence'] = requested
            with patch.object(self.gateway, 'VllmOmniAdapter', return_value=s.engine) as adapter:
                self.assertEqual(await s.on_start({'session':sess}), ok)
                if not ok: adapter.assert_not_called()
            if ok:
                echoed = next(e for e in reversed(s.ws.events) if e['type']=='session.started')['session']
                self.assertEqual(echoed.get('query_evidence'), requested)
                for task in s.tasks: task.cancel()
                await asyncio.gather(*s.tasks, return_exceptions=True)
        s.args.mario_enabled = True
        with patch.object(self.gateway, 'VllmOmniAdapter') as adapter:
            self.assertFalse(await s.on_start({'session':{'query_evidence':VERSION}}))
            adapter.assert_not_called()

    async def test_close_cancels_waiters_and_drains_suppressed_ws_send(self):
        s = self.session; await self.feed(); entered, release = asyncio.Event(), asyncio.Event()
        original = s.ws.send
        async def send(raw):
            if json.loads(raw)['type'] == 'session.input_transcript.delta':
                entered.set()
                try: await release.wait()
                except asyncio.CancelledError: await release.wait()
            await original(raw)
        s.ws.send = send
        task = s._cut_user(); await asyncio.wait_for(entered.wait(), 2)
        closing = asyncio.create_task(s.close('test-close'))
        await asyncio.sleep(0); release.set(); await asyncio.wait_for(closing, 3)
        self.assertTrue(task.done()); self.assertFalse(s._owned)
        self.assertFalse(any(e['type']=='session.delegation.created' for e in s.ws.events))


class EvidenceBoundaryTests(unittest.TestCase):
    def test_out_of_order_missing_piece_and_bad_assembly(self):
        for case in ('order', 'missing', 'hash', 'snapshot', 'revision', 'horizon'):
            owner = QueryEvidence('sess_contract', 24000); p,c,d = wire_fixture()
            if case == 'order': p['query_evidence'].update(piece_index=1, piece_count=2)
            if case == 'missing':
                p['query_evidence']['piece_count'] = 2
                c['query_evidence']['piece_count'] = 2
            if case == 'hash': c['query_evidence']['text_sha256'] = '0'*64
            if case == 'snapshot': d['delegation']['query_evidence']['query']['text'] = 'invented'
            if case == 'revision': d['delegation']['query_evidence']['sources'][0]['source']['revision'] = 2
            if case == 'horizon': d['delegation']['query_evidence']['input_horizon']['asr_samples'] += 1
            with self.subTest(case=case), self.assertRaises(ClientError):
                owner.add(p); owner.complete(c); owner.bind(d)

    def test_late_revision_never_mutates_frozen_query(self):
        owner = QueryEvidence('sess_contract', 24000); p,c,d = wire_fixture()
        owner.add(p); owner.complete(c); owner.bind(d)
        bad = copy.deepcopy(p); bad['event_id']='late_event'; bad['query_evidence'].update(event_seq=4, emitted_ns=30)
        bad['query_evidence']['source']['revision'] = 2
        with self.assertRaises(ClientError): owner.add(bad)
        self.assertEqual(owner.query, 'customer original')

    def test_distinct_ids_allow_overlapping_rounded_ms_not_conflicting_samples(self):
        owner = QueryEvidence('sess_contract', 24000)
        p,c,d = wire_fixture('first')
        source = p['query_evidence']['source']
        source['input_range']=[0,7201]; source['asr_range']=[0,4801]
        source['recognized_range']=[0,4801]; source['voiced_range']=[0,4801]
        source['rounding_error_num']=8000; p['end_ms']=301
        owner.add(p); owner.complete(c)
        p2,c2,_ = wire_fixture('second'); src=p2['query_evidence']['source']
        src.update(source_id='sess_contract:src:2', input_epoch=2, input_range=[7201,14401],
                   frame_range=[1,2], asr_range=[4801,9601], recognized_range=[4801,9601], voiced_range=[4801,9601])
        p2.update(event_id='p2', start_ms=300, end_ms=601); c2['event_id']='c2'
        p2['query_evidence'].update(event_seq=3, emitted_ns=20); c2['query_evidence'].update(event_seq=4, emitted_ns=21)
        owner.add(p2); owner.complete(c2)
        q=d['delegation']['query_evidence']; q.update(event_seq=5, emitted_ns=22)
        q['sources'].append({k:c2['query_evidence'][k] for k in ('source','status','piece_count','text_sha256')})
        q['input_horizon']={'input_samples':14401,'input_frames':2,'asr_samples':9601}
        q['query']={'text':'firstsecond','sha256':digest('firstsecond')}
        self.assertEqual(owner.bind(d), 'firstsecond')
        self.assertLess(p2['start_ms'], p['end_ms'])


class ClientContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_or_incomplete_query_never_calls_business(self):
        from live.tests.test_mario_live_client import OfflineFactory, delegation
        from live.sophon_live.mario_live_client import MarioLiveClient
        for negotiated in (None, VERSION):
            factory=OfflineFactory()
            async def send(*a, **k): raise AssertionError('No commentary permitted')
            client=await MarioLiveClient.open(factory, 'sess_contract', send, input_duration_ms=1000,
                                             query_evidence=negotiated, input_rate=24000)
            try:
                client.input_finished()
                if negotiated:
                    p,c,d=wire_fixture(); await client.on_event(p)
                    with self.assertRaises(ClientError): await client.on_event(d)
                else:
                    await client.on_event({'type':'session.input_transcript.delta', 'delta':'legacy actual'})
                    await client.on_event(delegation())
                await client.drain(); factory.library.run.assert_not_called()
            finally: await client.close()

    async def test_unknown_capability_never_creates_bridge(self):
        from live.tests.test_mario_live_client import OfflineFactory
        from live.sophon_live.mario_live_client import MarioLiveClient
        factory=OfflineFactory()
        with self.assertRaises(ClientError):
            await MarioLiveClient.open(factory,'sess_contract',None,input_duration_ms=1000,query_evidence='v2')
        self.assertFalse(factory.bridges)


class GatewayResourceTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = GatewayTests.asyncSetUp
    asyncTearDown = GatewayTests.asyncTearDown
    new_session = GatewayTests.new_session
    feed = GatewayTests.feed
    delegate = GatewayTests.delegate
    consume = GatewayTests.consume

    async def test_close_retains_running_asr_thread_until_actual_completion(self):
        import threading
        started, release = threading.Event(), threading.Event()
        def recognize(a):
            started.set(); release.wait(2); return 'late observation'
        s = self.session; s.asr = recognize
        await self.feed(); task = s._cut_user()
        for _ in range(100):
            if started.is_set(): break
            await asyncio.sleep(0.005)
        self.assertTrue(started.is_set())
        closing = asyncio.create_task(s.close('thread-close'))
        try:
            await asyncio.sleep(0.02)
            self.assertFalse(closing.done())
            self.assertTrue(s._asr_workers)
            self.assertTrue(all(not t.cancelled() for t in s._asr_workers))
        finally:
            release.set(); await asyncio.wait_for(closing,3)
        self.assertTrue(task.done()); self.assertFalse(s._asr_workers); self.assertFalse(s._owned)
        self.assertFalse(any(e['type']=='session.input_transcript.delta' for e in s.ws.events))

    async def test_padding_and_buffer_caps_do_not_invent_recognized_query(self):
        s=self.session
        for _ in range(32): await self.feed(160)
        self.assertLessEqual(len(s.user_audio),32)
        await self.feed(160)
        self.assertLessEqual(len(s.user_audio),32)
        await self.delegate()
        self.assertEqual(self.consume().query,'')  # <0.24s voiced ASR input

    async def test_large_query_plus_task_never_exceeds_snapshot_wire_budget(self):
        s=self.session; s.asr=lambda a: '甲'*4200
        await self.feed()
        await s._delegate({'call_id':'large_call','arguments':{'task':'t'*4096}})
        event=next(e for e in s.ws.events if e['type']=='session.delegation.created')
        self.assertLessEqual(len(json.dumps(event,ensure_ascii=False).encode()),16384)
        self.assertEqual(event['delegation']['query_evidence']['status'],'unavailable')
        self.assertEqual(self.consume().query,'')

    async def test_empty_recognition_has_explicit_empty_hash_and_no_query(self):
        self.session.asr=lambda a: '   '
        await self.feed(); event=await self.delegate()
        self.assertEqual(event['delegation']['query_evidence']['status'],'empty')
        self.assertEqual(self.consume().query,'')



class SnapshotIdentityTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_delegation_payload_new_emission_is_idempotent(self):
        from live.tests.test_mario_live_client import OfflineFactory
        from live.sophon_live.mario_live_client import MarioLiveClient
        factory=OfflineFactory()
        client=await MarioLiveClient.open(factory,'sess_contract',None,input_duration_ms=1000,
                                         query_evidence=VERSION,input_rate=24000)
        try:
            p,c,d=wire_fixture(); await client.on_event(p); await client.on_event(c); await client.on_event(d)
            replay=copy.deepcopy(d); replay['event_id']='new_emission'
            replay['delegation']['query_evidence'].update(event_seq=4, emitted_ns=14)
            await client.on_event(replay)
            self.assertEqual(client.duplicates,1)
            self.assertFalse(client.invalidated)
            factory.library.run.assert_not_called()
        finally: await client.close()

    async def test_frame_count_cannot_fabricate_resampling_drift_allowance(self):
        owner=QueryEvidence('sess_contract',24000); p,c,d=wire_fixture()
        q=p['query_evidence']; q['source']['frame_range']=[0,7201]
        with self.assertRaises(ClientError): owner.add(p)
