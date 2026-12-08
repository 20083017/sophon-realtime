#!/usr/bin/env python3
"""One bounded S1B browser diagnostic; dry-run by default. Run with -m live.s1_browser_smoke."""
from __future__ import annotations

import argparse
import array
import base64
import datetime as dt
import hashlib
import http.client
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, parse_qs
import uuid
import wave
from dataclasses import dataclass

from live import replay
from live import s1_browser_scenario as scenario
from live import s1_browser_direct as direct
from live.tests.test_diagnostic_viewer import DevTools

ROOT = Path(__file__).resolve().parent
ASSETS = {'/index.html?route=s1_b': 'index.html', '/s1.js': 's1.js',
          '/playback.js': 'playback.js', '/output-worklet.js': 'output-worklet.js'}
CAP_SCHEMA = 'sophon.s1-application.capabilities.v1'
MAX_FRAME_BYTES = 1024 * 1024
MAX_FRAMES = 4096
TYPES = frozenset(('session.update', 'session.created', 'session.updated',
    'input_audio_buffer.append', 'input_audio_buffer.speech_started',
    'input_audio_buffer.speech_stopped', 'input_audio_buffer.committed',
    'conversation.item.input_audio_transcription.completed', 'response.created',
    'response.output_item.added', 'response.content_part.added', 'response.output_audio.delta',
    'response.output_audio.done', 'response.output_audio_transcript.delta',
    'response.output_audio_transcript.done', 'response.output_text.delta', 'response.text.delta',
    'response.done', 'response.function_call_arguments.done', 'error'))
ERROR_CODES = frozenset(('native-request-rejected', 'current-input-transcription-unavailable',
    'stale-call-not-executed', 'application-operation-failed-or-unknown',
    'server_error', 'invalid_request_error'))


class SmokeError(Exception):
    """Only fixed, payload-free error codes cross the CLI boundary."""
    def __init__(self, code, exit_code=2):
        self.code, self.exit_code = code, exit_code
        super().__init__(code)


def checked_path(value, *, exists=True):
    path = Path(value).absolute()
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise SmokeError('linked_path_refused')
    return path.resolve(strict=exists)


def bounded_file(path, limit):
    path = checked_path(path)
    if not path.is_file() or path.stat().st_size > limit:
        raise SmokeError('invalid_file_size')
    data = path.read_bytes()
    if len(data) > limit:
        raise SmokeError('invalid_file_size')
    return data


def parse_json(raw):
    try:
        return replay.parse_json(raw)
    except (replay.ReplayError, ValueError, TypeError, UnicodeError):
        raise SmokeError('invalid_json') from None


def utc(value):
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.utcoffset() != dt.timedelta(0):
            raise ValueError
        return parsed
    except (ValueError, TypeError, AttributeError):
        raise SmokeError('invalid_utc') from None


def selected_url(value):
    try:
        u = urlsplit(value)
        if (u.scheme != 'http' or u.hostname not in ('localhost', '127.0.0.1')
                or not u.port or u.username is not None or u.password is not None
                or u.netloc != f'{u.hostname}:{u.port}' or u.path != '/index.html'
                or u.fragment
                or any(ord(c) <= 32 or ord(c) >= 127 for c in value)):
            raise ValueError
        query = parse_qs(u.query, keep_blank_values=True)
        if (query.get('route') != ['s1_b'] or set(query) - {'route', 'mode'}
                or 'mode' in query and query['mode'] not in (['debug'], ['release'])):
            raise ValueError
        return f'http://{u.netloc}'
    except ValueError:
        raise SmokeError('selected_url_required') from None


def capacity_snapshot(data):
    if (not isinstance(data, dict) or data.get('schema') != CAP_SCHEMA
            or not isinstance(data.get('routes'), dict)
            or any(type(data['routes'].get(k)) is not bool for k in ('s1_b', 's1_a'))
            or type(data.get('sessions_remaining')) is not int
            or not 0 <= data['sessions_remaining'] <= 1000000):
        raise SmokeError('capacity_or_route_refused', 3)
    return data


def asset_name(endpoint):
    # Explicit aliases only: navigation mode never widens source/network policy.
    if endpoint in ('/index.html?route=s1_b&mode=debug', '/index.html?route=s1_b&mode=release'):
        return 'index.html'
    return ASSETS.get(endpoint)


def capacity(data, *, dev_ignore_session_allowance=False):
    data = capacity_snapshot(data)
    exhausted_route = (dev_ignore_session_allowance and data['sessions_remaining'] == 0)
    if (data['routes']['s1_a'] is not False
            or not (data['routes']['s1_b'] is True or exhausted_route)
            or (data['sessions_remaining'] < 2 and not dev_ignore_session_allowance)):
        raise SmokeError('capacity_or_route_refused', 3)
    return data['sessions_remaining']


def load_fixture():
    """Exercise the actual repository WAV/parser and replay pins, not arbitrary audio."""
    path = checked_path(ROOT / 'cases/zh_chat1.wav')
    try:
        audio = replay.load_wav(path)
        replay.verify_test_fixture(audio)
    except replay.ReplayError:
        raise SmokeError('fixture_pin_or_format_invalid') from None
    catalog = parse_json(bounded_file(ROOT / 'cases/cases.json', 65536))
    if not isinstance(catalog, list):
        raise SmokeError('fixture_pin_or_catalog_invalid')
    cases = [c for c in catalog if isinstance(c, dict) and c.get('id') == 'zh_chat1']
    if (audio.info['sha256'] != replay.TEST_TLS_SHA256
            or audio.info['pcm_sha256'] != replay.TEST_TLS_PCM_SHA256
            or audio.info['sample_rate'] != 24000 or len(cases) != 1
            or cases[0].get('lang') != 'zh' or cases[0].get('expect') != 'none'):
        raise SmokeError('fixture_pin_or_catalog_invalid')
    return audio


@dataclass(frozen=True)
class Inputs:
    receipt: Path
    output: Path
    origin: str
    url: str
    expiry: dt.datetime
    claim: Path
    audio: replay.Audio
    assets: dict
    execute: bool
    timeout_s: float
    observe_s: float
    browser: Path | None
    scenario: str = "single"
    record_sequence: bool = False
    record_video: bool = False
    audios: tuple = ()
    dev_ignore_session_allowance: bool = False
    receipt_sessions_remaining: int | None = None
    ui_mode: str = 'debug'


def load_inputs(args):
    multi = args.scenario in (scenario.SCENARIO, direct.SCENARIO)
    if args.timeout_s is None:
        args.timeout_s = 240 if multi else 55
    if args.observe_s is None:
        args.observe_s = 210 if multi else 35
    if (args.record_sequence or args.record_video) and not multi:
        raise SmokeError('recording_requires_explicit_scenario')
    if (not math.isfinite(args.timeout_s) or not 20 <= args.timeout_s <= (240 if multi else 60)
            or not math.isfinite(args.observe_s) or not 5 <= args.observe_s <= (210 if multi else 35)
            or args.observe_s > args.timeout_s - 15):
        raise SmokeError('invalid_time_budget')
    base = checked_path(Path(os.environ['LOCALAPPDATA']) / 'Sophon/evidence')
    receipt = checked_path(args.receipt)
    output = checked_path(args.output, exists=False)
    if (not receipt.is_relative_to(base) or not output.is_relative_to(base)
            or output == base or output.exists() or not output.parent.is_dir()
            or output.is_relative_to(base / 's1-browser-smoke-state')):
        raise SmokeError('new_user_local_output_required')
    origin = selected_url(args.url)
    query = parse_qs(urlsplit(args.url).query, keep_blank_values=True)
    ui_mode = args.ui_mode or (query.get('mode') or ['debug'])[0]
    if args.ui_mode is not None and 'mode' in query and query['mode'] != [ui_mode]:
        raise SmokeError('ui_mode_url_conflict')
    navigation_url = origin + '/index.html?route=s1_b&mode=' + ui_mode
    raw = parse_json(bounded_file(receipt, 256 * 1024))
    try:
        r = raw['result']
        app = r['app_effective']
        config = app['effective_config']
        if (type(raw['exit_status']) is not int or raw['exit_status'] != 0 or raw['ambiguous'] is not False or r['ready'] is not True
                or type(app['api_key_count']) is not int or app['api_key_count'] != 0 or app['backoffice_enabled'] is not False
                or type(config['mario_request_limit']) is not int or config['mario_request_limit'] != 0
                or not isinstance(config['allowed_origins'], list) or origin not in config['allowed_origins']
                or type(config['session_limit']) is not int
                or config['session_limit'] < (1 if args.dev_ignore_session_allowance else 2)):
            raise SmokeError('ready_selected_app_receipt_required')
        expiry = utc(r['expiry_utc'])
        now = dt.datetime.now(dt.timezone.utc)
        issued = utc(r['ts_utc'])
        if issued > now + dt.timedelta(seconds=5) or issued >= expiry:
            raise SmokeError('invalid_receipt_time')
        if expiry <= now + dt.timedelta(seconds=args.timeout_s):
            raise SmokeError('session_expired_or_insufficient_time', 3)
        receipt_remaining = capacity(r['capability'],
            dev_ignore_session_allowance=args.dev_ignore_session_allowance)
        # Copies/refreshed receipts and hostname aliases must not renew a claim.
        owner = r['listeners']['app']
        identity = {k: owner[k] for k in ('pid', 'start_ticks', 'cwd', 'exe')}
        if type(identity['pid']) is not int or identity['pid'] <= 0 or not all(
                isinstance(identity[k], str) and 0 < len(identity[k]) < 1024
                for k in ('start_ticks', 'cwd', 'exe')):
            raise SmokeError('invalid_app_identity')
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        claim = checked_path(base / 's1-browser-smoke-state' / (key + '.json'), exists=False)
        if claim.exists():
            raise SmokeError('receipt_attempt_already_claimed', 3)
        assets = {}
        for endpoint, filename in ASSETS.items():
            pin = r['http']['app'][endpoint]
            digest = hashlib.sha256(bounded_file(ROOT / 'sophon_live/static' / filename,
                                                MAX_FRAME_BYTES)).hexdigest()
            if pin['status'] != 200 or pin['sha256'] != digest:
                raise SmokeError('receipt_source_hash_mismatch')
            assets[navigation_url[len(origin):] if filename == 'index.html' else endpoint] = digest
    except (KeyError, TypeError, AttributeError):
        raise SmokeError('ready_selected_app_receipt_required') from None
    audios = scenario.load_scenario(ROOT) if multi else ()
    audio = audios[0] if multi else load_fixture()
    browser = None
    if args.execute:
        if os.name != 'nt':
            raise SmokeError('windows_control_required')
        candidates = [Path(args.browser)] if args.browser else [
            Path(os.environ[k]) / 'Google/Chrome/Application/chrome.exe'
            for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA') if os.environ.get(k)]
        browser = next((checked_path(p) for p in candidates if p.is_file()), None)
        if browser is None or browser.name.lower() != 'chrome.exe':
            raise SmokeError('installed_chrome_required')
    elif args.browser:
        raise SmokeError('browser_option_requires_execute')
    return Inputs(receipt, output, origin, navigation_url, expiry, claim, audio, assets,
                  args.execute, args.timeout_s, args.observe_s, browser, args.scenario,
                  args.record_sequence, args.record_video, audios,
                  args.dev_ignore_session_allowance, receipt_remaining, ui_mode)


def timed_record(origin):
    return dict(ts_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                mono_ms=round(time.monotonic_ns() / 1_000_000, 3),
                clock_domain='backend_monotonic', clock_origin=origin)


def request_bytes(url, limit, timeout_s):
    """Direct credential-free HTTP, no proxy, redirects, TLS bypass or alternate target."""
    u = urlsplit(url)
    connection = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout_s)
    try:
        connection.request('GET', u.path + ('?' + u.query if u.query else ''),
                           headers={'Cache-Control': 'no-store'})
        response = connection.getresponse()
        if response.status != 200:
            raise SmokeError('http_busy_or_unavailable' if response.status == 429
                             else 'http_preflight_failed', 3)
        data = response.read(limit + 1)
        if len(data) > limit:
            raise SmokeError('http_response_oversize', 3)
        return data
    finally:
        connection.close()


def padded_wav(audio):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(24000)
        target.writeframes(b'\0' * (24000 * 2 * 12) + audio.pcm + b'\0' * (24000 * 2 * 20))
    return buffer.getvalue()


def pcm_summary(delta):
    if not isinstance(delta, str) or len(delta) > MAX_FRAME_BYTES:
        raise SmokeError('invalid_pcm', 4)
    try:
        data = base64.b64decode(delta, validate=True)
        if len(data) % 2:
            raise ValueError
        samples = array.array('h')
        samples.frombytes(data)
        if sys.byteorder != 'little':
            samples.byteswap()
        return len(samples), sum(s != 0 for s in samples), max(map(abs, samples), default=0)
    except (ValueError, TypeError):
        raise SmokeError('invalid_pcm', 4) from None


class Observations:
    """Reduce transport data immediately; never retain payload-bearing errors."""
    def __init__(self, sequence=None):
        self.sequence = sequence
        self.data = dict(socket_attempts=0, handshake_status=None, sent={}, received={}, terminal_statuses=[],
            error_codes=[], ids=[], ids_scope='observed_gateway_aliases_not_native', audio_sample_count=0, audio_nonzero_sample_count=0,
            pcm16_peak_abs=0, max_final_transcript_chars=0, max_input_transcript_chars=0,
            sample_rate_hz=24000, sample_domain='gateway_output_pcm16le_received',
            invalid_events=0, transport_errors=0, unexpected_network=0, browser_errors=0,
            ui_mode=None, ui_asr_enabled=None)
        self.frames = 0

    def frame(self, direction, payload):
        self.frames += 1
        if self.frames > (16384 if self.sequence else MAX_FRAMES):
            raise SmokeError('wire_event_budget_exhausted', 4)
        try:
            if not isinstance(payload, str) or len(payload) > MAX_FRAME_BYTES:
                raise ValueError
            event = parse_json(payload)
            if not isinstance(event, dict) or not isinstance(event.get('type'), str):
                raise ValueError
            kind = event['type']
            if self.sequence:
                self.sequence.frame(direction, event)
            counts = self.data[direction]
            label = kind if kind in TYPES else 'other'
            counts[label] = counts.get(label, 0) + 1
            if direction != 'received':
                return
            if kind == 'session.updated':
                session = event.get('session') or {}
                mode, enabled = session.get('ui_mode'), session.get('ui_asr_enabled')
                if mode is not None or enabled is not None:
                    if mode not in ('debug', 'release') or type(enabled) is not bool or enabled != (mode == 'debug'):
                        raise ValueError
                    if self.data['ui_mode'] not in (None, mode):
                        raise ValueError
                    self.data.update(ui_mode=mode, ui_asr_enabled=enabled)
            if kind == 'response.output_audio.delta':
                count, nonzero, peak = pcm_summary(event.get('delta'))
                if self.data['audio_sample_count'] + count > 16 * 1024 * 1024:
                    raise ValueError
                self.data['audio_sample_count'] += count
                self.data['audio_nonzero_sample_count'] += nonzero
                self.data['pcm16_peak_abs'] = max(self.data['pcm16_peak_abs'], peak)
            if kind in ('response.output_audio_transcript.done',
                        'conversation.item.input_audio_transcription.completed'):
                text = event.get('transcript')
                if not isinstance(text, str):
                    raise ValueError
                field = 'max_input_transcript_chars' if kind.startswith('conversation.') else 'max_final_transcript_chars'
                self.data[field] = max(self.data[field], len(text))
            if kind == 'response.done':
                status = event['response']['status']
                self.data['terminal_statuses'] = (self.data['terminal_statuses'] + [
                    status if status in ('completed', 'failed', 'cancelled', 'incomplete') else 'unknown'])[-32:]
            if kind == 'error':
                code = event['error'].get('code')
                self.data['error_codes'] = (self.data['error_codes'] + [code if code in ERROR_CODES else 'other'])[-32:]
            candidates = [('session_id', event.get('session', {}).get('id'), 'sess_'),
                          ('response_id', event.get('response_id') or event.get('response', {}).get('id'), 'resp_'),
                          ('item_id', event.get('item_id') or event.get('item', {}).get('id'), 'item_')]
            for key, value, prefix in candidates:
                if (len(self.data['ids']) < 32 and isinstance(value, str)
                        and re.fullmatch(prefix + r'[A-Za-z0-9_-]{1,96}', value)
                        and {key: value} not in self.data['ids']):
                    self.data['ids'].append({key: value})
        except (SmokeError, ValueError, KeyError, TypeError, AttributeError):
            self.data['invalid_events'] += 1
            raise SmokeError('invalid_server_or_wire_data', 4) from None


def render_summary(value):
    if value is None:
        return None
    try:
        start, end, consumed, rate = (value[k] for k in
                                     ('sample_start', 'sample_end', 'consumed_samples', 'sample_rate_hz'))
        if (not all(type(n) is int for n in (start, end, consumed, rate))
                or not 0 <= start <= end <= 2**53 or consumed != end - start or rate != 24000
                or type(value['render_sample_rate_hz']) is not int
                or not 8000 <= value['render_sample_rate_hz'] <= 192000
                or not isinstance(value['ts_utc'], str) or len(value['ts_utc']) > 40
                or value['clock_domain'] != 'browser_perf_now'
                or value['sample_domain'] != 'transmitted_source_pcm'
                or not re.fullmatch(r'page_[a-f0-9-]{36}', value['clock_origin'])
                or type(value['mono_ms']) not in (int, float)
                or not math.isfinite(value['mono_ms']) or value['mono_ms'] < 0):
            raise ValueError
        utc(value['ts_utc'])
        return dict(sample_start=start, sample_end=end, consumed_samples=consumed,
            sample_rate_hz=rate, sample_domain='transmitted_source_pcm',
            render_sample_rate_hz=value['render_sample_rate_hz'],
            boundary='browser_received_render_report', ts_utc=value['ts_utc'],
            mono_ms=round(value['mono_ms'], 3), clock_domain='browser_perf_now',
            clock_origin=value['clock_origin'], identity_scope='client_local_s1_delivery',
            trace_complete=False, native_generation_id=None, speculative_release='unknown')
    except (SmokeError, KeyError, TypeError, ValueError):
        raise SmokeError('invalid_render_data', 4) from None


SNAPSHOT = """({has_session:!!current,running,context_running:current?.ctx?.state==='running',
 mic_live:current?.stream?.getAudioTracks()[0]?.readyState==='live',
 socket_open:current?.ws?.readyState===1,render:current?.renderEvidence||null,
 socket_attempts:window.__s1SocketAttempts, ui_mode:current?.uiMode,
 ui_asr_enabled:current?.uiAsrEnabled, ui_mode_acknowledged:current?.uiModeAcknowledged,
 input_caption_count:document.querySelectorAll('#chat .user').length,
 asr_status_hidden:document.querySelector('#s1-transcript').closest('li').hidden})"""


class PageTools(DevTools):
    def __init__(self, url, inputs, observations, deadline):
        try:
            super().__init__(url, inputs.url)
        except BaseException:
            if getattr(self, 'sock', None):
                self.sock.close()
            raise
        self.deadline = deadline
        self.sock.settimeout(2)
        self.origin, self.expected_ws = inputs.origin, 'ws' + inputs.origin[4:] + '/v1/realtime?route=s1_b'
        self.allowed = {inputs.url, *(inputs.origin + p for p in ASSETS if not p.startswith('/index.')),
                        inputs.origin + '/s1-capabilities', inputs.origin + '/favicon.ico'}
        self.observations = observations

    def evaluate(self, expression):
        result = self.command('Runtime.evaluate', dict(expression=expression, awaitPromise=True,
                              returnByValue=True, timeout=2000))
        if 'exceptionDetails' in result:
            raise SmokeError('browser_evaluation_failed', 4)
        return result.get('result', {}).get('value')

    def _event(self, event):
        method, p = event.get('method'), event.get('params', {})
        data = self.observations.data
        if method == 'Network.webSocketCreated':
            data['socket_attempts'] += 1
            if p.get('url') != self.expected_ws or data['socket_attempts'] > 1:
                data['unexpected_network'] += 1
                raise SmokeError('unexpected_socket', 4)
        elif method == 'Network.webSocketHandshakeResponseReceived':
            status = p.get('response', {}).get('status')
            if type(status) is not int or not 100 <= status <= 599:
                raise SmokeError('invalid_handshake_status', 4)
            data['handshake_status'] = status
            if status != 101:
                data['transport_errors'] += 1
        elif method in ('Network.webSocketFrameReceived', 'Network.webSocketFrameSent'):
            response = p.get('response', {})
            if response.get('opcode') != 1:
                raise SmokeError('invalid_wire_opcode', 4)
            self.observations.frame('sent' if method.endswith('Sent') else 'received', response.get('payloadData'))
        elif method == 'Network.webSocketClosed':
            if self.observations.sequence:
                self.observations.sequence.disconnected = True
        elif method in ('Network.webSocketFrameError', 'Network.webTransportCreated'):
            data['transport_errors'] += 1
        elif method in ('Fetch.requestPaused', 'Network.requestWillBeSent'):
            request = p.get('request', {})
            url = request.get('url', '')
            blob = re.fullmatch(re.escape('blob:' + self.origin + '/') + r'[a-fA-F0-9-]{36}', url)
            allowed = request.get('method') == 'GET' and (url in self.allowed or blob is not None)
            if not allowed:
                data['unexpected_network'] += 1
            if method == 'Fetch.requestPaused':
                self.serial += 1
                self._send(dict(id=self.serial, sessionId=self.session,
                    method='Fetch.continueRequest' if allowed else 'Fetch.failRequest',
                    params=dict(requestId=p['requestId'], **({} if allowed else {'errorReason': 'BlockedByClient'}))))
            if not allowed:
                raise SmokeError('unexpected_network_blocked', 4)
        elif method == 'Runtime.exceptionThrown':
            data['browser_errors'] += 1


class Browser:
    """Own one isolated Chrome tree; never attach to an existing user's browser."""
    def __init__(self, inputs, observations, deadline):
        self.inputs, self.observations, self.deadline = inputs, observations, deadline
        self.profile, self.wav = inputs.output / 'profile', inputs.output / 'capture.wav'
        self.process = self.tools = self.watchdog = None
        self.expired = False
        self.cleanup = dict(session_stop_ack=False, browser_reaped=False, profile_removed=False,
                            padded_fixture_removed=False)

    def kill(self):
        if self.process and self.process.poll() is None:
            subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'],
                           check=True, capture_output=True, timeout=4)
            self.process.wait(timeout=2)

    def prepare(self):
        with self.wav.open('xb') as target:
            target.write(padded_wav(self.inputs.audio))
        environment = dict(os.environ, TEMP=str(self.inputs.output), TMP=str(self.inputs.output),
                           TMPDIR=str(self.inputs.output), PYTHONDONTWRITEBYTECODE='1')
        command = [str(self.inputs.browser), '--headless=new', '--remote-debugging-port=0',
            '--remote-debugging-address=127.0.0.1', f'--user-data-dir={self.profile}',
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--no-first-run', '--no-default-browser-check', '--disable-extensions',
            '--disable-default-apps', '--metrics-recording-only', '--disable-breakpad',
            '--disable-features=MediaRouter,OptimizationHints,AutofillServerCommunication',
            '--password-store=basic', '--no-proxy-server', '--use-fake-device-for-media-stream',
            '--use-fake-ui-for-media-stream', f'--use-file-for-fake-audio-capture={self.wav}%noloop',
            '--mute-audio', 'about:blank']
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, cwd=self.inputs.output, env=environment)
        def expire():
            self.expired = True
            try:
                self.kill()
            except (OSError, subprocess.SubprocessError):
                pass  # close() retries owned cleanup and reports failure; never retries inference.
        self.watchdog = threading.Timer(max(.01, self.deadline - time.monotonic()), expire)
        self.watchdog.daemon = True
        self.watchdog.start()
        ready_deadline = min(self.deadline, time.monotonic() + 8)
        while time.monotonic() < ready_deadline:
            if self.process.poll() is not None:
                raise SmokeError('chrome_exited_before_ready', 4)
            try:
                lines = bounded_file(self.profile / 'DevToolsActivePort', 4096).decode('ascii').splitlines()
                if len(lines) == 2 and lines[0].isdigit() and 0 < int(lines[0]) < 65536:
                    break
            except (FileNotFoundError, PermissionError):
                pass
            time.sleep(.025)
        else:
            raise SmokeError('chrome_readiness_timeout', 4)
        version = parse_json(request_bytes(f'http://127.0.0.1:{int(lines[0])}/json/version', 16384, 2))
        product = version.get('Browser', '')
        if isinstance(product, str) and re.fullmatch(r'(HeadlessChrome|Chrome)/[0-9.]{1,32}', product):
            self.observations.data['browser_product'] = product
        self.tools = PageTools(version['webSocketDebuggerUrl'], self.inputs, self.observations, self.deadline)
        target = self.tools.command('Target.createTarget', {'url': 'about:blank'}, page=False)['targetId']
        self.tools.session = self.tools.command('Target.attachToTarget', {'targetId': target, 'flatten': True},
                                                page=False)['sessionId']
        for method in ('Page.enable', 'Runtime.enable', 'Network.enable'):
            self.tools.command(method)
        self.tools.command('Network.setCacheDisabled', {'cacheDisabled': True})
        self.tools.command('Network.setBypassServiceWorker', {'bypass': True})
        self.tools.command('Fetch.enable', {'patterns': [{'urlPattern': '*'}]})
        guard = """window.__s1SocketAttempts=0;const Socket=window.WebSocket;
        window.WebSocket=class extends Socket {constructor(url,...rest){
        if(url!==EXPECTED||++window.__s1SocketAttempts>1)throw Error('socket_bound');super(url,...rest)}};
        window.WebTransport=class {constructor(){throw Error('transport_denied')}};""".replace(
            'EXPECTED', json.dumps(self.tools.expected_ws))
        self.tools.command('Page.addScriptToEvaluateOnNewDocument', {'source': guard})
        if self.inputs.dev_ignore_session_allowance:
            self.tools.command('Page.addScriptToEvaluateOnNewDocument',
                {'source': 'window.__sophonDevSessionAllowanceOverride=true;'})
        if self.inputs.scenario != 'single':
            source = bounded_file(ROOT / 's1_browser_recording.js', 16384).decode('utf-8')
            self.tools.command('Page.addScriptToEvaluateOnNewDocument', {'source': source})
            self.tools.command('Emulation.setDeviceMetricsOverride', dict(width=960, height=720,
                deviceScaleFactor=1, mobile=False))
        self.tools.command('Page.navigate', {'url': self.inputs.url})
        for _ in range(50):
            if self.tools.evaluate('document.readyState==="complete" && typeof SophonS1Playback!=="undefined"'):
                return
            time.sleep(.025)
        raise SmokeError('page_readiness_timeout', 4)

    def capacity(self):
        return self.tools.evaluate("fetch('/s1-capabilities',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('cap');return r.json()})")

    def start(self):
        self.tools.evaluate("document.querySelector('#go').scrollIntoView({block:'center'})")
        point = self.tools.evaluate("(()=>{const r=document.querySelector('#go').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()")
        for kind in ('mousePressed', 'mouseReleased'):
            self.tools.command('Input.dispatchMouseEvent', dict(type=kind, x=point['x'], y=point['y'],
                                                               button='left', clickCount=1))

    def snapshot(self):
        if self.inputs.scenario == 'single':
            return self.tools.evaluate(SNAPSHOT)
        expression = """(()=>{const base=SNAP;
          const entry=[...(current?.s1?.owners.entries()||[])].reverse().find(([k,r])=>
            current.player.records.get(current.player.key(r.p))?.final);
          const local=entry&&current.player.records.get(current.player.key(entry[1].p));
          return {...base,player_active:!!current?.player?.active,source_active:!!window.__s1Fixture.active,
            latency_events:window.__sophonLatencyEvents?.splice(0)||[],
            drain:local?.final?{response_id:entry[1].rid,item_id:entry[0].slice(entry[1].rid.length+1),
            status:local.final.status,sample_end:local.final.end_sample,
            consumed_samples:local.final.end_sample-local.final.start_sample}:null};})()"""
        return self.tools.evaluate(expression.replace('SNAP', SNAPSHOT))

    def play(self, audio, metadata=None):
        raw = base64.b64encode(audio.pcm).decode('ascii')
        args = json.dumps(raw) + (',' + json.dumps(metadata) if metadata is not None else '')
        if self.tools.evaluate('window.__s1Fixture.play(' + args + ')') is not True:
            raise SmokeError('controlled_source_failed', 4)

    def video_frame(self):
        frame = self.tools.command('Page.captureScreenshot', dict(format='jpeg', quality=65,
            captureBeyondViewport=False))['data']
        if len(frame) > MAX_FRAME_BYTES:
            raise SmokeError('page_frame_oversize', 4)
        image_url = 'data:image/jpeg;base64,' + frame
        self.tools.allowed.add(image_url)  # Exactly this owned frame, not arbitrary data/network requests.
        try:
            self.tools.evaluate('window.__s1Video.frame(' + json.dumps(frame) + ')')
        finally:
            self.tools.allowed.discard(image_url)

    def video_start(self):
        return self.tools.evaluate('window.__s1Video.start()')

    def video_finish(self):
        result = self.tools.evaluate('window.__s1Video.finish()')
        if (not isinstance(result, dict) or result.get('playable') is not True
                or type(result.get('bytes')) is not int or not 0 < result['bytes'] <= scenario.MAX_VIDEO_BYTES
                or result.get('nonzero_audio_samples', 0) <= 0 or result.get('frames', 0) < 2):
            raise SmokeError('video_not_playable_with_audio', 5)
        path = checked_path(self.inputs.output / 'session.webm', exists=False)
        digest = hashlib.sha256()
        with path.open('xb') as target:
            for offset in range(0, result['bytes'], 196608):
                raw = self.tools.evaluate('window.__s1Video.chunk(' + str(offset) + ')')
                data = base64.b64decode(raw, validate=True)
                if len(data) != min(196608, result['bytes']-offset):
                    raise SmokeError('video_chunk_invalid', 4)
                target.write(data)
                digest.update(data)
        return dict(result, sha256=digest.hexdigest(), artifact='session.webm')

    def close(self):
        failed = False
        if self.tools:
            try:
                if self.inputs.scenario != 'single':
                    self.cleanup['media_closed'] = self.tools.evaluate(
                        '(async()=>{const v=window.__s1Video.close();return (await window.__s1Fixture.close())&&v})()') is True
                self.cleanup['session_stop_ack'] = self.tools.evaluate(
                    '(async()=>{if(current)await stop(false);return current===null})()') is True
                self.tools.command('Browser.close', page=False)
            except Exception:
                failed = True
            finally:
                self.tools.close()
        try:
            if self.process:
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.kill()
                self.cleanup['browser_reaped'] = self.process.poll() is not None
                self.cleanup['browser_exit_code'] = self.process.poll()
                failed = failed or self.process.poll() != 0
        finally:
            if self.watchdog:
                self.watchdog.cancel()
                self.watchdog.join(timeout=4)
        if self.process and self.process.poll() is None:
            raise SmokeError('owned_browser_cleanup_failed', 4)
        if self.profile.exists():
            pending = [self.profile]
            while pending:
                directory = checked_path(pending.pop())
                if not directory.is_relative_to(self.inputs.output):
                    raise SmokeError('linked_cleanup_refused', 4)
                for child in directory.iterdir():
                    resolved = checked_path(child)
                    if resolved.is_dir():
                        pending.append(resolved)
            shutil.rmtree(self.profile)
        self.cleanup['profile_removed'] = not self.profile.exists()
        if self.wav.exists():
            checked_path(self.wav).unlink()
        self.cleanup['padded_fixture_removed'] = not self.wav.exists()
        if failed or self.expired:
            raise SmokeError('browser_stop_or_watchdog_failure', 4)


def write_new_json(path, value):
    checked_path(path, exists=False)
    with path.open('x', encoding='utf-8') as target:
        json.dump(value, target, ensure_ascii=True, allow_nan=False, separators=(',', ':'))
        target.write('\n')
        target.flush()
        os.fsync(target.fileno())


def observe_ui_mode(snapshot, inputs, observations, summary):
    if not snapshot.get('running') or observations.data['ui_mode'] is None:
        return
    mode = inputs.ui_mode
    if (snapshot.get('ui_mode') != mode or snapshot.get('ui_asr_enabled') is not (mode == 'debug')
            or snapshot.get('ui_mode_acknowledged') is not True
            or observations.data['ui_mode'] != mode
            or observations.data['ui_asr_enabled'] is not (mode == 'debug')
            or snapshot.get('asr_status_hidden') is not (mode == 'release')
            or type(snapshot.get('input_caption_count')) is not int
            or snapshot['input_caption_count'] < 0
            or mode == 'release' and snapshot['input_caption_count'] != 0):
        raise SmokeError('ui_mode_mismatch', 5)
    summary['ui_mode_verified'] = True
    summary['ui_presentation'] = {k: snapshot[k] for k in (
        'ui_mode', 'ui_asr_enabled', 'ui_mode_acknowledged', 'input_caption_count', 'asr_status_hidden')}


def classify(data, render, *, require_asr=True):
    if any(data[k] for k in ('invalid_events', 'transport_errors', 'unexpected_network', 'browser_errors')) or data['error_codes']:
        return 'transport_or_data_failure', 4
    if data['audio_nonzero_sample_count'] == 0:
        return 'no_nonzero_audio_observed', 5
    if not render or render['consumed_samples'] <= 0:
        return 'nonzero_audio_without_local_render', 5
    if data['max_final_transcript_chars'] == 0 or 'completed' not in data['terminal_statuses']:
        return 'render_observed_reply_unqualified', 5
    if require_asr and (not data['received'].get('conversation.item.input_audio_transcription.completed')
            or data['max_input_transcript_chars'] <= 0):
        return 'input_transcription_unconfirmed', 5
    return 'transport_nonzero_pcm_local_render_observed', 0


def run(inputs, *, get_bytes=request_bytes, browser_factory=Browser):
    clock_origin = 's1_browser_smoke_' + uuid.uuid4().hex
    summary = dict(schema='sophon.s1-browser-smoke.v1', mode='execute' if inputs.execute else 'dry_run',
        result='dry_run_validated_no_network', attempt_claimed=False, native_acceptance='unverified',
        fixture='zh_chat1', reserved_human_sessions=1, output_muted=True,
        semantics='unverified', physical_audibility='unverified', native_history='unverified',
        trace_complete=False, native_session_id=None, turn_id=None, generation_id=None,
        delivery_id=None, speculative_release='unknown', observations=None, render=None,
        cleanup=None, **timed_record(clock_origin))
    summary.update(ui_mode=inputs.ui_mode, ui_mode_verified=False, ui_presentation=None)
    if inputs.dev_ignore_session_allowance:
        summary.update(dev_ignore_session_allowance=True, warnings=[],
                       reserved_human_sessions=0, human_reserve_enforced=False)

    def warn_capacity(remaining):
        if inputs.dev_ignore_session_allowance and remaining < 2:
            warning = ('reported_session_allowance_zero' if remaining == 0
                       else 'reported_human_reserve_unavailable')
            if warning not in summary['warnings']:
                summary['warnings'].append(warning)
                print(('Development allowance override: upstream reports zero remaining sessions; '
                       if remaining == 0 else 'Development allowance override: human reserve unavailable; ')
                      + 'upstream admission, attempt claims and live authority remain unchanged.', file=sys.stderr)

    def checked_capacity(value):
        remaining = capacity(value, dev_ignore_session_allowance=inputs.dev_ignore_session_allowance)
        warn_capacity(remaining)
        return remaining

    if inputs.receipt_sessions_remaining is not None:
        warn_capacity(inputs.receipt_sessions_remaining)
    multi = inputs.scenario != 'single'
    if multi:
        summary.update(scenario=inputs.scenario, fixture='s1b-tool-flow-v1',
            record_sequence=inputs.record_sequence, record_video=inputs.record_video,
            scenario_turns_completed=0, application_evidence='required_offline_after_collection')
    if not inputs.execute:
        return summary, 0
    finish_deadline = time.monotonic() + inputs.timeout_s
    deadline = finish_deadline - (12 if multi else 8)
    browser = None
    output_created = False
    code = 4
    observations = Observations((direct.DirectSequence if inputs.scenario == direct.SCENARIO else scenario.Sequence)(inputs.record_sequence) if multi else None)
    try:
        if inputs.claim.exists():
            raise SmokeError('receipt_attempt_already_claimed', 3)
        summary['capacity_before'] = checked_capacity(parse_json(get_bytes(
            inputs.origin + '/s1-capabilities', 16384, 3)))
        for endpoint, digest in inputs.assets.items():
            if hashlib.sha256(get_bytes(inputs.origin + endpoint, MAX_FRAME_BYTES, 3)).hexdigest() != digest:
                raise SmokeError('served_source_hash_mismatch', 3)
        if inputs.expiry <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=inputs.timeout_s):
            raise SmokeError('session_expired_or_insufficient_time', 3)
        if time.monotonic() + inputs.observe_s + 8 > deadline:
            raise SmokeError('preflight_budget_exhausted', 4)
        checked_path(inputs.claim.parent, exists=False).mkdir(exist_ok=True)
        try:
            write_new_json(inputs.claim, dict(schema='sophon.s1-browser-attempt.v1', limit=1,
                route='s1_b', fixture=summary['fixture'],
                reserved_human_sessions=summary['reserved_human_sessions'],
                status='claimed_before_browser_no_retry', **timed_record(clock_origin)))
        except FileExistsError:
            raise SmokeError('receipt_attempt_already_claimed', 3) from None
        summary['attempt_claimed'] = True
        checked_path(inputs.output, exists=False).mkdir()
        output_created = True
        browser = browser_factory(inputs, observations, deadline)
        browser.prepare()
        summary['capacity_before_click'] = checked_capacity(browser.capacity())
        if inputs.expiry <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=inputs.observe_s + 5):
            raise SmokeError('session_expired_before_click', 3)
        if time.monotonic() + inputs.observe_s > deadline:
            raise SmokeError('preclick_budget_exhausted', 4)
        browser.start()  # The only Start dispatch in the entire invocation.
        end = time.monotonic() + inputs.observe_s
        if multi:
            scenario.observe(browser, inputs, observations, summary, end)
        else:
            while time.monotonic() < end:
                snapshot = browser.snapshot()
                if not isinstance(snapshot, dict) or type(snapshot.get('socket_attempts')) is not int:
                    raise SmokeError('invalid_browser_snapshot', 4)
                if not 0 <= snapshot['socket_attempts'] <= 1:
                    raise SmokeError('unexpected_socket', 4)
                observe_ui_mode(snapshot, inputs, observations, summary)
                render = render_summary(snapshot.get('render'))
                if render:
                    summary['render'] = render
                summary['capture_context_observed'] = summary.get('capture_context_observed', False) or (
                    snapshot.get('context_running') is True and snapshot.get('mic_live') is True)
                if observations.data['received'].get('error') or observations.data['transport_errors']:
                    break
                if not snapshot.get('has_session'):
                    break
                time.sleep(min(.1, max(0, end - time.monotonic())))
        summary['result'], code = classify(observations.data, summary['render'], require_asr=inputs.scenario != direct.SCENARIO)
        if code == 0 and not summary['ui_mode_verified']:
            summary['result'], code = 'ui_mode_unconfirmed', 5
        if (code == 0 and inputs.ui_mode == 'debug' and not summary['ui_presentation']['input_caption_count']
                and (inputs.scenario != direct.SCENARIO or observations.data['max_input_transcript_chars'] > 0)):
            summary['result'], code = 'ui_asr_presentation_unconfirmed', 5
        if code == 0 and (not summary.get('capture_context_observed')
                or observations.data['socket_attempts'] != 1
                or not observations.data['received'].get('session.created')
                or not observations.data['sent'].get('input_audio_buffer.append')):
            summary['result'], code = 'capture_or_session_not_confirmed', 5
    except SmokeError as exc:
        summary['result'], code = exc.code, exc.exit_code
    except KeyboardInterrupt:
        summary['result'], code = 'cancelled_no_retry', 130
    except Exception:
        summary['result'], code = 'external_operation_failed_no_retry', 4
    finally:
        if browser:
            try:
                browser.close()
            except Exception:
                summary['result'], code = 'owned_cleanup_incomplete', 4
            summary['cleanup'] = browser.cleanup
        if summary['attempt_claimed'] and observations.data['socket_attempts']:
            try:
                if time.monotonic() > finish_deadline - 2:
                    raise SmokeError('capacity_after_budget_exhausted', 5)
                after = capacity_snapshot(parse_json(get_bytes(inputs.origin + '/s1-capabilities', 16384, 2)))
                summary['capacity_after'] = after['sessions_remaining']
                summary['human_reserve_available_after'] = after['sessions_remaining'] >= 1
                if inputs.dev_ignore_session_allowance:
                    checked_capacity(after)
                if after['sessions_remaining'] < 1 and code == 0 and not inputs.dev_ignore_session_allowance:
                    summary['result'], code = 'human_reserve_not_available_after', 3
            except Exception:
                summary['capacity_after'] = None
                if code == 0:
                    summary['result'], code = 'capacity_after_unverified', 5
        if code == 0:
            summary['result'], code = classify(observations.data, summary['render'], require_asr=inputs.scenario != direct.SCENARIO)
        if multi:
            summary['scenario_turns_completed'] = len(observations.sequence.completed)
            if code == 0:
                summary['result'], code = 'scenario_browser_complete_application_evidence_required', 5
            if output_created:
                try:
                    observations.sequence.emit('browser_closed', cleanup_complete=bool(browser and all(
                        browser.cleanup.get(k) for k in ('session_stop_ack','browser_reaped','profile_removed','padded_fixture_removed'))))
                    observations.sequence.write(inputs.output)
                except Exception:
                    summary['result'], code = 'sequence_write_failed', 4
        summary['observations'] = observations.data
        # Socket creation is not native acceptance: busy/429 can follow.
        summary['gateway_session_created_observed'] = observations.data['received'].get('session.created', 0) > 0
        summary['socket_attempts_observed'] = observations.data['socket_attempts']
        summary.update(timed_record(clock_origin))
        if output_created:
            try:
                write_new_json(inputs.output / 'summary.json', summary)
            except Exception:
                summary['result'], code = 'evidence_write_failed', 4
    return summary, code


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise SmokeError('invalid_arguments')


def parser():
    p = SafeParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--receipt', help='Private current readiness receipt beneath user-local Sophon/evidence')
    p.add_argument('--url', help='Selected HTTP loopback /index.html?route=s1_b with explicit port')
    p.add_argument('--output', help='NEW directory beneath user-local Sophon/evidence; parent must exist')
    p.add_argument('--ui-mode', choices=('debug', 'release'), default=None, help='Presentation: debug test default, release/demo input captions off; backend ASR stays on')
    p.add_argument('--execute', action='store_true', help='Explicit live opt-in; still requires applicable user authority')
    p.add_argument('--dev-ignore-session-allowance', action='store_true',
        help='Development only: skip advisory local capacity/reserve preflight; warn on zero; never override upstream admission, claims or live authority')
    p.add_argument('--timeout-s', type=float, default=None, help='Total seconds including cleanup: single 20..60/default55; scenario 20..240/default240')
    p.add_argument('--observe-s', type=float, default=None, help='Observation seconds: single 5..35/default35; scenario 5..210/default210; leave 15 seconds overhead')
    p.add_argument('--browser', help='Existing Chrome executable (execute only); no install')
    p.add_argument('--scenario', choices=('single', scenario.SCENARIO, direct.SCENARIO), default='single')
    p.add_argument('--record-sequence', action='store_true', help='Private text/closed-tool sequence; explicit scenario only')
    p.add_argument('--record-video', action='store_true', help='Private owned-page WebM with generated audio; explicit scenario only')
    p.add_argument('--verify-recording', help='Offline-only existing private run directory; no browser/network/session')
    p.add_argument('--application-evidence', help='Collected private application-observation JSONL; offline verification only')
    return p


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.verify_recording:
            if (not args.application_evidence or any((args.receipt, args.url, args.output, args.execute,
                    args.record_sequence, args.record_video, args.browser, args.timeout_s, args.observe_s,
                    args.dev_ignore_session_allowance, args.ui_mode))
                    or args.scenario != 'single'):
                raise SmokeError('offline_verification_arguments_required')
            summary, code = scenario.verify_recording(args.verify_recording, args.application_evidence)
        else:
            if not all((args.receipt, args.url, args.output)) or args.application_evidence:
                raise SmokeError('receipt_url_output_required')
            inputs = load_inputs(args)
            summary, code = run(inputs)
    except SmokeError as exc:
        summary, code = dict(schema='sophon.s1-browser-smoke.v1', result=exc.code,
                             attempt_claimed=False), exc.exit_code
    except Exception:
        summary, code = dict(schema='sophon.s1-browser-smoke.v1', result='input_validation_failed',
                             attempt_claimed=False), 2
    print(json.dumps(summary, ensure_ascii=True, allow_nan=False, separators=(',', ':')))
    if code:
        print('S1 browser diagnostic did not qualify; see the safe JSON result.', file=sys.stderr)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
