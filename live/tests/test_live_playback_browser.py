"""Installed real browser, actual S2 page/player/worklet, synthetic boundaries."""
from __future__ import annotations

import asyncio
import base64
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from live.tests.test_diagnostic_viewer import DevTools, find_browser

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / 'live/sophon_live/static'
TESTS = Path(__file__).resolve().parent


class LocalDevTools(DevTools):
    def _event(self, event):
        url = event.get('params', {}).get('request', {}).get('url')
        allowed = {(STATIC / name).as_uri() for name in ('index.html', 'playback.js', 's1.js')}
        allowed.add(getattr(self, 'worklet_url', None))
        previous = self.allowed_url
        if url in allowed:
            self.allowed_url = url
        try:
            super()._event(event)
        finally:
            self.allowed_url = previous


def run_browser():
    browser = find_browser()
    base = Path(os.environ['LOCALAPPDATA']) / 'Sophon/phase4'
    base.mkdir(parents=True, exist_ok=True)
    if base.resolve() != base:
        raise ValueError('linked artifact root refused')
    directory = Path(tempfile.mkdtemp(prefix='browser-', dir=base)).resolve()
    profile = directory / 'profile'
    environment = dict(os.environ, TEMP=str(directory), TMP=str(directory), TMPDIR=str(directory))
    args = [str(browser), '--headless=new', '--remote-debugging-port=0',
            '--remote-debugging-address=127.0.0.1', f'--user-data-dir={profile}',
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--no-first-run', '--no-default-browser-check', '--disable-extensions',
            '--disable-default-apps', '--metrics-recording-only', '--disable-breakpad',
            '--disable-features=MediaRouter,OptimizationHints,AutofillServerCommunication',
            '--password-store=basic', '--autoplay-policy=no-user-gesture-required', 'about:blank']
    process = transport = watchdog = None
    budget_errors = []
    try:
        process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, cwd=directory, env=environment)
        def expire():
            if process.poll() is None:
                budget_errors.append('browser exceeded 50-second budget')
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               check=True, capture_output=True, timeout=8, env=environment)
        watchdog = threading.Timer(50, expire)
        watchdog.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                lines = (profile / 'DevToolsActivePort').read_text(encoding="utf-8").splitlines()
                if len(lines) == 2 and lines[0].isdigit():
                    port = int(lines[0]); break
            except (FileNotFoundError, PermissionError):
                pass
            time.sleep(0.025)
        else:
            raise TimeoutError('browser readiness exceeded 10 seconds')
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            connection.request('GET', '/json/version')
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError('local browser metadata unavailable')
            version = json.loads(response.read())
        finally:
            connection.close()
        print('Browser:', version['Browser'], '; sandbox retained; synthetic render boundary', flush=True)
        page = (STATIC / 'index.html').as_uri()
        transport = LocalDevTools(version['webSocketDebuggerUrl'], page)
        target = transport.command('Target.createTarget', {'url': 'about:blank'}, page=False)['targetId']
        transport.session = transport.command('Target.attachToTarget',
            dict(targetId=target, flatten=True), page=False)['sessionId']
        for method in ('Page.enable', 'Runtime.enable', 'Network.enable'):
            transport.command(method)
        transport.command('Fetch.enable', {'patterns': [{'urlPattern': '*'}]})
        from live.tests.test_live_playback import browser_wire_fixture
        fixture, ledger = asyncio.run(browser_wire_fixture())
        from live.sophon_live.playback import PlaybackEvidence, PlaybackError
        sustained = PlaybackEvidence('sess_sustained', 16000)
        long_owner = sustained.open('sustained')
        for _ in range(30):
            sustained.chunk('sustained', bytes([0, 32]) * 48000)
        sustained.done('sustained'); sustained.finish_ready(set())
        prelude = 'window.__sustainedFixture=' + json.dumps(long_owner['start']) + ';' + chr(10)
        prelude += 'window.__producerFixture=' + json.dumps(fixture) + ';' + chr(10)
        # Save native audio/timers before deterministic boundaries replace them.
        worklet = (STATIC / 'output-worklet.js').read_bytes()
        transport.worklet_url = 'data:text/javascript;base64,' + base64.b64encode(worklet).decode('ascii')
        prelude += 'window.__nativeAudioContext=AudioContext;window.__nativeAudioWorkletNode=AudioWorkletNode;'
        prelude += 'window.__nativeSetTimeout=setTimeout.bind(window);window.__nativeClearTimeout=clearTimeout.bind(window);'
        prelude += 'window.__nativeWorkletUrl=' + json.dumps(transport.worklet_url) + ';'
        prelude += 'window.__fixtureScript=' + json.dumps((ROOT / 'live/s1_browser_recording.js').read_text(encoding='utf-8')) + ';'
        prelude += (TESTS / 'live_playback_fakes.js').read_text(encoding='utf-8')
        prelude += '\n' + (STATIC / 'output-worklet.js').read_text(encoding='utf-8')
        transport.command('Page.addScriptToEvaluateOnNewDocument', {'source': prelude})
        transport.command('Page.navigate', {'url': page})
        for _ in range(80):
            if transport.evaluate('document.readyState === "complete" && typeof SophonPlayback !== "undefined"'):
                break
            time.sleep(0.025)
        else:
            raise AssertionError('actual normal-user page failed to load')
        results = transport.evaluate((TESTS / 'live_playback_cases.js').read_text(encoding='utf-8'))
        for event in results.pop('_producer_reports', []):
            if event['type'] == 'session.playback.report':
                ledger.report(event['playback'])
            elif event['type'] == 'session.playback.control_ack':
                ledger.control_ack(event['playback'])
        long_reports = results.pop('_sustained_reports', [])
        rejected = 0
        for event in long_reports:
            try:
                sustained.report(event)
            except PlaybackError:
                rejected += 1
        r = results['sustained']
        r['checks'] += 3
        if rejected: r['failures'].append(f'{rejected} sustained worklet reports rejected by actual ledger')
        if long_owner['final_report'] != (0, 1440000, 'complete', None):
            r['failures'].append('actual ledger did not accept exact final 90-second source prefix')
        if len(long_owner['reports']) > 4096:
            r['failures'].append('sustained reports exceeded the unchanged ledger capacity')
        print('Sustained trace:', len(long_reports), 'reports; ledger rejected:', rejected,
              '; final:', long_owner['final_report'], flush=True)
        health = transport.evaluate('__errors')
        results['lifetime']['failures'].extend(transport.errors + transport.unexpected + health + budget_errors)
        print('Browser assertions:', sum(r['checks'] for r in results.values()), flush=True)
        transport.command('Browser.close', page=False)
        exit_code = process.wait(timeout=5)
        print('Owned browser exit:', exit_code, flush=True)
        if exit_code != 0:
            raise RuntimeError('browser exited unsuccessfully')
        return results
    finally:
        if watchdog:
            watchdog.cancel(); watchdog.join(timeout=9)
        if transport:
            transport.close()
        if process and process.poll() is None:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                           check=True, capture_output=True, timeout=8, env=environment)
            process.wait(timeout=5)
        if directory.parent != base.resolve() or not directory.name.startswith('browser-'):
            raise ValueError('unowned cleanup refused')
        for child in directory.rglob('*'):
            if child.is_symlink() or child.is_junction() or not child.resolve().is_relative_to(directory):
                raise ValueError('linked browser artifact cleanup refused')
        shutil.rmtree(directory)
        print('Owned browser profile removed', flush=True)


@unittest.skipUnless(sys.platform == 'win32', 'Windows browser acceptance is a separate local check')
class LivePlaybackBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        binding = json.loads((Path(os.environ['LOCALAPPDATA']) / 'Sophon/python-test-session.json').read_text(encoding="utf-8"))
        if not Path(sys.executable).samefile(binding['venv_python']) or sys.version_info[:3] != (3, 12, 16):
            raise AssertionError('use exact windows-test CPython 3.12.16')
        cls.results = run_browser()

    def verify(self, category):
        r = self.results[category]
        self.assertGreater(r['checks'], 0)
        self.assertEqual(r['failures'], [], '\n'.join(r['failures']))

    def test_01_packet_order_and_gaps(self): self.verify('order')
    def test_02_duplicate_conflicts(self): self.verify('duplicates')
    def test_03_retired_and_deadline(self): self.verify('retired')
    def test_04_zero_consumption(self): self.verify('zero')
    def test_05_exact_prefix_and_capture(self): self.verify('prefix')
    def test_06_replay_identity_history(self): self.verify('replay')
    def test_07_tail_and_lifetime(self): self.verify('lifetime')
    def test_08_sustained_96khz_reports(self): self.verify('sustained')
    def test_09_s1_windows_page_and_local_render(self): self.verify('s1')
    def test_10_startup_reserve_and_starvation(self): self.verify('startup')
    def test_11_linear_interpolation_packet_invariance(self): self.verify('interpolation')
    def test_12_flush_fade_and_owner_races(self): self.verify('fade')
    def test_13_debug_release_input_caption_dispatch(self): self.verify('ui_mode')
    def test_14_actual_source_latency_marker(self): self.verify('latency')
    def test_15_s1_first_audio_response_mapping(self): self.verify('s1_latency')
    def test_16_borrowed_native_context_fixture(self): self.verify('fixture_latency')


if __name__ == '__main__':
    unittest.main()
