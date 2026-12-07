"""Pinned synthetic speech through the actual energy VAD; no ASR/model/service."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import numpy as np

from live.sophon_live import realtime
from live.sophon_live.gateway import resample
from live.tests.test_mario_integration import MemoryWS

CASES = Path(__file__).resolve().parents[1] / 'cases' / 's1b-tool-flow-v1'
MANIFEST_SHA = 'bd34f592b115b129b7f813868f7a4a917aa4f052a24680c59413551a269c844d'


def pinned_audio():
    raw = (CASES / 'manifest.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == MANIFEST_SHA
    manifest = json.loads(raw)
    result = []
    for entry in manifest['turns']:
        path = CASES / entry['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256']
        with wave.open(str(path), 'rb') as source:
            assert (source.getnchannels(), source.getsampwidth(), source.getframerate()) == (1, 2, 24000)
            pcm = source.readframes(source.getnframes())
        assert hashlib.sha256(pcm).hexdigest() == entry['pcm_sha256']
        result.append(np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768)
    return result


class EnergyVADConfigurationTests(unittest.TestCase):
    def test_default_and_operator_override(self):
        with patch.dict(os.environ):
            os.environ.pop('SOPHON_LIVE_VAD_E_STOP_MS', None)
            self.assertEqual(realtime._energy_vad_stop_ms(), 900)
            os.environ['SOPHON_LIVE_VAD_E_STOP_MS'] = '500'
            self.assertEqual(realtime._energy_vad_stop_ms(), 500)

    def test_invalid_configuration_rejected(self):
        for value in ('0', '-1', '19', '10001', '900.5', 'not-a-number'):
            with self.subTest(value=value), patch.dict(os.environ, {'SOPHON_LIVE_VAD_E_STOP_MS': value}):
                with self.assertRaisesRegex(ValueError, 'SOPHON_LIVE_VAD_E_STOP_MS'):
                    realtime._energy_vad_stop_ms()


class PinnedSegmentationTests(unittest.IsolatedAsyncioTestCase):
    async def replay(self, gap_s, stop_ms):
        sources = pinned_audio()
        silence = np.zeros(24000 * gap_s, np.float32)
        pcm = np.concatenate((sources[0], silence, sources[1], silence,
                              sources[2], np.zeros(24000, np.float32)))
        with patch.object(realtime.backend, 'MODEL', ''), patch.multiple(realtime,
                VAD_KIND='energy', VAD_RMS=.015, VAD_K=3., VAD_E_START_MS=300,
                VAD_E_STOP_MS=stop_ms), patch.dict(os.environ,
                {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': '0'}):
            session = realtime.RealtimeSession(MemoryWS(), SimpleNamespace(), None,
                asyncio.Lock(), resample, 'synthetic_fixture')
            try:
                for start in range(0, len(pcm), 480):
                    await session._vad_energy(resample(pcm[start:start + 480], 24000, 16000))
                self.assertEqual(session.cfg['audio']['input']['turn_detection']['silence_duration_ms'], stop_ms)
                events = list(session.ws.events)
                self.assertFalse(session.asr_tasks)
                self.assertFalse(session._asr_workers)
            finally:
                await session.close()
        return events

    async def test_900ms_keeps_each_of_three_pinned_questions_intact(self):
        for gap_s in (0, 2, 4):
            with self.subTest(inter_source_silence_ms=gap_s * 1000):
                events = await self.replay(gap_s, 900)
                starts = [e['item_id'] for e in events if e['type'].endswith('speech_started')]
                stops = [e['item_id'] for e in events if e['type'].endswith('speech_stopped')]
                commits = [e['item_id'] for e in events if e['type'].endswith('.committed')]
                self.assertEqual(len(starts), 3)
                self.assertEqual(len(set(starts)), 3)
                self.assertEqual(starts, stops)
                self.assertEqual(starts, commits)

    async def test_configured_500ms_reproduces_the_extra_fragment(self):
        events = await self.replay(2, 500)
        starts = [e for e in events if e['type'].endswith('speech_started')]
        self.assertGreater(len(starts), 3)
