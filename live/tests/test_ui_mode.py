"""Presentation metadata through real request handlers; no model/service I/O."""
import asyncio
import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from live.sophon_live import gateway, realtime
from live.tests.test_mario_integration import MemoryEngine, MemoryWS

INVALID_MODES = (None, '', 'Release', ' debug', 'debug ', 'other', 0, False, [], {})


class ModeHelperTests(unittest.TestCase):
    def test_strict_values_and_initial_override_only(self):
        from live.sophon_live.ui_mode import select_mode, validate_mode
        for mode in ('debug', 'release'):
            self.assertEqual(validate_mode(mode), mode)
            self.assertEqual(select_mode({}, mode, initial=True), mode)
            self.assertEqual(select_mode({'ui_mode': mode}, mode, initial=False), mode)
        self.assertEqual(select_mode({'ui_mode': 'debug'}, 'release', initial=True), 'debug')
        self.assertEqual(select_mode({'ui_mode': 'release'}, 'debug', initial=True), 'release')
        with self.assertRaisesRegex(ValueError, '^ui-mode-change-rejected$'):
            select_mode({'ui_mode': 'release'}, 'debug', initial=False)
        for mode in INVALID_MODES:
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, '^ui-mode-rejected$'):
                validate_mode(mode)

    def test_presentation_is_a_copy_and_derived_flag_is_not_client_owned(self):
        from live.sophon_live.ui_mode import presentation
        source = {'id': 'sess_test', 'ui_mode': 'debug', 'ui_asr_enabled': True,
                  'audio': {'input': {'transcription': {'enabled': True}}}}
        before = copy.deepcopy(source)
        result = presentation(source, 'release')
        self.assertIsNot(result, source)
        self.assertEqual(source, before)
        self.assertEqual(result['ui_mode'], 'release')
        self.assertIs(result['ui_asr_enabled'], False)
        self.assertEqual(result['audio'], source['audio'])


class Engine(MemoryEngine):
    def __init__(self, *args):
        super().__init__()
        self.cfg = {'extra_body': {'tools': []}}
        self.starts = []
        self.updates = []
        self.accept = True

    async def start(self, **kwargs):
        self.starts.append(copy.deepcopy(kwargs))
        self.cfg['extra_body']['tools'] = kwargs['tools']

    async def set_instructions(self, instructions):
        self.updates.append(instructions)
        return self.accept, {'code': 'fixture_refusal'}


class RealtimeModeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sessions = []

    def session(self, default=None):
        args = SimpleNamespace(engine='unused', bridge='unused')
        if default is not None: args.mode = default
        with patch.object(realtime.backend, 'MODEL', ''):
            s = realtime.RealtimeSession(MemoryWS(), args, None, asyncio.Lock(), gateway.resample, 'fixture')
        self.sessions.append(s)
        return s

    async def asyncTearDown(self):
        for s in self.sessions:
            await asyncio.wait_for(s.close(), 3)

    async def update(self, s, config):
        # Only replace transport/background I/O, not the policy/update logic.
        with patch.object(realtime, 'VllmOmniAdapter', Engine), \
                patch.object(s, '_engine_events', new=AsyncMock()), \
                patch.object(s, '_idle_feed', new=AsyncMock()):
            await s.on_event({'type': 'session.update', 'session': config})

    async def test_defaults_and_initial_overrides_do_not_enter_native_config(self):
        starts = []
        for default, override, expected in ((None, None, 'debug'), ('release', None, 'release'),
                ('release', 'debug', 'debug'), ('debug', 'release', 'release')):
            with self.subTest(default=default, override=override):
                s = self.session(default)
                before = copy.deepcopy(s.cfg)
                await s.open()
                created = s.ws.events[-1]['session']
                self.assertEqual(created['ui_mode'], default or 'debug')
                self.assertIs(created['ui_asr_enabled'], (default or 'debug') == 'debug')
                self.assertEqual(s.cfg, before)
                config = {'instructions': 'SYNTHETIC instruction', 'tools': [],
                          'audio': {'input': {'transcription': {'enabled': True}}}}
                if override is not None: config['ui_mode'] = override
                await self.update(s, config)
                self.assertEqual(s.ws.events[-1]['type'], 'session.updated')
                self.assertEqual(s.ws.events[-1]['session']['ui_mode'], expected)
                self.assertIs(s.ws.events[-1]['session']['ui_asr_enabled'], expected == 'debug')
                self.assertEqual(created['ui_mode'], default or 'debug')
                self.assertNotIn('ui_mode', s.cfg)
                self.assertNotIn('ui_asr_enabled', s.cfg)
                self.assertNotIn('ui_mode', json.dumps(s.engine.starts))
                self.assertEqual(s.cfg['audio']['input']['transcription'], {'enabled': True})
                starts.append(s.engine.starts)
        self.assertTrue(all(item == starts[0] for item in starts))

    async def test_invalid_initial_control_has_no_config_or_native_effect(self):
        for mode in INVALID_MODES:
            s = self.session('release')
            before = copy.deepcopy(s.cfg)
            with patch.object(realtime, 'VllmOmniAdapter') as adapter:
                await s.on_update({'event_id': 'fixture_event', 'session': {
                    'ui_mode': mode, 'instructions': 'must not apply', 'tools': [{'name': 'must_not_apply'}]}})
                adapter.assert_not_called()
            self.assertEqual(s.cfg, before)
            self.assertIsNone(s.engine)
            error = s.ws.events[-1]['error']
            self.assertEqual(error['code'], 'invalid_value')
            self.assertEqual(error['param'], 'session.ui_mode')
            self.assertNotIn('must not apply', json.dumps(error))

    async def test_identical_repeat_allowed_conflict_and_null_rejected_before_update(self):
        s = self.session('release')
        await self.update(s, {'ui_mode': 'debug'})
        await self.update(s, {'ui_mode': 'debug'})
        self.assertEqual(s.ws.events[-1]['type'], 'session.updated')
        before = copy.deepcopy(s.cfg)
        count = len(s.engine.updates)
        for mode in ('release', None):
            await s.on_update({'session': {'ui_mode': mode, 'instructions': 'must not apply'}})
            self.assertEqual(s.ws.events[-1]['type'], 'error')
            self.assertEqual(s.cfg, before)
            self.assertEqual(len(s.engine.updates), count)
        await self.update(s, {})
        self.assertEqual(s.ws.events[-1]['session']['ui_mode'], 'debug')


class LiveModeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sessions = []

    def session(self, default=None):
        args = SimpleNamespace(engine='unused', bridge='unused')
        if default is not None: args.mode = default
        s = gateway.LiveSession(MemoryWS(), args, None, asyncio.Lock())
        self.sessions.append(s)
        return s

    async def start(self, s, config):
        with patch.object(gateway, 'VllmOmniAdapter', Engine), \
                patch.object(s, '_pump', new=AsyncMock()), \
                patch.object(s, '_engine_events', new=AsyncMock()), \
                patch.object(s, '_idle_feed', new=AsyncMock()):
            return await s.on_start({'session': config})

    async def asyncTearDown(self):
        for s in self.sessions:
            await asyncio.wait_for(s.close('offline-done'), 3)

    async def test_default_release_and_overrides_echo_without_native_leakage(self):
        starts = []
        for default, override, expected in ((None, None, 'debug'), ('release', None, 'release'),
                ('release', 'debug', 'debug'), ('debug', 'release', 'release')):
            s = self.session(default)
            config = {'instructions': 'SYNTHETIC instruction', 'query_evidence': gateway.QUERY_VERSION}
            if override is not None: config['ui_mode'] = override
            self.assertTrue(await self.start(s, config))
            public = s.ws.events[-1]['session']
            self.assertEqual(public['ui_mode'], expected)
            self.assertIs(public['ui_asr_enabled'], expected == 'debug')
            self.assertEqual(public['query_evidence'], gateway.QUERY_VERSION)
            self.assertNotIn('ui_mode', json.dumps(s.engine.starts))
            starts.append(s.engine.starts)
        self.assertTrue(all(item == starts[0] for item in starts))

    async def test_invalid_mode_precedes_engine_or_mario_effects(self):
        for mode in INVALID_MODES:
            s = self.session()
            with patch.object(gateway, 'VllmOmniAdapter') as adapter, \
                    patch.object(s, '_open_mario', new=AsyncMock()) as mario:
                self.assertFalse(await s.on_start({'session': {'ui_mode': mode}}))
                adapter.assert_not_called(); mario.assert_not_awaited()
            self.assertFalse(s.started)
            self.assertEqual(s.ws.events[-1]['error']['code'], 'invalid_value')
            self.assertEqual(s.ws.events[-1]['error']['message'], 'ui-mode-rejected')

    async def test_repeat_identical_mode_only_control_does_not_restart_native(self):
        s = self.session('release')
        self.assertTrue(await self.start(s, {'ui_mode': 'debug'}))
        before = copy.deepcopy(s.engine.starts)
        for kind in ('session.start', 'session.update'):
            await s.on_event({'type': kind, 'session': {'ui_mode': 'debug'}})
            self.assertEqual(s.ws.events[-1]['type'], 'session.started')
            self.assertEqual(s.ws.events[-1]['session']['ui_mode'], 'debug')
            for mode in ('release', None):
                await s.on_event({'type': kind, 'session': {'ui_mode': mode}})
                self.assertEqual(s.ws.events[-1]['type'], 'error')
        self.assertEqual(s.engine.starts, before)
        self.assertEqual(s.engine.updates, [])


class StartupModeTests(unittest.TestCase):
    def test_gateway_cli_default_choices_and_rejection_before_effects(self):
        for supplied, expected in (([], 'debug'), (['--mode', 'release'], 'release'), (['--mode', 'debug'], 'debug')):
            with patch('sys.argv', ['gateway', *supplied]), patch.object(gateway, '_main') as run:
                gateway.main()
                self.assertEqual(run.call_args.args[0].mode, expected)
        import contextlib
        import io
        for value in ('', 'Release', 'nope'):
            with patch('sys.argv', ['gateway', '--mode', value]), patch.object(gateway, '_main') as run, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                gateway.main()
            self.assertEqual(error.exception.code, 2)
            run.assert_not_called()


# Run the existing actual ASR/readiness/grounding regressions under release.
from live.tests import test_realtime_query_readiness as readiness
from live.tests import test_live_query_contract as query_contract


class ReleaseReadinessTests(readiness.RealtimeQueryReadinessTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.s.ui_mode = 'release'


class ReleaseQueryEvidenceTests(query_contract.GatewayTests):
    def new_session(self, *args, **kwargs):
        session = super().new_session(*args, **kwargs)
        session.ui_mode = 'release'
        return session


class DuplicateStartupModeTests(unittest.TestCase):
    def test_duplicate_gateway_cli_mode_is_rejected_before_resource_effects(self):
        import contextlib
        import io
        for mode in ('debug', 'release'):
            with patch('sys.argv', ['gateway', '--mode', 'debug', '--mode', mode]), \
                    patch.object(gateway, '_main') as run, contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as error:
                gateway.main()
            self.assertEqual(error.exception.code, 2)
            run.assert_not_called()

    def test_duplicate_application_cli_mode_is_rejected_before_config_read(self):
        import contextlib
        import io
        from live.sophon_live import s1_application as app
        for mode in ('debug', 'release'):
            with patch.object(app.ApplicationConfig, 'from_file') as config, \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                app.main(['--config', 'not-read.json', '--mode', 'debug', '--mode', mode])
            self.assertEqual(error.exception.code, 2)
            config.assert_not_called()


class WireModeTests(unittest.TestCase):
    def test_duplicate_mode_is_rejected_by_actual_gateway_json_hook(self):
        from live.sophon_live.ui_mode import mode_object
        for value in ('debug', 'release'):
            raw = '{"type":"session.update","session":{"ui_mode":"debug","ui_mode":"'+value+'"}}'
            with self.assertRaisesRegex(ValueError, '^ui-mode-rejected$'):
                json.loads(raw, object_pairs_hook=mode_object)
        # Non-mode duplicate-key policy remains the gateway's existing contract.
        self.assertEqual(json.loads('{"value":1,"value":2}', object_pairs_hook=mode_object), {'value': 2})


class SpeechControlModeTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_opt_in_cancel_and_truncate_keep_fencing_and_receipts_in_both_modes(self):
        import os
        for mode in ('debug','release'):
            for operation in ('cancel','truncate'):
                with patch.object(realtime.backend, 'MODEL', ''), patch.dict(os.environ,
                        {'SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1': '1'}):
                    s = realtime.RealtimeSession(MemoryWS(), SimpleNamespace(mode=mode), None,
                        asyncio.Lock(), gateway.resample, 'fixture')
                engine = s.engine = Engine()
                engine.speech_control = AsyncMock(return_value={'status': 'unsupported'})
                try:
                    await s.open()
                    self.assertEqual(s.ws.events[-1]['session']['ui_mode'], mode)
                    s._user('input_fixture')
                    r = await s._begin(erid='native_fixture')
                    request = {'type': 'response.cancel', 'response_id': r['id']}
                    if operation == 'truncate':
                        request = {'type': 'conversation.item.truncate', 'item_id': r['item_id'],
                                   'content_index': 0, 'audio_end_ms': 20}
                    await s.on_event(request)
                    self.assertTrue(r['speech_fenced']); self.assertTrue(r['done'])
                    self.assertIsNone(s._native_responses[r['erid']])
                    self.assertTrue(s._inputs['input_fixture']['ready'].is_set())
                    engine.speech_control.assert_awaited_once_with(operation, r['id'],
                        target_rid='native_fixture', audio_end_ms=request.get('audio_end_ms'), content_index=0)
                    terminals = [e for e in s.ws.events if e['type'] == 'response.done']
                    self.assertEqual(len(terminals), 1)
                    self.assertEqual(terminals[0]['response']['status'], 'cancelled')
                    self.assertEqual(s.ws.events[-2]['type'], 'sophon.speech_control')
                    self.assertEqual(s.ws.events[-2]['local_projection'], 'fenced')
                    self.assertEqual(s.ws.events[-1]['error']['code'], 'unsupported')
                    self.assertFalse(any(e['type'] == 'conversation.item.truncated' for e in s.ws.events))
                finally: await asyncio.wait_for(s.close(), 3)
