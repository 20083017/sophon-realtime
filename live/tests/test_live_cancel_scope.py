"""Scoped native-cancel projection; synthetic frames only, no native service."""
import json
import unittest
from unittest.mock import patch

from live.sophon_live import adapters
from live.tests import test_live_playback as playback_tests


class NativeFrames:
    def __init__(self, events):
        self.events = events

    async def __aiter__(self):
        for event in self.events:
            yield json.dumps(event)


class AdapterCancelScopeTests(unittest.IsolatedAsyncioTestCase):
    async def receive(self, frames):
        adapter = adapters.VllmOmniAdapter('unused', 'unused')
        adapter.ws = NativeFrames(frames)
        adapter._closed = True  # No synthetic disconnect footer; no resources opened.
        await adapter._recv()
        return [adapter.q.get_nowait() for _ in range(adapter.q.qsize())]

    async def test_actual_receive_preserves_only_supplied_native_response_identity(self):
        events = await self.receive([
            {'type': 'audio.cancelled', 'response_id': 'A'},
            {'type': 'audio.cancelled', 'response': {'id': 'B'}},
        ])
        self.assertEqual(events, [{'t': 'cancel', 'rid': 'A'}, {'t': 'cancel', 'rid': 'B'}])

    async def test_missing_or_invalid_native_identity_is_not_inferred(self):
        invalid = [None, True, 1, [], {}, '', '   ', 'x' * 129]
        events = await self.receive([
            {'type': 'audio.cancelled', 'response_id': value} for value in invalid
        ])
        self.assertEqual(events, [{'t': 'cancel'} for _ in invalid])


class GatewayCancelScopeTests(unittest.IsolatedAsyncioTestCase):
    # Reuse the controlled actual gateway fixture without inheriting its tests.
    asyncSetUp = playback_tests.PlaybackGatewayTests.asyncSetUp
    asyncTearDown = playback_tests.PlaybackGatewayTests.asyncTearDown
    start = playback_tests.PlaybackGatewayTests.start
    feed = playback_tests.PlaybackGatewayTests.feed
    audio = playback_tests.PlaybackGatewayTests.audio

    async def test_scoped_cancel_flushes_only_its_delivery_and_not_business(self):
        await self.start()
        await self.feed(self.audio('A'), self.audio('B'))
        b = self.s.playback.owners['B']
        identity = dict(b['identity'])
        with patch.object(self.s, '_invalidate_mario') as business_cancel:
            await self.feed({'t': 'cancel', 'rid': 'A'})
            business_cancel.assert_not_called()
        self.assertEqual(self.s.playback.owners['A']['terminal'], 'stop')
        self.assertTrue(self.s.resp['A']['dropped'])
        self.assertEqual([rid for _, rid in self.s.play], ['B'])
        self.assertEqual(b['identity'], identity)
        self.assertIsNone(b['terminal'])
        controls = [e for e in self.s.ws.events if e['type'] == 'session.output_audio.stop']
        self.assertEqual(len(controls), 1)
        self.assertEqual(controls[0]['playback']['delivery_id'],
                         self.s.playback.owners['A']['identity']['delivery_id'])
        await self.feed(self.audio('A'), {'t': 'cancel', 'rid': 'A'})
        self.assertEqual([rid for _, rid in self.s.play], ['B'])
        self.assertEqual(b['identity'], identity)

    async def test_scoped_cancel_before_payload_tombstones_without_public_generation(self):
        await self.start()
        await self.feed(self.audio('B'), {'t': 'cancel', 'rid': 'A'})
        self.assertIn('A', self.s.playback.native_tombstones)
        await self.feed(self.audio('A'), {'t': 'text', 'rid': 'A', 'delta': 'synthetic late'})
        self.assertNotIn('A', self.s.playback.owners)
        self.assertNotIn('A', self.s.resp)
        self.assertEqual([rid for _, rid in self.s.play], ['B'])
        self.assertIsNone(self.s.playback.owners['B']['terminal'])

    async def test_unscoped_or_invalid_cancel_keeps_current_delivery(self):
        await self.start()
        await self.feed(self.audio('B'))
        identity = dict(self.s.playback.owners['B']['identity'])
        for event in ({'t': 'cancel'}, {'t': 'cancel', 'rid': ['B']}):
            await self.feed(event)
            self.assertEqual(self.s.ws.events[-1]['error']['code'], 'unscoped_native_cancel')
            self.assertEqual([rid for _, rid in self.s.play], ['B'])
            self.assertEqual(self.s.playback.owners['B']['identity'], identity)
            self.assertIsNone(self.s.playback.owners['B']['terminal'])
