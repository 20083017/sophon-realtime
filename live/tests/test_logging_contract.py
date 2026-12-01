"""Offline contract shared by the two independently installed product packages."""
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HELPERS = (ROOT / 'live/sophon_live/logging_utils.py',
           ROOT / 'tag/plugin/sophon_realtime/logging_utils.py')


def load_helper(path, name='logging_contract_under_test'):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LoggingContractTests(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        self.handler = logging.StreamHandler(self.stream)
        self.logger = logging.getLogger('sophon_logging_contract')
        self.logger.handlers = [self.handler]
        self.logger.propagate = False
        self.logger.setLevel(logging.DEBUG)

    def records(self):
        return [json.loads(line) for line in self.stream.getvalue().splitlines()]

    def test_same_contract_and_bounded_metadata_only(self):
        for path in HELPERS:
            with self.subTest(package=str(path)):
                self.stream.seek(0); self.stream.truncate()
                m = load_helper(path)
                secret = 'PRIVATE_SENTINEL\nhttps://private.invalid/?bridge_key=hidden'
                m.emit(self.logger, 'adapter', 'transport', 'terminal', 'failed',
                       gateway_session='sess_one', native_session='native_one', mapping='exact',
                       audio=secret, base64=secret, transcript=secret, history=secret,
                       instructions=secret, arguments=secret, output=secret, url=secret,
                       bridge_key=secret, authorization=secret, exception=RuntimeError(secret),
                       exception_type=secret, reason=secret, response_id=secret,
                       native_request='x' * 10000, count=2**100, elapsed_ms=float('nan'))
                raw = self.stream.getvalue()
                self.assertNotIn('PRIVATE_SENTINEL', raw)
                self.assertNotIn('private.invalid', raw)
                record, = self.records()
                self.assertLessEqual(len(raw.strip().encode('utf-8')), 4096)
                self.assertEqual(record['schema'], 'sophon.log.v1')
                self.assertEqual(record['gateway_session'], 'sess_one')
                self.assertEqual(record['mapping'], 'exact')
                self.assertEqual(record['metadata_omitted'], True)
                for key in ('timestamp', 'pid', 'thread', 'component', 'event', 'phase', 'outcome'):
                    self.assertIn(key, record)
                for key in ('native_request', 'response_id', 'elapsed_ms'):
                    self.assertNotIn(key, record)

    def test_scoped_level_inherited_filter_and_invalid_setting(self):
        for path in HELPERS:
            m = load_helper(path)
            parent = logging.getLogger('sophon_scope_test')
            child = logging.getLogger('sophon_scope_test.child')
            parent.handlers = [self.handler]; parent.propagate = False
            parent.setLevel(logging.WARNING)
            child.handlers = []; child.propagate = True
            self.handler.setLevel(logging.INFO)
            root_before = logging.getLogger().level
            third_before = logging.getLogger('websockets').level
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(m.configure(child), 'INFO')
            with patch.dict(os.environ, {'SOPHON_LOG_LEVEL': 'DEBUG'}):
                self.assertEqual(m.configure(child), 'DEBUG')
                m.emit(child, 'adapter', 'request', 'start', 'attempt', debug=True, count=1)
            self.assertEqual(self.records()[-1]['event'], 'request')
            self.assertEqual(self.handler.level, logging.INFO)
            self.assertEqual(logging.getLogger().level, root_before)
            self.assertEqual(logging.getLogger('websockets').level, third_before)
            for value in ('TRACE', '', 'debug', 'INFO\nPRIVATE_SENTINEL'):
                with patch.dict(os.environ, {'SOPHON_LOG_LEVEL': value}):
                    with self.assertRaisesRegex(ValueError, '^SOPHON_LOG_LEVEL must be INFO or DEBUG$'):
                        m.configure(child)
            child.handlers = []; parent.handlers = []

    def test_context_once_aggregate_and_release(self):
        for path in HELPERS:
            self.stream.seek(0); self.stream.truncate()
            m = load_helper(path)
            a = m.Context(self.logger, 'realtime', gateway_session='sess_a')
            b = m.Context(self.logger, 'realtime', gateway_session='sess_b')
            for _ in range(5000):
                a.once('stale_output', reason='retired', native_request='reused', mapping='unbound')
            b.once('stale_output', reason='retired', native_request='reused', mapping='unbound')
            self.assertEqual(len(self.records()), 2)
            a.close(); a.close(); b.close()
            records = self.records()
            self.assertEqual(len(records), 4)
            self.assertEqual(records[2]['suppressed'], 4999)
            self.assertNotEqual(records[0]['gateway_session'], records[1]['gateway_session'])
            self.assertEqual(a._seen, {})
            cap = m.Context(self.logger, 'adapter')
            for i in range(600):
                cap.once('output_mapping', reason='output_matched', scope='rid_' + str(i))
            self.assertEqual(len(cap._seen), 256)
            cap.close()
            self.assertEqual(cap._seen, {})

    def test_response_first_terminal_not_per_chunk_or_playback(self):
        for path in HELPERS:
            self.stream.seek(0); self.stream.truncate()
            m = load_helper(path)
            context = m.Context(self.logger, 'adapter', native_session='native_a')
            span = m.Output(context, native_request='req_a', mapping='exact')
            for _ in range(2000):
                span.chunk('audio', samples=2400, rate=24000, byte_count=4800)
                span.chunk('text', count=10)
            span.finish('completed'); span.finish('cancelled')
            records = self.records()
            self.assertEqual([r['event'] for r in records], ['first_audio', 'first_text', 'output_terminal'])
            self.assertEqual(records[-1]['audio_samples'], 4800000)
            self.assertEqual(records[-1]['text_chars'], 20000)
            self.assertEqual(records[-1]['playback'], 'unknown')
            self.assertEqual(records[-1]['operation'], 'generation')
            self.assertGreaterEqual(records[-1]['elapsed_ms'], 0)

    def test_debug_is_lazy_and_never_enables_private_capture(self):
        class Explosive:
            def __str__(self):
                raise AssertionError('payload formatted')
            def __len__(self):
                raise AssertionError('payload measured')
        for path in HELPERS:
            m = load_helper(path)
            self.logger.setLevel(logging.INFO)
            with patch.dict(os.environ, {'SOPHON_LOG_LEVEL': 'DEBUG'}, clear=True):
                m.emit(self.logger, 'adapter', 'request', 'start', 'attempt', debug=True, audio=Explosive())
                self.assertNotIn('SOPHON_DEBUG_DIR', os.environ)
                self.assertNotIn('SOPHON_DEBUG_WAV', os.environ)
            self.logger.setLevel(logging.DEBUG)


    def test_malformed_rebinding_cannot_retain_an_old_join_and_close_is_terminal(self):
        for path in HELPERS:
            self.stream.seek(0); self.stream.truncate()
            m = load_helper(path)
            context = m.Context(self.logger, 'adapter', native_session='old_native', mapping='exact')
            context.bind(native_session='malformed\nPRIVATE_SENTINEL', mapping='unbound')
            context.event('session_open', 'terminal', 'confirmed')
            record, = self.records()
            self.assertNotIn('native_session', record)
            self.assertEqual(record['mapping'], 'unbound')
            context.close()
            context.once('stale_output', reason='retired')
            self.assertEqual(len(self.records()), 2)
            self.assertEqual(context._seen, {})

    def test_maximum_budget_huge_numbers_and_disabled_debug_do_not_format(self):
        for path in HELPERS:
            self.stream.seek(0); self.stream.truncate()
            m = load_helper(path)
            fields = dict.fromkeys(m._IDS, 'a' * 128)
            fields.update(dict.fromkeys(m._NUMBERS, 2**10000))
            m.emit(self.logger, 'a' * 128, 'event', 'terminal', 'observed', **fields)
            raw = self.stream.getvalue().strip()
            self.assertLessEqual(len(raw.encode('utf-8')), 4096)
            self.assertTrue(self.records()[0]['metadata_omitted'])
            self.logger.setLevel(logging.INFO)
            with patch.object(m.json, 'dumps', side_effect=AssertionError('disabled DEBUG formatted')):
                m.emit(self.logger, 'adapter', 'request', 'start', 'attempt', debug=True, count=2)
            self.logger.setLevel(logging.DEBUG)


    def test_logging_failures_are_best_effort_but_baseexceptions_propagate(self):
        class BrokenHandler(logging.Handler):
            def emit(self, record):
                raise OSError('PRIVATE_SENTINEL')

        for path in HELPERS:
            with self.subTest(package=str(path)):
                m = load_helper(path)
                broken = BrokenHandler(level=logging.INFO)
                original = self.logger.handlers
                self.logger.handlers = [broken]
                try:
                    m.emit(self.logger, 'adapter', 'request', 'start', 'attempt')
                    context = m.Context(self.logger, 'adapter')
                    context.close()
                    self.assertTrue(context._closed)
                    m._LevelBridge([broken]).emit(logging.LogRecord('test', logging.DEBUG, '', 0, 'record', (), None))
                    with patch.object(m.json, 'dumps', side_effect=ValueError('PRIVATE_SENTINEL')):
                        m.emit(self.logger, 'adapter', 'request', 'start', 'attempt')
                    with patch.object(self.logger, 'log', side_effect=KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            m.emit(self.logger, 'adapter', 'request', 'start', 'attempt')
                finally:
                    self.logger.handlers = original


if __name__ == '__main__':
    unittest.main()
