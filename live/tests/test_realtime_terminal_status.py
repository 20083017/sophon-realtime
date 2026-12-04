"""Actual S1 terminal projection with memory I/O; no native/model/ASR service."""
import asyncio
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from live.sophon_live import realtime
from live.tests.test_mario_integration import MemoryEngine, MemoryWS


class BarrierQueue(asyncio.Queue):
    def __init__(self):
        super().__init__()
        self.idle = asyncio.Event()

    async def get(self):
        if self.empty():
            self.idle.set()
        return await super().get()


class RealtimeTerminalStatusTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        with patch.object(realtime.backend, 'MODEL', ''), patch.dict(
                os.environ, {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': '0'}):
            self.s = realtime.RealtimeSession(MemoryWS(), SimpleNamespace(), None,
                asyncio.Lock(), lambda pcm, source, target: pcm, 'synthetic')
        self.assertIsNone(self.s.bo)
        self.s.engine = MemoryEngine()
        self.s.engine.q = BarrierQueue()
        self.s.tasks.append(asyncio.create_task(self.s._engine_events()))
        await asyncio.wait_for(self.s.engine.q.idle.wait(), 1)

    async def asyncTearDown(self):
        await asyncio.wait_for(self.s.close(), 3)
        await self.s.close()
        self.assertTrue(self.s.engine.closed)
        self.assertFalse(self.s._open)
        self.assertTrue(all(t.done() for t in self.s.tasks))

    async def feed(self, *events):
        q = self.s.engine.q
        q.idle.clear()
        for event in events:
            q.put_nowait(event)
        await asyncio.wait_for(q.idle.wait(), 1)

    async def begin(self, rid):
        await self.feed({'t': 'text', 'rid': rid, 'delta': 'SYNTHETIC answer'})
        return self.s.resp

    def terminals(self):
        return [e['response'] for e in self.s.ws.events if e['type'] == 'response.done']

    async def test_allowed_native_terminal_statuses_survive_public_projection(self):
        for status in ('completed', 'failed', 'cancelled', 'incomplete'):
            with self.subTest(status=status):
                r = await self.begin('native_' + status)
                await self.feed({'t': 'done', 'rid': r['erid'], 'status': status})
                done = self.terminals()[-1]
                self.assertEqual((done['id'], done['status']), (r['id'], status))
                expected = 'incomplete' if status == 'cancelled' else status
                self.assertEqual(done['output'][0]['status'], expected)
                self.assertEqual(done['status_details'], None if status == 'completed' else {'type': status})
                self.assertIsNone(self.s._native_responses[r['erid']])
                self.assertIsNone(self.s.resp)
                before = list(self.s.ws.events)
                await self.feed({'t': 'done', 'rid': r['erid'], 'status': 'completed'},
                                {'t': 'text', 'rid': r['erid'], 'delta': 'SYNTHETIC late'})
                self.assertEqual(self.s.ws.events, before)

    async def test_absent_legacy_status_remains_completed(self):
        r = await self.begin('native_legacy')
        await self.feed({'t': 'done', 'rid': r['erid']})
        self.assertEqual(self.terminals()[-1]['status'], 'completed')

    async def test_explicit_invalid_status_never_becomes_false_success_or_payload(self):
        for i, status in enumerate((None, True, 1, [], {}, '', 'in_progress', 'SYNTHETIC_PRIVATE')):
            with self.subTest(index=i):
                r = await self.begin('native_invalid_' + str(i))
                await self.feed({'t': 'done', 'rid': r['erid'], 'status': status})
                done = self.terminals()[-1]
                self.assertEqual(done['status'], 'incomplete')
                self.assertEqual(done['status_details'], {'type': 'incomplete'})
                self.assertEqual(done['output'][0]['status'], 'incomplete')

    async def test_named_old_terminal_never_finishes_current_response(self):
        old = await self.begin('native_old')
        await self.feed({'t': 'done', 'rid': old['erid'], 'status': 'failed'})
        current = await self.begin('native_current')
        before = list(self.s.ws.events)
        await self.feed({'t': 'done', 'rid': old['erid'], 'status': 'cancelled'},
                        {'t': 'done', 'rid': 'native_unknown', 'status': 'failed'},
                        {'t': 'text', 'rid': 'native_unknown', 'delta': 'SYNTHETIC late'})
        self.assertIs(self.s.resp, current)
        self.assertFalse(current['done'])
        self.assertEqual(self.s.ws.events, before)
        await self.feed({'t': 'done', 'rid': current['erid'], 'status': 'incomplete'})
        self.assertEqual(self.terminals()[-1]['status'], 'incomplete')

    async def test_legacy_unscoped_done_also_preserves_terminal_status(self):
        r = await self.begin('native_unscoped')
        await self.feed({'t': 'done', 'status': 'failed'})
        self.assertEqual((self.terminals()[-1]['id'], self.terminals()[-1]['status']),
                         (r['id'], 'failed'))
