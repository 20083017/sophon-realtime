"""Offline helper regressions. No current app, browser, model, SSH or service calls."""
import base64
from dataclasses import replace
import datetime as dt
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import wave

from live import s1_browser_smoke as tool


def cap(remaining=2):
    return dict(schema=tool.CAP_SCHEMA, routes=dict(s1_b=True, s1_a=False),
                sessions_remaining=remaining)


def render():
    return dict(sample_start=0, sample_end=3, consumed_samples=3, sample_rate_hz=24000, render_sample_rate_hz=48000,
        sample_domain='transmitted_source_pcm', clock_domain='browser_perf_now',
        clock_origin='page_00000000-0000-0000-0000-000000000000', mono_ms=10.125,
        ts_utc='2026-01-01T00:00:00+00:00')


def readiness(origin):
    now = dt.datetime.now(dt.timezone.utc)
    assets = {p: dict(status=200, sha256=hashlib.sha256(
        (tool.ROOT / 'sophon_live/static' / name).read_bytes()).hexdigest())
        for p, name in tool.ASSETS.items()}
    return dict(exit_status=0, ambiguous=False, result=dict(ready=True,
        ts_utc=now.isoformat(), expiry_utc=(now + dt.timedelta(minutes=10)).isoformat(),
        capability=cap(), listeners=dict(app=dict(pid=123, start_ticks='456',
            cwd='offline-fixture', exe='offline-python')),
        app_effective=dict(api_key_count=0, backoffice_enabled=False,
            effective_config=dict(mario_request_limit=0, allowed_origins=[origin], session_limit=2)),
        http=dict(app=assets)))


class FakeBrowser:
    """Replace external browser transport only; all selection, PCM and accounting are real."""
    instances = []
    failure = None
    remaining = 2

    def __init__(self, inputs, observations, deadline):
        self.inputs, self.observations = inputs, observations
        self.starts = self.closes = 0
        self.cleanup = {}
        self.instances.append(self)

    def prepare(self):
        if self.failure == 'prepare':
            raise OSError('external secret must not escape')

    def capacity(self):
        return cap(self.remaining)

    def start(self):
        if not self.inputs.claim.is_file():
            raise AssertionError('click without durable attempt claim')
        self.starts += 1
        self.observations.data['socket_attempts'] += 1
        if self.failure == 'start':
            raise OSError('external secret must not escape')
        if self.failure == 'cancel':
            raise KeyboardInterrupt
        self.observations.frame('received', json.dumps(dict(type='session.created', session=dict(id='sess_123'))))
        self.observations.frame('received', json.dumps(dict(type='session.updated', session=dict(id='sess_123', ui_mode=self.inputs.ui_mode, ui_asr_enabled=self.inputs.ui_mode=='debug'))))
        self.observations.frame('sent', json.dumps(dict(type='input_audio_buffer.append', audio='not persisted')))
        if self.failure == 'invalid':
            self.observations.frame('received', '{invalid private payload')
        if self.failure == 'busy':
            self.observations.data['transport_errors'] += 1
            return
        self.observations.frame('received', json.dumps(dict(type='conversation.item.input_audio_transcription.completed',
            item_id='item_offlineinput', transcript='offline recognized input')))
        self.observations.frame('received', json.dumps(dict(type='response.output_audio.delta',
            delta=base64.b64encode(struct.pack('<hhh', 0, -2, 1)).decode())))
        self.observations.frame('received', json.dumps(dict(type='response.output_audio_transcript.done',
            transcript='offline content never persisted')))
        self.observations.frame('received', json.dumps(dict(type='response.done', response=dict(status='completed'))))

    def snapshot(self):
        return dict(socket_attempts=1, has_session=False, running=True, context_running=True, mic_live=True,
                    ui_mode=self.inputs.ui_mode, ui_asr_enabled=self.inputs.ui_mode=='debug', ui_mode_acknowledged=True,
                    input_caption_count=1 if self.inputs.ui_mode=='debug' else 0, asr_status_hidden=self.inputs.ui_mode=='release',
                    render=render() if self.failure != 'busy' else None)

    def close(self):
        self.closes += 1
        self.cleanup = dict(session_stop_ack=True, browser_reaped=True,
                            profile_removed=True, padded_fixture_removed=True)
        if self.failure == 'cleanup':
            raise OSError('private cleanup data')


class SmokeTests(unittest.TestCase):
    def setUp(self):
        # All local fixtures stay beneath the authorized NEW private tooling evidence root.
        base = Path(os.environ['LOCALAPPDATA']) / 'Sophon/evidence/v21-p5-s1-browser-tooling-20261207-session1'
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='offline-', dir=base)
        self.addCleanup(self.temp.cleanup)
        self.local = Path(self.temp.name)
        self.env = patch.dict(os.environ, LOCALAPPDATA=str(self.local))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.evidence = self.local / 'Sophon/evidence'
        self.evidence.mkdir(parents=True)
        self.origin = 'http://127.0.0.1:12345'
        self.receipt = self.evidence / 'readiness.json'
        self.output = self.evidence / 'new-run'
        self.raw = readiness(self.origin)
        self.save_receipt()
        FakeBrowser.instances = []
        FakeBrowser.failure = None
        FakeBrowser.remaining = 2

    def save_receipt(self):
        self.receipt.write_text(json.dumps(self.raw), encoding='utf-8')

    def args(self, *extra):
        return tool.parser().parse_args(['--receipt', str(self.receipt), '--url',
            self.origin + '/index.html?route=s1_b', '--output', str(self.output), *extra])

    def inputs(self, execute=False):
        return replace(tool.load_inputs(self.args()), execute=execute)

    def get_bytes(self, url, limit, timeout_s):
        self.assertTrue(url.startswith(self.origin + '/'))
        self.assertGreater(timeout_s, 0)
        if url.endswith('/s1-capabilities'):
            return json.dumps(cap()).encode()
        return (tool.ROOT / 'sophon_live/static' / tool.asset_name(url[len(self.origin):])).read_bytes()

    def test_ui_mode_selection_and_url_conflicts(self):
        default = tool.load_inputs(self.args())
        self.assertEqual(default.ui_mode, 'debug')
        self.assertTrue(default.url.endswith('?route=s1_b&mode=debug'))
        for mode in ('debug', 'release'):
            value = tool.load_inputs(self.args('--ui-mode', mode))
            self.assertEqual(value.ui_mode, mode)
            self.assertEqual(tool.selected_url(value.url), self.origin)
            self.assertEqual(set(value.assets), {value.url[len(self.origin):], '/s1.js', '/playback.js', '/output-worklet.js'})
        for query in ('route=s1_b&mode=', 'route=s1_b&mode=other', 'route=s1_b&mode=debug&mode=release', 'route=s1_b&extra=x'):
            with self.assertRaises(tool.SmokeError):tool.selected_url(self.origin+'/index.html?'+query)
        with self.assertRaises(tool.SmokeError):
            tool.load_inputs(self.args('--ui-mode','debug','--url', self.origin+'/index.html?route=s1_b&mode=release'))
        selected = tool.load_inputs(self.args('--url', self.origin+'/index.html?mode=release&route=s1_b'))
        self.assertEqual(selected.ui_mode, 'release')
        self.assertFalse(self.output.exists())
        self.assertFalse(default.claim.exists())

    def test_ui_mode_mismatch_and_mode_switch_never_renew_claim(self):
        class WrongMode(FakeBrowser):
            def snapshot(inner):
                return dict(super().snapshot(), ui_mode='release', ui_asr_enabled=False)
        inputs = self.inputs(execute=True)
        result, code = tool.run(inputs,get_bytes=self.get_bytes,browser_factory=WrongMode)
        self.assertEqual((code,result['result']),(5,'ui_mode_mismatch'))
        self.assertTrue(inputs.claim.is_file())
        with self.assertRaises(tool.SmokeError):
            tool.load_inputs(self.args('--ui-mode','release','--output',str(self.output.parent/'new-release-output')))

    def test_dev_override_zero_capacity_is_explicit_and_warns(self):
        self.raw['result']['capability'] = cap(0)
        self.raw['result']['capability']['routes']['s1_b'] = False
        self.save_receipt()
        with self.assertRaises(tool.SmokeError):
            tool.load_inputs(self.args())
        inputs = tool.load_inputs(self.args('--dev-ignore-session-allowance'))
        with patch('sys.stderr', new_callable=io.StringIO) as stderr:
            summary, code = tool.run(inputs)
        self.assertEqual(code, 0)
        self.assertTrue(summary['dev_ignore_session_allowance'])
        self.assertIn('reported_session_allowance_zero', summary['warnings'])
        self.assertIn('zero', stderr.getvalue())
        self.assertFalse(self.output.exists())

    def test_dev_override_keeps_strict_route_schema_and_expiry(self):
        for capability in (dict(cap(0), sessions_remaining=True),
                           dict(cap(0), routes=dict(s1_b=False, s1_a=True)),
                           dict(cap(2), routes=dict(s1_b=False, s1_a=False))):
            with self.subTest(capability=capability):
                self.raw = readiness(self.origin)
                self.raw['result']['capability'] = capability
                self.save_receipt()
                with self.assertRaises(tool.SmokeError):
                    tool.load_inputs(self.args('--dev-ignore-session-allowance'))
        self.raw = readiness(self.origin)
        self.raw['result']['expiry_utc'] = '2020-01-01T00:00:00Z'
        self.save_receipt()
        with self.assertRaises(tool.SmokeError):
            tool.load_inputs(self.args('--dev-ignore-session-allowance'))

    def test_dev_override_keeps_one_claim_and_upstream_failure(self):
        self.raw['result']['capability'] = cap(0)
        self.save_receipt()
        inputs = replace(tool.load_inputs(self.args('--dev-ignore-session-allowance')), execute=True)
        FakeBrowser.remaining = 0
        FakeBrowser.failure = 'busy'
        def get_bytes(url, limit, timeout_s):
            if url.endswith('/s1-capabilities'):
                return json.dumps(cap(0)).encode()
            return self.get_bytes(url, limit, timeout_s)
        with patch('sys.stderr', new_callable=io.StringIO):
            summary, code = tool.run(inputs, get_bytes=get_bytes, browser_factory=FakeBrowser)
        self.assertEqual(code, 4)
        self.assertEqual(len(FakeBrowser.instances), 1)
        self.assertEqual(FakeBrowser.instances[0].starts, 1)
        self.assertEqual(FakeBrowser.instances[0].closes, 1)
        self.assertTrue(summary['attempt_claimed'])
        self.assertFalse(summary['human_reserve_available_after'])
        repeated = self.args('--dev-ignore-session-allowance')
        repeated.output = str(self.evidence / 'second-output')
        with self.assertRaises(tool.SmokeError) as caught:
            tool.load_inputs(repeated)
        self.assertEqual(caught.exception.code, 'receipt_attempt_already_claimed')

    def test_dev_override_does_not_bypass_upstream_http_rejection(self):
        inputs = replace(tool.load_inputs(self.args('--dev-ignore-session-allowance')), execute=True)
        def rejected(*args):
            raise tool.SmokeError('http_busy_or_unavailable', 3)
        summary, code = tool.run(inputs, get_bytes=rejected, browser_factory=FakeBrowser)
        self.assertEqual(code, 3)
        self.assertEqual(summary['result'], 'http_busy_or_unavailable')
        self.assertFalse(summary['attempt_claimed'])
        self.assertFalse(FakeBrowser.instances)

    def test_cli_dev_override_warning_keeps_stdout_machine_readable(self):
        self.raw['result']['capability'] = cap(0)
        self.raw['result']['capability']['routes']['s1_b'] = False
        self.save_receipt()
        command = [sys.executable, '-B', '-m', 'live.s1_browser_smoke',
                   '--receipt', str(self.receipt), '--url', self.origin + '/index.html?route=s1_b',
                   '--output', str(self.output), '--dev-ignore-session-allowance']
        result = subprocess.run(command, cwd=tool.ROOT.parent, capture_output=True, text=True,
                                check=False, timeout=15, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['warnings'], ['reported_session_allowance_zero'])
        self.assertIn('zero', result.stderr)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.evidence / 's1-browser-smoke-state').exists())

    def test_dev_override_does_not_relax_security_or_source_pins(self):
        for edit in (lambda r: r['app_effective'].update(api_key_count=1),
                     lambda r: r['app_effective'].update(backoffice_enabled=True),
                     lambda r: r['app_effective']['effective_config'].update(mario_request_limit=1),
                     lambda r: r['app_effective']['effective_config'].update(allowed_origins=[]),
                     lambda r: r['http']['app']['/s1.js'].update(sha256='0' * 64)):
            self.raw = readiness(self.origin)
            edit(self.raw['result'])
            self.save_receipt()
            with self.assertRaises(tool.SmokeError):
                tool.load_inputs(self.args('--dev-ignore-session-allowance'))

    def test_dev_override_allows_a_single_slot_config_without_changing_it(self):
        self.raw['result']['app_effective']['effective_config']['session_limit'] = 1
        self.save_receipt()
        with self.assertRaises(tool.SmokeError): tool.load_inputs(self.args())
        inputs = tool.load_inputs(self.args('--dev-ignore-session-allowance'))
        self.assertTrue(inputs.dev_ignore_session_allowance)
        self.assertEqual(json.loads(self.receipt.read_text(encoding="utf-8"))['result']['app_effective']['effective_config']['session_limit'], 1)

    def test_fixture_real_parser_pin_and_padding(self):
        audio = tool.load_fixture()
        self.assertEqual(audio.info['sha256'], tool.replay.TEST_TLS_SHA256)
        raw = tool.padded_wav(audio)
        with wave.open(io.BytesIO(raw)) as source:
            self.assertEqual((source.getnchannels(), source.getsampwidth(), source.getframerate()), (1, 2, 24000))
            pcm = source.readframes(source.getnframes())
        self.assertEqual(pcm[:96000], b'\0' * 96000)
        self.assertEqual(pcm[576000:-960000], audio.pcm)
        self.assertEqual(pcm[-144000:], b'\0' * 144000)

    def test_dry_run_no_network_browser_or_output(self):
        def forbidden(*args):
            raise AssertionError('dry-run external action')
        summary, code = tool.run(self.inputs(), get_bytes=forbidden, browser_factory=forbidden)
        self.assertEqual(code, 0)
        self.assertEqual(summary['result'], 'dry_run_validated_no_network')
        self.assertFalse(self.output.exists())
        self.assertFalse((self.evidence / 's1-browser-smoke-state').exists())

    def test_url_rejections(self):
        for url in ('https://localhost:12345/index.html?route=s1_b',
                    'http://localhost/index.html?route=s1_b',
                    'http://127.0.0.2:12345/index.html?route=s1_b',
                    self.origin + '/index.html?route=s1_a',
                    self.origin + '/index.html?route=s1_b&x=1',
                    self.origin + '/index.html?route=s1_b#x',
                    'http://x@localhost:12345/index.html?route=s1_b'):
            with self.subTest(url=url), self.assertRaises(tool.SmokeError):
                tool.selected_url(url)
        self.assertEqual(tool.selected_url(self.origin + '/index.html?route=s1_b'), self.origin)

    def test_receipt_expiry_selection_route_and_source_rejected_before_writes(self):
        edits = [lambda r: r.update(ready=False),
                 lambda r: r.update(expiry_utc='2020-01-01T00:00:00Z'),
                 lambda r: r['app_effective'].update(api_key_count=1),
                 lambda r: r['app_effective'].update(backoffice_enabled=True),
                 lambda r: r['app_effective']['effective_config'].update(mario_request_limit=1),
                 lambda r: r['app_effective']['effective_config'].update(allowed_origins=[]),
                 lambda r: r.update(capability=cap(1)),
                 lambda r: r['capability']['routes'].update(s1_a=True),
                 lambda r: r['http']['app']['/s1.js'].update(sha256='0' * 64)]
        for edit in edits:
            with self.subTest(edit=edit):
                self.raw = readiness(self.origin)
                edit(self.raw['result'])
                self.save_receipt()
                with self.assertRaises(tool.SmokeError):
                    self.inputs()
                self.assertFalse(self.output.exists())

    def test_invalid_budgets_and_existing_output(self):
        for extra in (['--timeout-s', '61'], ['--timeout-s', 'nan'],
                      ['--observe-s', '36'], ['--timeout-s', '30']):
            with self.subTest(extra=extra), self.assertRaises(tool.SmokeError):
                tool.load_inputs(self.args(*extra))
        self.output.mkdir()
        sentinel = self.output / 'keep'
        sentinel.write_bytes(b'unchanged')
        with self.assertRaises(tool.SmokeError):
            self.inputs()
        self.assertEqual(sentinel.read_bytes(), b'unchanged')

    def test_real_execute_gate_checks_chrome_without_starting_it(self):
        # This only validates an installed executable; run() is not invoked.
        inputs = tool.load_inputs(self.args('--execute'))
        self.assertTrue(inputs.execute)
        self.assertEqual(inputs.browser.name.lower(), 'chrome.exe')
        self.assertFalse(self.output.exists())

    def test_live_capacity_refuses_before_browser_claim_and_output(self):
        inputs = self.inputs(True)
        for remaining in (0, 1, True):
            with self.subTest(remaining=remaining):
                result, code = tool.run(inputs, get_bytes=lambda *a: json.dumps(cap(remaining)).encode(),
                                        browser_factory=FakeBrowser)
                self.assertEqual(code, 3)
                self.assertEqual(result['result'], 'capacity_or_route_refused')
                self.assertFalse(inputs.claim.exists())
                self.assertFalse(self.output.exists())
        self.assertEqual(FakeBrowser.instances, [])

    def test_success_claims_before_one_click_and_cleans(self):
        inputs = self.inputs(True)
        result, code = tool.run(inputs, get_bytes=self.get_bytes, browser_factory=FakeBrowser)
        self.assertEqual(code, 0)
        self.assertTrue(result['attempt_claimed'])
        self.assertEqual(result['semantics'], 'unverified')
        browser = FakeBrowser.instances[0]
        self.assertEqual((browser.starts, browser.closes), (1, 1))
        self.assertTrue(inputs.claim.is_file())
        self.assertEqual(json.loads((self.output / 'summary.json').read_text(encoding="utf-8")), result)
        report = json.dumps(result)
        for private in ('offline content', 'not persisted', self.origin, 'offline-python'):
            self.assertNotIn(private, report)
        again, code = tool.run(replace(inputs, output=self.evidence / 'another'),
                               get_bytes=lambda *a: self.fail('claimed receipt must not connect'),
                               browser_factory=FakeBrowser)
        self.assertEqual(code, 3)
        self.assertEqual(again['result'], 'receipt_attempt_already_claimed')
        self.assertEqual(len(FakeBrowser.instances), 1)

    def test_refreshed_or_copied_receipt_cannot_renew_app_attempt(self):
        inputs = self.inputs(True)
        tool.run(inputs, get_bytes=self.get_bytes, browser_factory=FakeBrowser)
        self.raw['result']['expiry_utc'] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=20)).isoformat()
        self.save_receipt()
        self.output = self.evidence / 'another'
        with self.assertRaisesRegex(tool.SmokeError, 'receipt_attempt_already_claimed'):
            self.inputs()

    def test_failure_cancel_cleanup_at_most_one_attempt(self):
        for failure, expected in (('prepare', 4), ('start', 4), ('cancel', 130),
                                  ('invalid', 4), ('busy', 4), ('cleanup', 4)):
            with self.subTest(failure=failure):
                # Unique simulated process identity, not resetting a real/session claim.
                self.raw['result']['listeners']['app']['pid'] += 1
                self.save_receipt()
                self.output = self.evidence / failure
                inputs = self.inputs(True)
                FakeBrowser.failure = failure
                result, code = tool.run(inputs, get_bytes=self.get_bytes, browser_factory=FakeBrowser)
                self.assertEqual(code, expected)
                browser = FakeBrowser.instances[-1]
                self.assertLessEqual(browser.starts, 1)
                self.assertEqual(browser.closes, 1)
                self.assertTrue(inputs.claim.exists())
                self.assertNotIn('private', json.dumps(result))
                self.assertNotIn('secret', json.dumps(result))

    def test_browser_capacity_race_never_clicks(self):
        FakeBrowser.remaining = 1
        result, code = tool.run(self.inputs(True), get_bytes=self.get_bytes, browser_factory=FakeBrowser)
        self.assertEqual(code, 3)
        self.assertTrue(result['attempt_claimed'])
        self.assertEqual((FakeBrowser.instances[0].starts, FakeBrowser.instances[0].closes), (0, 1))

    def test_served_source_mismatch_never_claims(self):
        inputs = self.inputs(True)
        def wrong(url, *rest):
            return self.get_bytes(url, *rest) if url.endswith('s1-capabilities') else b'wrong'
        result, code = tool.run(inputs, get_bytes=wrong, browser_factory=FakeBrowser)
        self.assertEqual((result['result'], code), ('served_source_hash_mismatch', 3))
        self.assertFalse(inputs.claim.exists())
        self.assertFalse(self.output.exists())

    def test_pcm_zero_nonzero_invalid_and_no_false_reply_pass(self):
        self.assertEqual(tool.pcm_summary(base64.b64encode(b'\0' * 15360).decode()), (7680, 0, 0))
        self.assertEqual(tool.pcm_summary(base64.b64encode(struct.pack('<hhh', -32768, 0, 4)).decode()), (3, 2, 32768))
        for bad in ('?', 'AA==', None):
            with self.assertRaises(tool.SmokeError):
                tool.pcm_summary(bad)
        observations = tool.Observations()
        observations.frame('received', json.dumps(dict(type='response.done', response=dict(status='completed'))))
        self.assertEqual(tool.classify(observations.data, tool.render_summary(render()))[1], 5)
        observations.frame('received', json.dumps(dict(type='response.output_audio.delta', delta='AQACAA==')))
        self.assertEqual(tool.classify(observations.data, tool.render_summary(render()))[0],
                         'render_observed_reply_unqualified')

    def test_unsolicited_reply_cannot_replace_recognized_input(self):
        observations = tool.Observations()
        observations.frame('received', json.dumps(dict(type='response.output_audio.delta', delta='AQACAA==')))
        observations.frame('received', json.dumps(dict(type='response.output_audio_transcript.done', transcript='fixture reply')))
        observations.frame('received', json.dumps(dict(type='response.done', response=dict(status='completed'))))
        local = tool.render_summary(render())
        self.assertEqual(tool.classify(observations.data, local), ('input_transcription_unconfirmed', 5))
        observations.frame('received', json.dumps(dict(type='conversation.item.input_audio_transcription.completed', transcript='')))
        self.assertEqual(tool.classify(observations.data, local)[1], 5)
        observations.frame('received', json.dumps(dict(type='conversation.item.input_audio_transcription.completed', transcript='fixture input')))
        self.assertEqual(tool.classify(observations.data, local), ('transport_nonzero_pcm_local_render_observed', 0))

    def test_render_integer_domain_and_safe_reduction(self):
        self.assertEqual(tool.render_summary(render())['consumed_samples'], 3)
        for edits in (dict(consumed_samples=4), dict(sample_start=.5), dict(sample_rate_hz=48000),
                      dict(clock_domain='backend_monotonic'), dict(mono_ms=float('nan'))):
            with self.subTest(edits=edits), self.assertRaises(tool.SmokeError):
                tool.render_summary(dict(render(), **edits))
        data = dict(render(), transcript='never retained', generation_id='never retained')
        self.assertNotIn('never retained', json.dumps(tool.render_summary(data)))

    def test_duplicate_json_and_wire_payloads_never_persist(self):
        for raw in ('{"a":1,"a":2}', '{"a":NaN}'):
            with self.assertRaises(tool.SmokeError):
                tool.parse_json(raw)
        observations = tool.Observations()
        observations.frame('received', json.dumps(dict(type='response.output_item.added',
            item=dict(id='item_assistant123', text='secret transcript'))))
        observations.frame('received', json.dumps(dict(type='error',
            error=dict(code='private server error', message='secret transcript'))))
        self.assertIn({'item_id': 'item_assistant123'}, observations.data['ids'])
        self.assertNotIn('input_item_id', json.dumps(observations.data))
        self.assertNotIn('secret transcript', json.dumps(observations.data))
        self.assertNotIn('private server error', json.dumps(observations.data))
        observations.frames = tool.MAX_FRAMES
        with self.assertRaisesRegex(tool.SmokeError, 'wire_event_budget_exhausted'):
            observations.frame('received', '{}')

    def test_network_policy_uses_real_event_logic_and_sends_block(self):
        # Only replace the external socket _send boundary; run the real policy.
        page = object.__new__(tool.PageTools)
        page.origin = self.origin
        page.expected_ws = 'ws' + self.origin[4:] + '/v1/realtime?route=s1_b'
        page.allowed = {self.origin + '/' + n for n in ('s1.js', 'playback.js', 'output-worklet.js', 's1-capabilities')}
        page.observations = tool.Observations()
        page.serial, page.session = 0, 'test-local-debug-session'
        messages = []
        page._send = messages.append
        for url in (*page.allowed, 'blob:' + self.origin + '/00000000-0000-0000-0000-000000000000'):
            page._event(dict(method='Fetch.requestPaused', params=dict(requestId='local',
                request=dict(url=url, method='GET'))))
            self.assertEqual(messages[-1]['method'], 'Fetch.continueRequest')
        with self.assertRaisesRegex(tool.SmokeError, 'unexpected_network_blocked'):
            page._event(dict(method='Fetch.requestPaused', params=dict(requestId='local',
                request=dict(url='https://invalid.example/denied', method='GET'))))
        self.assertEqual(messages[-1]['method'], 'Fetch.failRequest')
        page._event(dict(method='Network.webSocketHandshakeResponseReceived',
                         params=dict(response=dict(status=429, statusText='private ignored'))))
        self.assertEqual(page.observations.data['handshake_status'], 429)
        self.assertEqual(page.observations.data['transport_errors'], 1)
        page._event(dict(method='Network.webSocketCreated', params=dict(url=page.expected_ws)))
        with self.assertRaisesRegex(tool.SmokeError, 'unexpected_socket'):
            page._event(dict(method='Network.webSocketCreated', params=dict(url=page.expected_ws)))

    def test_real_browser_cleanup_removes_only_owned_files_with_fake_process(self):
        inputs = self.inputs()
        inputs.output.mkdir()
        browser = tool.Browser(inputs, tool.Observations(), 0)
        browser.profile.mkdir()
        (browser.profile / 'owned').write_bytes(b'offline')
        browser.wav.write_bytes(tool.padded_wav(inputs.audio))
        sentinel = inputs.output / 'summary-sentinel'
        sentinel.write_bytes(b'keep')
        class Process:
            def poll(self): return 0
            def wait(self, timeout): return 0
        browser.process = Process()
        browser.close()
        self.assertFalse(browser.profile.exists())
        self.assertFalse(browser.wav.exists())
        self.assertEqual(sentinel.read_bytes(), b'keep')
        self.assertTrue(browser.cleanup['browser_reaped'])

    def test_real_cleanup_runs_after_stop_transport_failure(self):
        inputs = self.inputs()
        inputs.output.mkdir()
        browser = tool.Browser(inputs, tool.Observations(), 0)
        browser.profile.mkdir()
        browser.wav.write_bytes(b'offline')
        class Transport:
            closed = False
            def evaluate(self, value): raise OSError('private transport error')
            def close(self): self.closed = True
        browser.tools = Transport()
        with self.assertRaisesRegex(tool.SmokeError, 'browser_stop_or_watchdog_failure'):
            browser.close()
        self.assertTrue(browser.tools.closed)
        self.assertFalse(browser.profile.exists())
        self.assertFalse(browser.wav.exists())

    def test_path_traversal_and_link_escape(self):
        args = self.args()
        args.output = str(self.evidence / '..' / '..' / 'escape')
        with self.assertRaises(tool.SmokeError):
            tool.load_inputs(args)
        # Junction creation does not require Windows symlink privilege.
        junction = self.evidence / 'linked'
        subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(junction), str(self.local)],
                       check=True, capture_output=True, timeout=5)
        try:
            with self.assertRaisesRegex(tool.SmokeError, 'linked_path_refused'):
                tool.checked_path(junction / 'outside', exists=False)
            inputs = self.inputs()
            inputs.output.mkdir()
            browser = tool.Browser(inputs, tool.Observations(), 0)
            subprocess.run(['cmd.exe', '/c', 'mklink', '/J', str(browser.profile), str(self.local)],
                           check=True, capture_output=True, timeout=5)
            try:
                with self.assertRaises(tool.SmokeError):
                    browser.close()
                self.assertTrue(self.receipt.exists())
            finally:
                browser.profile.rmdir()
        finally:
            junction.rmdir()

    def test_browser_launch_flags_and_cleanup_when_launch_fails(self):
        inputs = self.inputs()
        inputs.output.mkdir()
        browser = tool.Browser(replace(inputs, browser=Path('chrome.exe')), tool.Observations(), 0)
        with patch.object(tool.subprocess, 'Popen', side_effect=OSError('launch failed')) as launch:
            with self.assertRaises(OSError):
                browser.prepare()
        command = launch.call_args.args[0]
        self.assertIn('--mute-audio', command)
        self.assertIn('--use-fake-ui-for-media-stream', command)
        self.assertIn('--use-fake-device-for-media-stream', command)
        self.assertTrue(any(x.endswith('%noloop') for x in command))
        self.assertEqual(launch.call_args.kwargs['cwd'], inputs.output)
        browser.close()
        self.assertFalse(browser.wav.exists())

    def test_kill_targets_only_owned_process_tree(self):
        browser = tool.Browser(self.inputs(), tool.Observations(), 0)
        class Process:
            pid = 987654
            def poll(self): return None
            def wait(self, timeout): return 0
        browser.process = Process()
        with patch.object(tool.subprocess, 'run') as run:
            browser.kill()
        self.assertEqual(run.call_args.args[0], ['taskkill', '/PID', '987654', '/T', '/F'])
        self.assertTrue(run.call_args.kwargs['check'])
        self.assertLessEqual(run.call_args.kwargs['timeout'], 5)

    def test_real_http_transport_local_fixture_only(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(429 if self.path == '/busy' else 302 if self.path == '/redirect' else 200)
                self.end_headers()
                self.wfile.write(b'{}' if self.path != '/oversize' else b'x' * 32)
            def log_message(self, *args): pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        try:
            self.assertEqual(tool.request_bytes(origin + '/ok', 16, 2), b'{}')
            for path in ('/busy', '/redirect', '/oversize'):
                with self.assertRaises(tool.SmokeError):
                    tool.request_bytes(origin + path, 16, 2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_cli_machine_stdout_dry_run_and_safe_rejection(self):
        command = [sys.executable, '-B', '-m', 'live.s1_browser_smoke', '--receipt', str(self.receipt),
                   '--url', self.origin + '/index.html?route=s1_b', '--output', str(self.output)]
        for extra, expected in (([], 0), (['--execute', '--timeout-s', '61'], 2),
                                (['--unrecognized', 'private-argument'], 2), (['--exec'], 2)):
            result = subprocess.run(command + extra, cwd=tool.ROOT.parent, check=False,
                                    capture_output=True, text=True, timeout=15, encoding="utf-8")
            self.assertEqual(result.returncode, expected)
            data = json.loads(result.stdout)
            self.assertFalse(data['attempt_claimed'])
            self.assertEqual(len(result.stdout.splitlines()), 1)
            self.assertEqual(bool(result.stderr), bool(expected))
            self.assertNotIn('private-argument', result.stdout + result.stderr)
            self.assertFalse(self.output.exists())
        result = subprocess.run([sys.executable, '-B', '-m', 'live.s1_browser_smoke', '--help'],
            cwd=tool.ROOT.parent, check=False, capture_output=True, text=True, timeout=15, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertIn('--execute', result.stdout)
        self.assertEqual(result.stderr, '')

    def test_concurrent_invocations_claim_only_once(self):
        inputs = self.inputs(True)
        barrier = threading.Barrier(2)
        def transport(url, *rest):
            value = self.get_bytes(url, *rest)
            if url.endswith('/output-worklet.js'):
                barrier.wait(timeout=5)
            return value
        results = []
        def execute():
            results.append(tool.run(inputs, get_bytes=transport, browser_factory=FakeBrowser))
        threads = [threading.Thread(target=execute) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(timeout=10)
        self.assertEqual(sorted(code for _, code in results), [0, 3])
        self.assertEqual(len(FakeBrowser.instances), 1)
        self.assertEqual(FakeBrowser.instances[0].starts, 1)

    def test_actual_watchdog_callback_reaps_fake_owned_process(self):
        inputs = self.inputs()
        inputs.output.mkdir()
        browser = tool.Browser(replace(inputs, browser=Path('chrome.exe')),
                               tool.Observations(), tool.time.monotonic() + .05)
        class Process:
            pid = 987654
            stopped = False
            def poll(self): return 1 if self.stopped else None
            def wait(self, timeout): return 1
        process = Process()
        killed = threading.Event()
        def kill(*args, **kwargs):
            process.stopped = True
            killed.set()
        with patch.object(tool.subprocess, 'Popen', return_value=process), patch.object(
                tool.subprocess, 'run', side_effect=kill) as taskkill:
            with self.assertRaises(tool.SmokeError):
                browser.prepare()
            self.assertTrue(killed.wait(timeout=2))
            with self.assertRaises(tool.SmokeError):
                browser.close()
        self.assertTrue(browser.expired)
        self.assertTrue(process.stopped)
        self.assertEqual(taskkill.call_count, 1)
        self.assertFalse(browser.wav.exists())

    @unittest.skipUnless(os.environ.get('S1_BROWSER_OFFLINE_CHROME') == '1',
                         'optional isolated Chrome fixture; no live/native service')
    def test_offline_actual_chrome_with_fixture_websocket_only(self):
        self.assert_offline_chrome(False)

    @unittest.skipUnless(os.environ.get('S1_BROWSER_OFFLINE_CHROME') == '1',
                         'optional isolated Chrome fixture; no live/native service')
    def test_offline_actual_chrome_dev_override_with_zero_capacity(self):
        self.assert_offline_chrome(True)

    def assert_offline_chrome(self, dev_override):
        # Bind a NEW ephemeral local fixture. Never use a receipt/URL from the live session.
        import socket
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                if self.path == '/v1/realtime?route=s1_b':
                    return self.websocket()
                if self.path == '/s1-capabilities':
                    value = cap(0) if dev_override else cap()
                    if dev_override:
                        value['routes']['s1_b'] = False
                    body = json.dumps(value).encode()
                    content_type = 'application/json'
                elif tool.asset_name(self.path):
                    body = (tool.ROOT / 'sophon_live/static' / tool.asset_name(self.path)).read_bytes()
                    content_type = 'text/html' if self.path.startswith('/index') else 'text/javascript'
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def send_event(self, value):
                body = json.dumps(value).encode()
                header = bytes((0x81, len(body))) if len(body) < 126 else b'\x81\x7e' + struct.pack('!H', len(body))
                self.wfile.write(header + body)
                self.wfile.flush()

            def websocket(self):
                key = self.headers['Sec-WebSocket-Key']
                accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
                self.send_response(101)
                self.send_header('Upgrade', 'websocket')
                self.send_header('Connection', 'Upgrade')
                self.send_header('Sec-WebSocket-Accept', accept)
                self.end_headers()
                self.connection.settimeout(8)
                frames = 0
                try:
                    while frames < 500:
                        header = self.rfile.read(2)
                        if len(header) != 2 or header[0] & 15 == 8:
                            break
                        size = header[1] & 127
                        if size == 126:
                            size = struct.unpack('!H', self.rfile.read(2))[0]
                        elif size == 127:
                            size = struct.unpack('!Q', self.rfile.read(8))[0]
                        if size > tool.MAX_FRAME_BYTES or not header[1] & 128:
                            break
                        mask = self.rfile.read(4)
                        raw = self.rfile.read(size)
                        if len(raw) != size:
                            break
                        event = json.loads(bytes(v ^ mask[i % 4] for i, v in enumerate(raw)))
                        frames += 1
                        if event.get('type') == 'session.update':
                            self.send_event(dict(type='session.created', session=dict(id='sess_offlinefixture')))
                            self.send_event(dict(type='session.updated', session=dict(id='sess_offlinefixture', ui_mode=event['session']['ui_mode'], ui_asr_enabled=event['session']['ui_mode']=='debug')))
                        if event.get('type') == 'input_audio_buffer.append' and frames == 12:
                            self.send_event(dict(type='conversation.item.input_audio_transcription.completed',
                                                 item_id='item_offlineinput', transcript='offline fixture'))
                            self.send_event(dict(type='response.output_audio.delta', response_id='resp_offlinefixture',
                                item_id='item_offlineassistant', delta=base64.b64encode(struct.pack('<hh', 1000, -1000) * 1200).decode()))
                            self.send_event(dict(type='response.output_audio.done', response_id='resp_offlinefixture',
                                                 item_id='item_offlineassistant'))
                            self.send_event(dict(type='response.output_audio_transcript.done', transcript='offline fixture'))
                            self.send_event(dict(type='response.done', response=dict(id='resp_offlinefixture', status='completed')))
                except (OSError, ValueError, struct.error):
                    pass  # Fixture peer shutdown only; no payload diagnostics.
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.origin = f'http://127.0.0.1:{server.server_port}'
        self.raw = readiness(self.origin)
        self.save_receipt()
        try:
            extra = ['--dev-ignore-session-allowance'] if dev_override else []
            inputs = tool.load_inputs(self.args('--execute', '--observe-s', '5', '--timeout-s', '30', *extra))
            diagnostic = {}
            class ObservedBrowser(tool.Browser):
                def prepare(self):
                    try:
                        return super().prepare()
                    except Exception as error:
                        diagnostic['prepare_error_class'] = type(error).__name__
                        diagnostic['prepare_frames'] = []
                        tb = error.__traceback__
                        while tb:
                            diagnostic['prepare_frames'].append(dict(file=Path(tb.tb_frame.f_code.co_filename).name,
                                line=tb.tb_lineno, function=tb.tb_frame.f_code.co_name))
                            tb = tb.tb_next
                        raise
                def close(self):
                    try:
                        return super().close()
                    except Exception as error:
                        diagnostic['close_error_class'] = type(error).__name__
                        diagnostic['close_error_code'] = getattr(error, 'returncode', None)
                        if self.process is not None:
                            diagnostic['owned_browser_pid'] = self.process.pid
                        raise
            result, code = tool.run(inputs, browser_factory=ObservedBrowser)
            if diagnostic:
                tool.write_new_json(self.local.parent / ('offline-chrome-boundary-' + tool.uuid.uuid4().hex + '.json'), diagnostic)
            tool.write_new_json(self.local.parent / ('offline-chrome-diagnostic-' + tool.uuid.uuid4().hex + '.json'),
                                dict(result, qualification='isolated_fixture_only_not_native'))
            self.assertEqual(code, 0, result['result'])
            self.assertEqual(result['socket_attempts_observed'], 1)
            self.assertGreater(result['render']['consumed_samples'], 0)
            self.assertTrue(result['capture_context_observed'])
            self.assertTrue(all(result['cleanup'][k] for k in ('session_stop_ack', 'browser_reaped', 'profile_removed', 'padded_fixture_removed')))
            self.assertEqual(result['cleanup']['browser_exit_code'], 0)
            self.assertEqual(result['native_acceptance'], 'unverified')
            self.assertNotIn('offline fixture', json.dumps(result))
            tool.write_new_json(self.local.parent / ('offline-chrome-' + tool.uuid.uuid4().hex + '.json'),
                                dict(result, qualification='isolated_fixture_only_not_native'))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
