"""Original Tag warmup ASTs with inert HTTP/WS resources; never import models."""
import ast
import asyncio
import base64
import io
import json
import logging
import os
import time
from unittest.mock import Mock, patch
import unittest
import urllib.error

import numpy as np

from test_logging_boundaries import original_classes
from test_logging_contract import ROOT, load_helper

SOURCE = 'tag/plugin/sophon_realtime/duplex.py'
LU = load_helper(ROOT / 'tag/plugin/sophon_realtime/logging_utils.py')
SECRET = 'PRIVATE_SENTINEL https://private.invalid/?hidden=1'


class Response(io.BytesIO):
    status = 200

    def __init__(self, body=None, error=None):
        super().__init__(json.dumps(body or {'data': [{'id': 'fixture-model'}]}).encode())
        self.error = error

    def read(self, *args):
        if self.error:
            raise self.error
        return super().read(*args)


class WarmupCase(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        self.log = logging.getLogger(self.id())
        self.log.handlers = [logging.StreamHandler(self.stream)]
        self.log.propagate = False
        self.log.setLevel(logging.INFO)
        names = {'_warm_turn_check', '_warm_realtime', 'turn_prob_http',
                 '_warmup_event', '_warmup_id', '_warmup_http_json'}
        # RED runs original entry points even before new helpers exist.
        present = {n.name for n in ast.parse((ROOT / SOURCE).read_text(encoding='utf-8')).body
                   if isinstance(n, ast.FunctionDef)}
        self.ns = original_classes(SOURCE, names & present, dict(
            asyncio=asyncio, base64=base64, json=json, np=np, os=os, time=time,
            logger=self.log, emit=LU.emit, SR=16, _MODEL_ID='fixture-model',
            _WARM_CLOCK_ORIGIN='fixture-process', __file__=str(ROOT / SOURCE),
            LET=['A', 'B', 'C', 'D'], turn_question=lambda *_: ('fixture question', [0, 1, 2, 3]),
            _self_url=lambda: 'http://fixture.invalid'))
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)

    def rows(self, event=None):
        rows = [json.loads(line) for line in self.stream.getvalue().splitlines()]
        return [row for row in rows if event is None or row['event'] == event]

    def terminal(self):
        return [r for r in self.rows('warmup_ready') if r['phase'] == 'terminal']

    def run_warm(self, checks=None, realtime=None):
        check = checks or Mock(return_value=(1., 0.))
        rt = realtime or Mock(return_value=True)
        original_effect = rt.side_effect
        outcomes = iter(original_effect) if isinstance(original_effect, list) or (original_effect is not None and not isinstance(original_effect, BaseException) and not callable(original_effect)) else None
        def attempt(*, step=0, evidence=None):
            if isinstance(original_effect, BaseException): raise original_effect
            ok = next(outcomes) if outcomes is not None else rt.return_value
            if ok and evidence is not None:
                evidence.update(response_id='response-fixture', response_status='completed',
                                strict_status=True, audio_chunks=1, audio_bytes=2)
            return ok
        rt.side_effect = attempt
        self.ns.update(turn_prob_http=check, _warm_realtime=rt)
        with patch('urllib.request.urlopen', return_value=Response()):
            self.ns['_warm_turn_check']()
        return check, rt

    def assert_timed(self, rows):
        for row in rows:
            self.assertIn('ts_utc', row)
            self.assertIn('mono_ms', row)
            self.assertEqual(row['clock_domain'], 'backend_monotonic')
            self.assertEqual(row['clock_origin'], f'process-{os.getpid()}-fixture-process')
            self.assertFalse(row['trace_complete'])
            for key in ('session_id', 'turn_id', 'generation_id', 'delivery_id', 'native_request'):
                self.assertEqual(row[key], 'unbound')
            self.assertNotIn('metadata_omitted', row)
            self.assertNotIn('elapsed_ms', row)
            self.assertLessEqual(len(json.dumps(row).encode()), 4000)
            for key, value in row.items():
                if key.endswith('_ms'):
                    self.assertEqual(value, round(value, 3))


class WarmupFlowTests(WarmupCase):
    def test_all_three_checks_then_qualified_realtime_final_ready(self):
        checks, rt = self.run_warm()
        self.assertEqual(checks.call_count, 3)
        self.assertEqual(rt.call_count, 1)
        self.assertEqual([r['step'] for r in self.rows('warmup_turn_check') if r['phase'] == 'terminal'], [0, 1, 2])
        self.assertEqual(self.terminal()[0]['outcome'], 'completed')
        self.assertEqual(self.terminal()[0]['completed_checks'], 3)
        final = self.terminal()[0]
        self.assertEqual([final[k] for k in ('initial_attempts', 'initial_completed', 'realtime_attempts', 'realtime_completed')], [3, 3, 1, 1])
        response = [r for r in self.rows('warmup_realtime') if r['phase'] == 'terminal'][0]
        self.assertEqual((response['response_status'], response['strict_status'], response['audio_chunks'], response['audio_bytes']), ('completed', True, 1, 2))
        self.assertEqual(self.rows('warmup_turn_check')[0]['planned_request'], checks.call_args_list[0].kwargs['planned_request'])
        self.assertEqual(self.rows('warmup_turn_check')[0]['planned_request_id'], checks.call_args_list[0].kwargs['planned_request'])
        self.assert_timed(self.rows())

    def test_each_initial_failure_stops_before_later_checks_and_realtime(self):
        for failed_step in range(3):
            with self.subTest(failed_step=failed_step):
                self.stream.seek(0); self.stream.truncate()
                checks = Mock(side_effect=[(1., 0.)] * failed_step + [TimeoutError(SECRET)])
                checks, rt = self.run_warm(checks)
                self.assertEqual(checks.call_count, failed_step + 1)
                self.assertEqual(rt.call_count, 0)
                self.assertEqual(len(self.terminal()), 1)
                self.assertEqual(self.terminal()[0]['outcome'], 'failed')
                self.assertEqual(self.terminal()[0]['completed_checks'], failed_step)
                self.assertNotIn(SECRET, self.stream.getvalue())

    def test_opt_in_sixty_only_at_warmup_call(self):
        with patch.dict(os.environ, {'SOPHON_WARMUP_HTTP_TIMEOUT_S': '60'}):
            check, _ = self.run_warm()
        self.assertTrue(all(c.kwargs['timeout_s'] == 60 for c in check.call_args_list))
        self.assertEqual(self.rows('warmup_turn_check')[0]['http_timeout_ms'], 60000.)

    def test_default_warmup_budget_remains_ten(self):
        check, _ = self.run_warm()
        self.assertTrue(all(c.kwargs['timeout_s'] == 10 for c in check.call_args_list))

    def test_invalid_budget_fails_before_any_http_request(self):
        for value in ('0', '-1', 'nan', 'inf', '61', '', SECRET):
            with self.subTest(value=value):
                self.stream.seek(0); self.stream.truncate()
                self.ns.update(turn_prob_http=Mock(return_value=(1., 0.)), _warm_realtime=Mock(return_value=True))
                with patch.dict(os.environ, {'SOPHON_WARMUP_HTTP_TIMEOUT_S': value}), patch('urllib.request.urlopen', return_value=Response()) as url:
                    self.ns['_warm_turn_check']()
                self.assertFalse(url.called)
                self.assertEqual(self.terminal()[0]['outcome'], 'failed')
                self.assertNotIn(SECRET, self.stream.getvalue())

    def test_normal_unavailability_uses_only_remaining_attempt(self):
        _, rt = self.run_warm(realtime=Mock(side_effect=[False, True]))
        self.assertEqual(rt.call_count, 2)
        self.assertEqual([r['outcome'] for r in self.rows('warmup_realtime') if r['phase'] == 'terminal'], ['unavailable', 'completed'])
        self.assertEqual(self.terminal()[0]['outcome'], 'completed')

    def test_two_unavailable_results_never_ready(self):
        _, rt = self.run_warm(realtime=Mock(return_value=False))
        self.assertEqual(rt.call_count, 2)
        self.assertEqual(self.terminal()[0]['outcome'], 'failed')

    def test_unexpected_realtime_exception_is_fatal_without_retry(self):
        _, rt = self.run_warm(realtime=Mock(side_effect=RuntimeError(SECRET)))
        self.assertEqual(rt.call_count, 1)
        self.assertEqual(self.terminal()[0]['outcome'], 'failed')
        self.assertNotIn(SECRET, self.stream.getvalue())

    def test_models_poll_exhaustion_has_failed_final_summary(self):
        with patch('urllib.request.urlopen', side_effect=urllib.error.URLError(SECRET)), patch.object(time, 'sleep'):
            self.ns['_warm_turn_check']()
        self.assertEqual(self.terminal()[0]['outcome'], 'failed')

    def test_raw_ns_duration_not_rounded_timestamp_subtraction(self):
        self.assertIn('_warmup_event', self.ns)
        with patch.object(time, 'monotonic_ns', return_value=1_001_100):
            self.ns['_warmup_event']('warmup_ready', 'terminal', 'failed',
                                     started_ns=1_000_600, duration_field='warmup_ready_ms')
        row, = self.rows()
        self.assertEqual(row['warmup_ready_ms'], 0.001)
        self.assertEqual(row['mono_ms'], 1.001)
        self.assert_timed([row])


class WarmupHTTPTests(WarmupCase):
    def reply(self):
        return Response({'id': 'chatcmpl-fixture', 'choices': [{'logprobs': {'content': [{'top_logprobs': [
            {'token': 'A', 'logprob': 0.}, {'token': 'C', 'logprob': -1.}]}]}}]})

    def test_three_positional_live_default_and_body_unchanged(self):
        calls = []
        def open_request(req, *, timeout):
            calls.append((json.loads(req.data), timeout))
            return self.reply()
        with patch.dict(os.environ, {'SOPHON_WARMUP_HTTP_TIMEOUT_S': '60'}), patch('urllib.request.urlopen', side_effect=open_request):
            p = self.ns['turn_prob_http'](np.zeros(16), 'en', '')
        self.assertEqual(calls[0][1], 10)
        body = calls[0][0]
        self.assertEqual(body, {'model': 'fixture-model', 'modalities': ['text'], 'max_tokens': 1, 'temperature': 0,
            'logprobs': True, 'top_logprobs': 20, 'sampling_params_list': [{'temperature': 0., 'max_tokens': 1, 'logprobs': 20}],
            'chat_template_kwargs': {'enable_thinking': False}, 'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': 'fixture question'}, {'type': 'input_audio', 'input_audio': {
                    'data': body['messages'][0]['content'][1]['input_audio']['data'], 'format': 'wav'}}]}]})
        self.assertGreater(p[0], p[1])
        self.assertEqual(self.rows(), [])

    def test_header_correlation_is_transmitted_only_for_warmup_post(self):
        requests = []
        def opened(req, *, timeout):
            requests.append(req)
            return self.reply()
        alias = 'warmup-header-fixture'
        with patch('urllib.request.urlopen', side_effect=opened):
            self.ns['turn_prob_http'](np.zeros(16), 'en', '', timeout_s=60,
                                      warmup_step=0, planned_request=alias)
            self.ns['turn_prob_http'](np.zeros(16), 'en', '')
        self.assertEqual(requests[0].get_header('X-request-id'), alias)
        self.assertIsNone(requests[1].get_header('X-request-id'))
        rows = self.rows('warmup_http')
        self.assertTrue(rows)
        self.assertTrue(all(r.get('client_request_id') == alias for r in rows))
        self.assertTrue(all(r['planned_request_id'] == alias for r in rows))
        self.assertTrue(all(r['native_mapping_verified'] is False for r in rows))
        self.assertEqual(rows[-1]['response_id'], 'chatcmpl-fixture')
        self.assert_timed(rows)

    def test_warmup_budget_and_http_phase_metadata_survive_logger(self):
        with patch('urllib.request.urlopen', return_value=self.reply()) as url:
            self.ns['turn_prob_http'](np.zeros(16), 'en', '', timeout_s=60, warmup_step=0)
        self.assertEqual(url.call_args.kwargs['timeout'], 60)
        rows = self.rows('warmup_http')
        self.assertEqual([(r['http_phase'], r['phase'], r['outcome']) for r in rows], [
            ('open_headers', 'start', 'attempt'), ('open_headers', 'terminal', 'completed'),
            ('body_read', 'start', 'attempt'), ('body_read', 'terminal', 'completed')])
        self.assertEqual(len({r['planned_request'] for r in rows}), 1)
        self.assertNotEqual(rows[0]['planned_request'], 'unbound')
        self.assertEqual(rows[-1]['response_id'], 'chatcmpl-fixture')
        self.assert_timed(rows)

    def test_open_urlerror_and_response_timeout_are_distinguished_without_payload(self):
        for phase, effect in [('open_headers', urllib.error.URLError(SECRET)), ('open_headers', TimeoutError(SECRET)),
                              ('body_read', Response(error=TimeoutError(SECRET)))]:
            with self.subTest(phase=phase, kind=type(effect).__name__):
                self.stream.seek(0); self.stream.truncate()
                kwargs = {'side_effect': effect} if isinstance(effect, Exception) else {'return_value': effect}
                with patch('urllib.request.urlopen', **kwargs), self.assertRaises((urllib.error.URLError, TimeoutError)):
                    self.ns['turn_prob_http'](np.zeros(16), 'en', '', timeout_s=60, warmup_step=0)
                row = self.rows('warmup_http')[-1]
                self.assertEqual((row['http_phase'], row['outcome']), (phase, 'failed'))
                self.assertIn('exception_type', row)
                self.assert_timed(self.rows())
                self.assertNotIn(SECRET, self.stream.getvalue())


REAL_SLEEP = asyncio.sleep
AUDIO = {'type': 'response.audio.delta', 'response_id': 'response-fixture', 'delta': base64.b64encode(b'\0\0').decode()}
DONE = {'type': 'response.done', 'response': {'id': 'response-fixture', 'status': 'completed'}}


class Socket:
    def __init__(self, events, *, send_failure=False, hanging=False):
        self.events = list(events)
        self.sent = []
        self.send_failure = send_failure
        self.hanging = hanging
        self.reader_exited = False
        self.reader_cancelled = False

    async def __aenter__(self): return self
    async def __aexit__(self, *_): return False

    async def send(self, raw):
        self.sent.append(json.loads(raw))
        if self.send_failure and self.sent[-1]['type'] == 'input_audio_buffer.append':
            await REAL_SLEEP(0)
            raise RuntimeError(SECRET)

    async def __aiter__(self):
        try:
            for event in self.events:
                yield event if isinstance(event, str) else json.dumps(event)
            if self.hanging:
                await asyncio.Future()
        except asyncio.CancelledError:
            await REAL_SLEEP(0)  # prove cancellation cleanup was joined
            self.reader_cancelled = True
            raise
        finally:
            self.reader_exited = True


class WarmupRealtimeTests(WarmupCase):
    def run_realtime(self, events, **options):
        import websockets
        ws = Socket(events, **options)
        self.ws = ws
        class Clip:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def getnframes(self): return 1
            def readframes(self, _): return b'\0\0'
        async def tick(_): await REAL_SLEEP(0)
        with patch('wave.open', return_value=Clip()), patch.object(websockets, 'connect', return_value=ws), patch.object(asyncio, 'sleep', tick):
            self.evidence = {}
            result = self.ns['_warm_realtime'](evidence=self.evidence)
        self.assertTrue(ws.reader_exited)
        return result

    def test_native_done_completed_plus_actual_correlated_pcm16(self):
        self.assertTrue(self.run_realtime([AUDIO, DONE]))
        self.assertEqual(self.evidence['audio_bytes'], 2)
        self.assertEqual(self.evidence['audio_chunks'], 1)
        self.assertTrue(self.evidence['strict_status'])

    def test_completed_without_audio_never_ready(self):
        self.assertFalse(self.run_realtime([DONE]))

    def test_other_response_audio_never_qualifies_completion(self):
        self.assertFalse(self.run_realtime([dict(AUDIO, response_id='other'), DONE]))

    def test_missing_response_id_or_status_never_ready(self):
        for response in ({'status': 'completed'}, {'id': 'response-fixture'}):
            with self.subTest(response=response):
                self.assertFalse(self.run_realtime([AUDIO, dict(DONE, response=response)]))

    def test_explicit_failure_cancel_and_error_are_fatal(self):
        for event in ({'type': 'error', 'error': {'message': SECRET}},
                      dict(DONE, response={'id': 'response-fixture', 'status': 'failed'}),
                      dict(DONE, response={'id': 'response-fixture', 'status': 'cancelled'})):
            with self.subTest(event_type=event['type']):
                with self.assertRaises(RuntimeError): self.run_realtime([AUDIO, event])
                self.assertTrue(self.ws.reader_exited)

    def test_created_or_unverified_completed_event_is_not_done(self):
        self.assertFalse(self.run_realtime([AUDIO, {'type': 'response.completed', 'response': DONE['response']}]))

    def test_malformed_wire_json_is_fatal_and_reader_is_joined(self):
        with self.assertRaises(ValueError): self.run_realtime(['not-json'])
        self.assertTrue(self.ws.reader_exited)

    def test_explicit_negotiated_non_pcm16_cannot_qualify(self):
        with self.assertRaises(ValueError):
            self.run_realtime([{'type': 'session.updated', 'session': {'output_audio_format': 'g711_ulaw'}}, AUDIO, DONE])
        self.assertTrue(self.ws.reader_exited)

    def test_ga_audio_alias_uses_the_same_response_join(self):
        self.assertTrue(self.run_realtime([dict(AUDIO, type='response.output_audio.delta'), DONE]))

    def test_empty_audio_never_ready(self):
        self.assertFalse(self.run_realtime([dict(AUDIO, delta=''), DONE]))

    def test_invalid_base64_odd_pcm_and_wrong_format_never_qualify(self):
        for audio in (dict(AUDIO, delta='not base64!'), dict(AUDIO, delta='AA=='), dict(AUDIO, format='mp3')):
            with self.subTest(audio_type=audio.get('format', 'pcm16')):
                with self.assertRaises(ValueError): self.run_realtime([audio, DONE])
                self.assertTrue(self.ws.reader_exited)

    def test_disconnect_without_done_never_ready(self):
        self.assertFalse(self.run_realtime([AUDIO]))

    def test_pending_reader_is_cancelled_and_awaited(self):
        self.assertFalse(self.run_realtime([], hanging=True))
        self.assertTrue(self.ws.reader_cancelled)

    def test_sender_exception_still_cancels_and_awaits_reader(self):
        with self.assertRaises(RuntimeError): self.run_realtime([], hanging=True, send_failure=True)
        self.assertTrue(self.ws.reader_exited)
        self.assertTrue(self.ws.reader_cancelled)


class WarmupLoggingTests(WarmupCase):
    def test_two_installed_logger_copies_identical(self):
        self.assertEqual((ROOT / 'tag/plugin/sophon_realtime/logging_utils.py').read_bytes(),
                         (ROOT / 'live/sophon_live/logging_utils.py').read_bytes())

    def test_unrelated_legacy_record_unchanged_and_new_metadata_bounded(self):
        LU.emit(self.log, 'adapter', 'transport', 'terminal', 'completed', count=1)
        legacy, = self.rows()
        self.assertNotIn('mono_ms', legacy)
        self.assertNotIn('ts_utc', legacy)
        self.stream.seek(0); self.stream.truncate()
        for relative in ('tag/plugin/sophon_realtime/logging_utils.py', 'live/sophon_live/logging_utils.py'):
            helper = load_helper(ROOT / relative)
            helper.emit(self.log, 'tag', 'warmup_http', 'terminal', 'completed', mono_ms=1.234,
                        clock_domain='backend_monotonic', clock_origin='fixture-process',
                        response_id='r' * 128, session_id='unbound', turn_id='unbound', generation_id='unbound', delivery_id='unbound',
                        http_phase='body_read', operation='turn_check', trace_complete=False,
                        http_body_read_ms=1.001, http_timeout_ms=60000., completed_checks=3)
        for row in self.rows():
            self.assertEqual(row['ts_utc'], row['timestamp'])
            self.assertEqual(row['clock_origin'], 'fixture-process')
            self.assertNotIn('metadata_omitted', row)
            self.assertEqual(row['http_body_read_ms'], 1.001)


class WarmupPreservedOwnerTests(unittest.TestCase):
    def test_late_live_check_cannot_cross_input_or_speech_owner(self):
        from types import SimpleNamespace
        from test_s1b_native_correlation import native_fixture
        for owner in ('input', 'speech'):
            with self.subTest(owner=owner):
                ns, _, buf, _ = native_fixture()
                pending = []
                ns['threading'] = SimpleNamespace(Thread=lambda *, target, **_: SimpleNamespace(start=lambda: pending.append(target)))
                check = Mock(return_value=(1., 0.))
                ns['turn_prob_http'] = check
                buf.speech_control = {'generation': 1}
                buf._start_check(.5, 1)
                if owner == 'input': buf.gen += 1
                else: buf.speech_control['generation'] += 1
                pending.pop()()
                self.assertFalse(buf.pending_reply)
                self.assertEqual(buf.max_pf, 0.)
                # Ordinary live checks still use exactly the original three positional args.
                self.assertEqual(len(check.call_args.args), 3)
                self.assertEqual(check.call_args.kwargs, {})
                buf._start_check(.5, 1); pending.pop()()
                self.assertTrue(buf.pending_reply)


if __name__ == '__main__':
    unittest.main()
