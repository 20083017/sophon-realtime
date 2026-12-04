"""Negotiated producer checks; synthetic PCM, no native/model services."""
import asyncio
import base64
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from live.sophon_live import gateway
from live.tests.test_mario_integration import MemoryEngine, MemoryWS

VERSION = 'playback_evidence_v1'


class BarrierQueue(asyncio.Queue):
    def __init__(self):
        super().__init__()
        self.barrier = asyncio.Event()

    async def get(self):
        if self.empty():
            self.barrier.set()
        return await super().get()


class PlaybackGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = gateway.LiveSession(MemoryWS(), SimpleNamespace(engine='unused', bridge='unused'), None, asyncio.Lock())
        class Engine(MemoryEngine):
            async def start(self, **kw):
                pass
        self.engine_class = Engine

    async def asyncTearDown(self):
        await asyncio.wait_for(self.s.close('offline-done'), 3)
        self.assertFalse(self.s._owned)
        self.assertFalse(self.s.play)

    async def start(self, capability=VERSION):
        ev = {'session': {'audio': {'format': {'type': 'audio/pcm', 'rate': 16000}}}}
        if capability is not None:
            ev['session']['playback_evidence'] = capability
        with patch.object(gateway, 'VllmOmniAdapter', return_value=self.engine_class()):
            result = await self.s.on_start(ev)
        # Use controlled engine/pump barriers rather than the realtime timer.
        for task in self.s.tasks:
            task.cancel()
        await asyncio.gather(*self.s.tasks, return_exceptions=True)
        self.s.tasks.clear()
        if not result:
            return result
        self.s.engine.q = BarrierQueue()
        self.s.tasks.append(asyncio.create_task(self.s._engine_events()))
        await self.s.engine.q.barrier.wait()
        return result

    async def feed(self, *events):
        q = self.s.engine.q
        q.barrier.clear()
        for e in events:
            q.put_nowait(e)
        await asyncio.wait_for(q.barrier.wait(), 1)

    def audio(self, rid, n=10, value=0.25):
        return {'t': 'audio', 'rid': rid, 'pcm': np.full(n, value, np.float32), 'sr': 16000}

    async def test_late_retired_response_does_not_resurrect(self):
        await self.start()
        await self.feed(self.audio('A'), {'t': 'done', 'rid': 'A'})
        self.s.play.clear()
        self.s.resp['A'].update(start_ms=0, released=0)
        await self.s._release_text()
        self.assertNotIn('A', self.s.resp)
        await self.feed(self.audio('B'), self.audio('A'))
        self.assertNotIn('A', self.s.resp, 'retired native owner resurrected after response cleanup')
        self.assertEqual([rid for _, rid in self.s.play], ['B'])



class PlaybackLedgerTests(unittest.TestCase):
    def setUp(self):
        from live.sophon_live.playback import PlaybackEvidence, PlaybackError
        self.p = PlaybackEvidence('sess_ledger', 16000)
        self.Error = PlaybackError
        self.a = self.p.open('A')
        self.p.chunk('A', b'\x00\x20' * 16)
        self.p.done('A'); self.p.finish_ready(set())

    def report(self, **kw):
        return dict(self.a['identity'], report_id='report_A', start_sample=0, end_sample=8,
                    status='rendering', **kw)

    def test_complete_record_immutable_under_late_stop(self):
        p = self.report(); p.update(end_sample=16, status='complete')
        self.p.report(p)
        self.p.open('B')
        self.p.stop('A')
        self.assertEqual(self.a['terminal'], 'done')
        self.assertIsNone(self.p.owners['B']['terminal'])

    def test_cumulative_overlaps_and_duplicate_reports(self):
        p = self.report(); ack = self.p.report(p)
        self.assertEqual(self.p.report(p), ack)
        q = dict(p, report_id='next', end_sample=12)
        self.p.report(q); self.p.report(dict(q, report_id='overlap'))
        self.assertEqual(self.a['consumed'], 12)
        self.assertEqual(ack['playback']['meaning'], 'recorded-client-render-only')

    def test_report_conflicts_gaps_cross_session_and_unknown_control_no_mutation(self):
        p = self.report(); self.p.report(p)
        for change in ({'end_sample':9}, {'report_id':'regress','end_sample':7},
                       {'start_sample':9}, {'end_sample':17}, {'start_sample':True},
                       {'session_id':'other'}, {'control_id':'unknown'}, {'status':'native-heard'}):
            before = (self.a['consumed'], dict(self.a['reports']))
            with self.assertRaises(self.Error): self.p.report(dict(p, **change))
            self.assertEqual((self.a['consumed'], self.a['reports']), before)

    def test_replay_ledger_and_business_independence(self):
        self.p.stop('A', 'stop', 'control_A')
        p = self.report(); p.update(status='stopped', control_id='control_A')
        self.p.report(p)
        original = dict(self.a['final_report'] and self.a['identity'])
        new_rid = self.p.replay(self.a['identity']); replay = self.p.owners[new_rid]
        self.assertNotEqual(replay['identity']['delivery_id'], original['delivery_id'])
        self.assertNotEqual(replay['identity']['audio_generation_id'], original['audio_generation_id'])
        self.assertEqual(replay['start']['replay_of']['audio_generation_id'], original['audio_generation_id'])
        self.assertEqual(replay['chunks'], self.a['chunks'])
        self.assertEqual(self.a['consumed'], 8)
        self.assertEqual(replay['consumed'], 0)
        self.p.request_control(dict(self.a['identity'], control_id='control_A'), 'stop')
        self.assertEqual(replay['terminal'], 'done')

    def test_capacity_and_tombstones_are_finite(self):
        with patch('live.sophon_live.playback.MAX_OWNERS', 1):
            with self.assertRaises(self.Error): self.p.open('B')
        with patch('live.sophon_live.playback.MAX_BYTES', self.p.byte_count):
            with self.assertRaises(self.Error): self.p.replay(self.a['identity'])
        self.assertFalse(self.p.accepts('A'))
        self.p.close()
        self.assertFalse(self.p.owners); self.assertFalse(self.p.events)

class ConnectedPlaybackTests(PlaybackGatewayTests):
    async def tick(self, count=1600):
        await self.s._playback_tick(count)
        return [e for e in self.s.ws.events if e['type'] == 'session.output_audio.delta']

    async def test_negotiate_independent_and_reject_unknown(self):
        self.assertFalse(await self.start('unknown'))
        self.assertFalse(self.s.started)
        self.assertIsNone(self.s.playback)

    async def test_split_owner_runs_transmitted_exact_ranges_no_padding(self):
        await self.start()
        self.assertEqual(self.s.ws.events[0]['session']['playback_evidence'], VERSION)
        await self.feed(self.audio('A', 3), self.audio('B', 5, -0.25),
                        self.audio('A', 2), {'t':'done','rid':'A'}, {'t':'done','rid':'B'})
        chunks = await self.tick()
        owners = self.s.playback.owners
        self.assertEqual([e['playback']['audio_generation_id'] for e in chunks],
                         [owners[x]['identity']['audio_generation_id'] for x in ('A','B','A')])
        self.assertEqual([(e['playback']['sequence'], e['playback']['start_sample'], e['playback']['end_sample'])
                          for e in chunks], [(0,0,3),(0,0,5),(1,3,5)])
        self.assertEqual([len(base64.b64decode(e['delta'])) for e in chunks], [6,10,4])
        self.assertEqual([base64.b64decode(e['delta']) for e in chunks],
                         [np.full(n, v, '<i2').tobytes() for n,v in ((3,8192),(5,-8192),(2,8192))])
        self.assertEqual(len([e for e in self.s.ws.events if e['type'] == 'session.output_audio.done']), 2)
        await self.tick(); self.assertEqual(len(chunks), 3)

    async def test_targeted_stop_late_native_and_replay_connected_caller(self):
        await self.start(); await self.feed(self.audio('A',16), {'t':'done','rid':'A'})
        await self.tick(8); identity = self.s.playback.owners['A']['identity']
        stop = {'type':'session.playback.stop','playback':dict(identity,control_id='ctrl_A')}
        await self.s.on_event(stop); await self.s.on_event(stop)
        await self.s.on_event({'type':'session.playback.report','playback':dict(identity,
            report_id='A_report',start_sample=0,end_sample=4,status='stopped',control_id='ctrl_A')})
        self.assertEqual(self.s.ws.events[-1]['playback']['meaning'], 'recorded-client-render-only')
        before = self.s.playback.owners['A']['final_report']
        await self.s.on_event({'type':'session.playback.replay','playback':identity})
        replays = [r for rid,r in self.s.playback.owners.items() if rid != 'A']
        self.assertEqual(len(replays),1)
        self.assertEqual(replays[0]['end'],8)
        await self.feed(self.audio('B'),self.audio('A'))
        await self.s.on_event(stop)
        self.assertEqual([rid for _,rid in self.s.play],['B'])
        self.assertEqual(self.s.playback.owners['A']['final_report'],before)
        self.assertFalse(self.s.engine.results, 'replay must not execute business or native tool continuation')

    async def test_natural_done_tail_and_cancel_status_are_distinct(self):
        await self.start(); await self.feed(self.audio('A',16), {'t':'done','rid':'A'})
        await self.tick(8)
        self.assertFalse(any(e['type']=='session.output_audio.done' for e in self.s.ws.events))
        await self.tick(8)
        self.assertTrue(any(e['type']=='session.output_audio.done' for e in self.s.ws.events))
        await self.feed(self.audio('B'), {'t':'done','rid':'B','status':'cancelled'})
        await self.tick()
        self.assertEqual(self.s.playback.owners['B']['terminal'],'discard')
        self.assertFalse(any(rid=='B' for _,rid in self.s.play))

    async def test_unbound_cancel_never_targets_new_owner(self):
        await self.start(); await self.feed(self.audio('A'), {'t':'done','rid':'A'})
        await self.tick(); await self.feed(self.audio('B'), {'t':'cancel'})
        self.assertEqual(self.s.ws.events[-1]['error']['code'],'unscoped_native_cancel')
        self.assertEqual([rid for _,rid in self.s.play],['B'])

    async def test_deadline_report_fences_producer_and_keeps_other_owner(self):
        await self.start(); await self.feed(self.audio('A',16)); await self.tick(8)
        await self.feed(self.audio('B'))
        identity = self.s.playback.owners['A']['identity']
        await self.s.on_event({'type':'session.playback.report','playback':dict(identity,
            report_id='deadline_A',start_sample=0,end_sample=4,status='deadline')})
        await self.feed(self.audio('A'))
        self.assertEqual([rid for _,rid in self.s.play],['B'])
        self.assertFalse(self.s.playback.accepts('A'))

    async def test_legacy_no_capability_preserved(self):
        await self.start(None)
        self.assertNotIn('playback_evidence', self.s.ws.events[0]['session'])
        self.assertIsNone(self.s.playback)
        await self.s.on_event({'type':'session.playback.stop','playback':{}})
        self.assertEqual(self.s.ws.events[-1]['error']['code'],'invalid_request_error')


async def browser_wire_fixture():
    """Actual negotiated producer trace retained only for synthetic browser input."""
    import copy
    case = PlaybackGatewayTests('test_late_retired_response_does_not_resurrect')
    await case.asyncSetUp()
    try:
        await case.start()
        await case.feed(case.audio('wire_original', 16), {'t':'done','rid':'wire_original'})
        await case.s._playback_tick(16)
        initial = copy.deepcopy(case.s.ws.events)
        case.s.ws.events.clear()
        identity = case.s.playback.owners['wire_original']['identity']
        await case.s.on_event({'type':'session.playback.stop',
            'playback':dict(identity,control_id='control_fixture')})
        stopped = copy.deepcopy(case.s.ws.events)
        case.s.ws.events.clear()
        await case.s.on_event({'type':'session.playback.replay','playback':identity})
        replay = copy.deepcopy(case.s.ws.events)
        return dict(initial=initial, stopped=stopped, replay=replay), copy.deepcopy(case.s.playback)
    finally:
        await case.asyncTearDown()



class StaticAssetTests(unittest.TestCase):
    def test_real_asset_bytes_mime_and_closed_path_set(self):
        from pathlib import Path
        root = Path(gateway.__file__).parent / 'static'
        for path, name, mime in (('/', 'index.html','text/html'), ('/index.html','index.html','text/html'),
                                 ('/playback.js','playback.js','text/javascript'),
                                 ('/s1.js','s1.js','text/javascript'),
                                 ('/output-worklet.js','output-worklet.js','text/javascript')):
            response = gateway.static_response(path)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.body,(root/name).read_bytes())
            self.assertEqual(response.headers['Content-Length'],str(len(response.body)))
            self.assertEqual(response.headers['Content-Type'],mime+'; charset=utf-8')
        for path in ('/../gateway.py','/static/../gateway.py','/unknown.js','/output-worklet.js/extra'):
            self.assertIsNone(gateway.static_response(path))


class ReceiptRaceTests(PlaybackLedgerTests):
    def test_natural_render_completion_before_delayed_stop_report(self):
        self.p.request_control(dict(self.a['identity'],control_id='stop_race'),'stop')
        report = self.report(); report.update(status='complete',end_sample=16)
        self.p.report(report)
        receipt = dict(self.a['identity'],control_id='stop_race',report_id='report_A',outcome='already-retired')
        self.assertEqual(self.p.control_ack(receipt),self.p.control_ack(receipt))
        self.assertEqual(self.a['consumed'],16)
        with self.assertRaises(self.Error): self.p.control_ack(dict(receipt,outcome='flushed'))

    def test_unhashable_and_unbound_receipts_rejected_without_mutation(self):
        for p in (dict(self.a['identity'],control_id=[],report_id='x'),
                  dict(self.a['identity'],control_id='x',report_id=[])):
            with self.assertRaises(self.Error): self.p.control_ack(p)
        p = self.report(); p.update(status='stopped')
        with self.assertRaises(self.Error): self.p.report(p)
        p['control_id'] = []
        with self.assertRaises(self.Error): self.p.report(p)
        self.assertFalse(self.a['reports'])

    def test_retired_control_receipt_preserves_consumption(self):
        p = self.report(); p.update(status='complete',end_sample=16); self.p.report(p)
        original = self.a['final_report']
        self.p.request_control(dict(self.a['identity'],control_id='late'),'discard')
        self.assertEqual(self.a['final_report'],original)
        receipt = dict(self.a['identity'],control_id='late',report_id='report_A',outcome='already-retired')
        self.assertEqual(self.p.control_ack(receipt)['playback']['meaning'],'recorded-client-render-control-only')

class ProducerRaceTests(PlaybackGatewayTests):
    async def test_combined_query_capability_and_pcm_rate_remain_independent(self):
        ev = {'session': {'playback_evidence':VERSION,'query_evidence':'query_evidence_v1',
                         'audio':{'format':{'type':'audio/pcm','rate':24000}}}}
        with patch.object(gateway,'VllmOmniAdapter',return_value=self.engine_class()):
            self.assertTrue(await self.s.on_start(ev))
        started = self.s.ws.events[0]['session']
        self.assertEqual(started['playback_evidence'],VERSION)
        self.assertEqual(started['query_evidence'],'query_evidence_v1')
        self.assertEqual(self.s.playback.rate,24000)

    async def test_legacy_actual_pump_still_mixes_and_pads_same_frame(self):
        await self.start(None)
        await self.feed(self.audio('A',3),self.audio('B',5,-0.25))
        original_send = self.s.ws.send
        async def send(raw):
            import json
            await original_send(raw)
            if json.loads(raw)['type']=='session.output_audio.delta': self.s.closed=True
        self.s.ws.send=send
        await asyncio.wait_for(self.s._pump(),1)
        event=next(e for e in self.s.ws.events if e['type']=='session.output_audio.delta')
        self.assertNotIn('playback',event)
        pcm=np.frombuffer(base64.b64decode(event['delta']),'<i2')
        self.assertEqual(pcm.size,1600)
        self.assertEqual(pcm[:8].tolist(),[8192]*3+[-8192]*5)
        self.assertFalse(pcm[8:].any())

    async def test_blocked_transmit_stop_order_and_joined_close(self):
        await self.start(); await self.feed(self.audio('A',16))
        entered,release,controlled=asyncio.Event(),asyncio.Event(),asyncio.Event()
        original_send=self.s.ws.send
        async def send(raw):
            import json
            if json.loads(raw)['type']=='session.output_audio.delta':
                entered.set(); await release.wait()
            await original_send(raw)
        self.s.ws.send=send
        tick=self.s._spawn(self.s._playback_tick(8))
        await asyncio.wait_for(entered.wait(),1)
        identity=self.s.playback.owners['A']['identity']
        original_control=self.s.playback.request_control
        def request(p,kind):
            result=original_control(p,kind); controlled.set(); return result
        self.s.playback.request_control=request
        stop=self.s._spawn(self.s.on_event({'type':'session.playback.stop',
            'playback':dict(identity,control_id='racing_stop')}))
        await asyncio.wait_for(controlled.wait(),1)
        release.set(); await asyncio.wait_for(asyncio.gather(tick,stop),1)
        output=[e['type'] for e in self.s.ws.events if e['type'].startswith('session.output_audio.')]
        self.assertEqual(output,['session.output_audio.started','session.output_audio.delta','session.output_audio.stop'])
        self.assertFalse(self.s.playback.accepts('A'))
        await self.s.close('race-complete')
        self.assertFalse(self.s.playback.owners)
        self.assertFalse(self.s.play)
        self.assertFalse(self.s._owned)




class OwnershipBoundaryTests(PlaybackGatewayTests):
    async def test_missing_native_owner_cannot_create_or_complete_generation(self):
        await self.start(); await self.feed(self.audio(None))
        self.assertFalse(self.s.playback.owners)
        await self.feed(self.audio('B'), {'t':'done'})
        self.assertTrue(self.s.playback.accepts('B'))

    async def test_provisional_audio_stop_does_not_classify_business_intent(self):
        await self.start(); await self.feed(self.audio('A'))
        with patch.object(self.s,'_invalidate_mario') as classify:
            self.s._drop_playback('barge-in (gateway VAD)')
            await asyncio.gather(*tuple(self.s._owned))
            classify.assert_not_called()
        self.assertFalse(self.s.play)
        self.assertFalse(self.s.playback.accepts('A'))
        self.assertEqual(self.s.ws.events[-1]['type'],'session.output_audio.stop')


class NativeTerminalOrderingTests(PlaybackGatewayTests):
    async def terminal_before_payload(self, status):
        await self.start()
        await self.feed({'t': 'done', 'rid': 'A', 'status': status})
        self.assertFalse(self.s.playback.owners, 'terminal-only RID must not mint a public generation')
        self.assertFalse(self.s.resp)
        self.assertFalse(self.s.play)
        await self.feed(self.audio('B', 16), {'t': 'text', 'rid': 'B', 'delta': 'B prefix'})
        owner_b = dict(self.s.playback.owners['B'])
        response_b = dict(self.s.resp['B'])
        queued_b = list(self.s.play)
        before_events = list(self.s.ws.events)
        await self.feed({'t': 'text', 'rid': 'A', 'delta': 'late A must not appear'}, self.audio('A'))
        self.assertNotIn('A', self.s.playback.owners, 'terminal native A resurrected a public generation')
        self.assertNotIn('A', self.s.resp)
        self.assertEqual(self.s.playback.owners['B'], owner_b)
        self.assertEqual(self.s.resp['B'], response_b)
        self.assertEqual(list(self.s.play), queued_b)
        self.assertEqual(self.s.ws.events, before_events)
        self.assertEqual([rid for _, rid in self.s.play], ['B'])
        await self.s._playback_tick(16)
        deltas = [e for e in self.s.ws.events if e['type'] == 'session.output_audio.delta']
        self.assertEqual(len(deltas), 1)
        self.assertEqual(deltas[0]['playback']['audio_generation_id'], owner_b['identity']['audio_generation_id'])
        self.assertFalse(any('late A' in e.get('delta', '') for e in self.s.ws.events))
        # Retirement applies to output payloads, not a later delegate/tool proposal.
        with patch.object(self.s, '_delegate') as delegate:
            event = {'t': 'tool_call', 'rid': 'A', 'name': 'delegate',
                     'call_id': 'terminal_A_tool', 'arguments': {'task': 'synthetic task'}}
            await self.feed(event)
            await asyncio.gather(*tuple(self.s._owned))
            delegate.assert_awaited_once_with(event)

    async def test_completed_before_first_payload_does_not_resurrect(self):
        await self.terminal_before_payload('completed')

    async def test_cancelled_before_first_payload_does_not_resurrect(self):
        await self.terminal_before_payload('cancelled')

    async def test_native_terminal_capacity_fails_closed_without_eviction(self):
        await self.start()
        with patch('live.sophon_live.playback.MAX_OWNERS', 2):
            await self.feed({'t': 'done', 'rid': 'A'}, self.audio('B', 16))
            owner_b = self.s.playback.owners['B']
            await self.feed({'t': 'done', 'rid': 'overflow', 'status': 'cancelled'})
            self.assertTrue(any(e.get('error', {}).get('code') == 'output_capacity' for e in self.s.ws.events))
            await self.feed(self.audio('A'), self.audio('overflow'), self.audio('new'))
            self.assertEqual(list(self.s.playback.owners), ['B'])
            self.assertEqual([rid for _, rid in self.s.play], ['B'])
            self.assertIs(self.s.playback.owners['B'], owner_b)
            self.assertTrue(self.s.playback.accepts('B'))
            self.assertEqual(self.s.playback.native_tombstones, {'A'})
            await self.s._playback_tick(16)
        ledger = self.s.playback
        await self.s.close('capacity-test')
        self.assertFalse(ledger.native_tombstones)


class ReportCapacityTests(unittest.TestCase):
    def test_terminal_and_control_receipts_have_reserved_capacity(self):
        from live.sophon_live.playback import PlaybackEvidence, PlaybackError
        for kind, status in (('stop', 'stopped'), ('discard', 'discarded'), (None, 'complete')):
            with self.subTest(status=status):
                ledger = PlaybackEvidence('capacity', 16000)
                owner = ledger.open('A')
                ledger.chunk('A', bytes([0, 32]) * 16)
                ledger.done('A'); ledger.finish_ready(set())
                report = dict(owner['identity'], start_sample=0, end_sample=8, status='rendering')
                with patch('live.sophon_live.playback.MAX_REPORTS', 4):
                    for i in range(3):
                        ledger.report(dict(report, report_id=f'progress_{i}'))
                    before = dict(owner['reports'])
                    with self.assertRaises(PlaybackError):
                        ledger.report(dict(report, report_id='reserve_must_not_be_progress'))
                    self.assertEqual(owner['reports'], before)
                    if kind:
                        ledger.request_control(dict(owner['identity'], control_id='final_control'), kind)
                    final = dict(report, report_id='final', end_sample=8 if kind else 16, status=status)
                    if kind:
                        final['control_id'] = 'final_control'
                    ack = ledger.report(final)
                    self.assertEqual(ledger.report(final), ack)
                    self.assertEqual(len(owner['reports']), 4)
                    immutable = owner['final_report']
                    for changes in ({'end_sample': 17}, {'end_sample': 9}, {'status': 'rendering'}):
                        with self.assertRaises(PlaybackError): ledger.report(dict(final, **changes))
                        self.assertEqual(owner['final_report'], immutable)
                    # Controls reuse the accepted final report, not extra report slots.
                    for i in range(31):
                        cid = f'late_{i}'
                        ledger.request_control(dict(owner['identity'], control_id=cid), 'stop')
                        receipt = dict(owner['identity'], control_id=cid, report_id='final', outcome='already-retired')
                        ledger.control_ack(receipt)
                    if kind:
                        ledger.control_ack(dict(owner['identity'], control_id='final_control',
                                                report_id='final', outcome='flushed'))
                    self.assertEqual(len(owner['reports']), 4)
                    self.assertEqual(owner['final_report'], immutable)


class DeliveredTailBargeTests(PlaybackGatewayTests):
    async def test_vad_stops_browser_tail_after_server_queue_drained(self):
        await self.start(); await self.feed(self.audio('A',16), {'t':'done','rid':'A'})
        await self.s._playback_tick(16)
        self.assertFalse(self.s.play)
        self.assertTrue(self.s._playing(), 'transmitted but unconfirmed browser tail is still owned output')
        with patch.object(self.s,'_invalidate_mario') as business_cancel:
            self.s._barge_check(np.full(6400,0.1,np.float32))
            await asyncio.gather(*tuple(self.s._owned))
            business_cancel.assert_not_called()
        self.assertEqual(self.s.ws.events[-1]['type'],'session.output_audio.stop')
        self.assertFalse(self.s._playing())


if __name__ == '__main__':
    unittest.main()
