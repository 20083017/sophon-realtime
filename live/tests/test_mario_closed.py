"""Synthetic MODULE DOUBLES, NOT actual Mario reference runtime proof."""
import asyncio
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
import hashlib
import io
import json
import os
import ssl
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import aiohttp
from aiohttp import web
from live.sophon_live.mario_closed import ClosedConfig, ClosedError, ClosedHarness, Operation

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / 'live/mario_closed_process.py'
PRIVATE = 'SYNTHETIC_PRIVATE_NOT_FOR_REPORTS'
DOUBLE_STATE = '''from dataclasses import dataclass
@dataclass
class SessionState:
    session_id: str = ''
    uid: str = ''
    current_script: str = 'Script_1'
    def jump_to_script(self, target): self.current_script = target
'''
DOUBLE_LOADER = '''from pathlib import Path
class ScriptLoader:
    def __init__(self, script_dir=None): self.root = script_dir; self.scripts = {}
    def load_all(self):
        self.scripts = {p.stem: p.read_text() for p in Path(self.root).glob('Script*.md')}
    def get_all_scripts(self): return self.scripts.copy()
script_loader = ScriptLoader()
'''
DOUBLE_PROMPTS = '''from state.session_state import SessionState
from scripts.loader import script_loader
_mario_template_cache = None
def build_mario_prompt(session, user_input):
    assert type(session) is SessionState
    assert _mario_template_cache == 'SYNTHETIC_TEMPLATE'
    assert script_loader.get_all_scripts()[session.current_script].startswith('SYNTHETIC')
    return _mario_template_cache + '|' + session.current_script + '|' + user_input
'''


def reply(text='SYNTHETIC speech', target=None):
    return json.dumps({'response': '' if target else text, 'actions': [] if not target else [
        {'skill': 'script_jump', 'params': {'target_script': target}}]})


def envelope(content=None, **changes):
    message = dict(role='assistant', content=reply() if content is None else content)
    message.update(changes.pop('message', {}))
    return dict(choices=[dict(index=0, finish_reason=changes.pop('finish', 'stop'), message=message)],
                **changes)


class Fixture:
    def __init__(self, root):
        self.root = Path(root)
        self.reference = self.root / 'reference'
        sources = {'state/__init__.py': '', 'scripts/__init__.py': '',
                   'state/session_state.py': DOUBLE_STATE, 'scripts/loader.py': DOUBLE_LOADER,
                   'prompts.py': DOUBLE_PROMPTS}
        self.pins = {}
        for name, data in sources.items():
            p = self.reference / 'src' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data, encoding='utf-8')
            self.pins[name] = hashlib.sha256(p.read_bytes()).hexdigest()
        self.artifacts = self.root / 'artifacts'
        self.artifacts.mkdir()
        self.binding = self.root / 'linux.json'
        self.binding.write_text(json.dumps(dict(role='linux-test', mario_reference_root=str(self.reference),
                                                remote_artifact_root=str(self.artifacts))), encoding="utf-8")
        self.planner = self.root / 'planner.json'

    def config(self, **changes):
        value = dict(schema='sophon.mario-closed.config.v1', mario_mode='mock',
                     reference_binding_file=str(self.binding), artifact_root=str(self.artifacts),
                     source_kind='synthetic-double', source_sha256=self.pins,
                     fixture_provenance='synthetic', session_id='synth-session',
                     initial_script='Script_1', scripts={'Script_1': 'SYNTHETIC ONE',
                                                       'Script_4': 'SYNTHETIC FOUR'},
                     transitions={'Script_1': ['Script_4'], 'Script_4': []},
                     template='SYNTHETIC_TEMPLATE', mock_reply=reply(),
                     budget=dict(requests=2, max_tokens=256, timeout_s=5, total_s=15,
                                 response_bytes=65536))
        value.update(changes)
        return value

    def real(self, base):
        self.planner.write_text(json.dumps(dict(role='mario-planner', base_url=base,
                                               model_id='synthetic-served-alias',
                                               server_session_config=str(self.binding))), encoding="utf-8")
        d = self.config(mario_mode='real', planner_binding_file=str(self.planner))
        del d['mock_reply']
        return d


def op(h, *, identity='op1', revision=0, **changes):
    values = dict(session_id='synth-session', input_id='input1', generation=1,
                  operation_id=identity, expected_revision=revision, original_input=PRIVATE,
                  task='SYNTHETIC distinct task', deadline=asyncio.get_running_loop().time() + 10)
    values.update(changes)
    return Operation(**values)


class ConfigTests(unittest.TestCase):
    def test_exact_schema_mode_policy_and_budget_before_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            for changes in [dict(mario_mode='auto'), dict(schema='old'), dict(extra=True),
                            dict(fixture_provenance='unknown'), dict(session_id=''),
                            dict(transitions={'Script_1': ['Script_999'], 'Script_4': []}),
                            dict(transitions={'Script_1': ['Script_1'], 'Script_4': []}),
                            dict(budget=dict(requests=3, max_tokens=256, timeout_s=5,
                                             total_s=15, response_bytes=65536)),
                            dict(budget=dict(requests=True, max_tokens=256, timeout_s=5,
                                             total_s=15, response_bytes=65536))]:
                with self.subTest(changes=changes), self.assertRaises(ClosedError):
                    ClosedConfig.from_dict(f.config(**changes))
            self.assertEqual(list(f.artifacts.iterdir()), [])

    def test_import_default_help_no_reference_or_network(self):
        for args in [[], ['--help']]:
            result = subprocess.run([sys.executable, '-I', '-B', str(CLI), *args],
                                    capture_output=True, timeout=10, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(PRIVATE.encode(), result.stdout + result.stderr)
        code = ('import sys,socket,subprocess,asyncio,ssl; '
                'sys.path.insert(0, sys.argv[1]); '
                'socket.socket=lambda *a,**k: (_ for _ in ()).throw(AssertionError()); '
                'subprocess.Popen=socket.socket; '
                'import live.sophon_live.mario_closed; '
                'assert not any(x in sys.modules for x in '
                '["prompts","state.session_state","scripts.loader","aiohttp"])')
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(ROOT)],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_config_field_types_missing_fields_and_all_request_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            bad = [dict(initial_script=[]), dict(template=[]), dict(scripts=[]),
                   dict(source_sha256={}), dict(transitions={'Script_1': 'Script_4', 'Script_4': []})]
            for field, value in [('requests', 0), ('max_tokens', 1537), ('timeout_s', 31),
                                 ('total_s', 76), ('response_bytes', 1048577),
                                 ('timeout_s', float('nan')), ('total_s', float('inf'))]:
                budget = f.config()['budget'].copy()
                budget[field] = value
                bad.append(dict(budget=budget))
            for changes in bad:
                with self.subTest(changes=changes), self.assertRaises(ClosedError):
                    ClosedConfig.from_dict(f.config(**changes))
            for key in f.config():
                value = f.config()
                del value[key]
                with self.subTest(missing=key), self.assertRaises(ClosedError):
                    ClosedConfig.from_dict(value)
            self.assertEqual(list(f.artifacts.iterdir()), [])


class HarnessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get('SOPHON_CLOSED_TEST_ROOT'))
        self.f = Fixture(self.tmp.name)
        self.harnesses = []
        self.runners = []

    async def asyncTearDown(self):
        for h in self.harnesses:
            await h.close()
            self.assertTrue(h.closed)
            self.assertIsNotNone(h.worker_returncode)
        for r in self.runners:
            await r.cleanup()
        self.tmp.cleanup()

    async def open(self, **changes):
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config(**changes)))
        self.harnesses.append(h)
        await h.open()
        h.set_scope('input1', 1)
        return h

    async def real(self, handler):
        app = web.Application()
        app.router.add_post('/v1/chat/completions', handler)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=.1)
        await runner.setup()
        await web.TCPSite(runner, '127.0.0.1', 0).start()
        self.runners.append(runner)
        base = f'http://127.0.0.1:{runner.addresses[0][1]}/v1'
        h = ClosedHarness(ClosedConfig.from_dict(self.f.real(base)))
        self.harnesses.append(h)
        await h.open()
        h.set_scope('input1', 1)
        return h

    async def test_mock_no_action_real_types_and_release(self):
        with patch('aiohttp.ClientSession', side_effect=AssertionError('HTTP forbidden')):
            h = await self.open()
            job = op(h)
            r = await h.execute(job)
            self.assertEqual((r.status, r.revision_after, h.current_script), ('no_action', 0, 'Script_1'))
            self.assertEqual(h.release(job), 'SYNTHETIC speech')
            self.assertEqual(h.real_requests, 0)
            self.assertEqual(r.metadata()['source_kind'], 'synthetic-double')
            self.assertNotIn(PRIVATE, json.dumps(r.metadata()))
            self.assertNotIn(PRIVATE, repr(r))
            with self.assertRaises(FrozenInstanceError): r.status = 'changed'

    async def test_silent_jump_duplicate_conflict_revision(self):
        h = await self.open(mock_reply=reply(target='Script_4'))
        job = op(h)
        r = await h.execute(job)
        self.assertEqual((r.status, r.revision_before, r.revision_after), ('jumped', 0, 1))
        self.assertEqual(h.current_script, 'Script_4')
        self.assertEqual(h.release(job), '')
        self.assertIs(await h.execute(job), r)
        for changes in [dict(task='changed'), dict(input_id='input2'), dict(expected_revision=1),
                        dict(generation=2), dict(original_input='changed')]:
            with self.subTest(changes=changes), self.assertRaises(ClosedError):
                await h.execute(replace(job, **changes))
        with self.assertRaises(ClosedError): await h.execute(op(h, identity='op2'))
        rejected = await h.execute(op(h, identity='op2', revision=1))
        self.assertEqual(rejected.status, 'rejected')
        self.assertEqual(h.revision, 1)

    async def test_invalid_operations_do_not_dispatch(self):
        h = await self.open()
        job = op(h)
        for changes in [dict(session_id='other'), dict(input_id='other'), dict(generation=2),
                        dict(generation=True), dict(expected_revision=True), dict(expected_revision=1),
                        dict(original_input=''), dict(task=''), dict(deadline=float('nan')),
                        dict(deadline=0)]:
            with self.subTest(changes=changes), self.assertRaises(ClosedError):
                await h.execute(replace(job, **changes))
        self.assertEqual((h.mock_requests, h.revision), (0, 0))

    async def test_strict_invalid_reply_zero_state_change(self):
        for content in [reply(target='Script_999'), reply(target='Script_1'),
                        '{"response":"x","response":"y","actions":[]}',
                        reply(text=''), 'prose ' + reply(),
                        json.dumps({'response': '', 'actions': [{'skill': 'skill_query_vehicle', 'params': {}}]}),
                        json.dumps({'response': 'speech with jump', 'actions': [
                            {'skill': 'script_jump', 'params': {'target_script': 'Script_4'}}]})]:
            with self.subTest(content=content[:35]):
                h = await self.open(mock_reply=content)
                job = op(h)
                r = await h.execute(job)
                self.assertEqual((r.status, h.revision, h.current_script), ('rejected', 0, 'Script_1'))
                self.assertIs(await h.execute(job), r)
                with self.assertRaises(ClosedError): h.release(job)
                await h.close()

    async def test_comment_only_reference_packages_are_inert(self):
        # Match the retained real package headers; all implementations remain doubles.
        for package, comment in (('state', '# State Package'), ('scripts', '# Scripts Package')):
            path = self.f.reference / 'src' / package / '__init__.py'
            path.write_text(comment + chr(10), encoding='utf-8')
            self.f.pins[package + '/__init__.py'] = hashlib.sha256(path.read_bytes()).hexdigest()
        h = await self.open()
        receipt = await h.execute(op(h))
        self.assertEqual((receipt.status, h.revision), ('no_action', 0))
        self.assertEqual(h.real_requests, 0)

    async def test_executable_reference_package_rejected_before_effect(self):
        marker = self.f.root / 'SYNTHETIC_PACKAGE_MUST_NOT_RUN'
        path = self.f.reference / 'src/state/__init__.py'
        path.write_text(f'open({str(marker)!r}, "w").write("bad")' + chr(10), encoding='utf-8')
        self.f.pins['state/__init__.py'] = hashlib.sha256(path.read_bytes()).hexdigest()
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        with self.assertRaises(ClosedError):
            await h.open()
        self.assertFalse(marker.exists())
        self.assertTrue(h.closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_source_pin_mismatch_no_import_effects_clean_failure(self):
        marker = self.f.root / 'MUST_NOT_EXIST'
        (self.f.reference / 'src/prompts.py').write_text(
            f'open({str(marker)!r}, "w").write("bad")\n', encoding="utf-8")
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        with self.assertRaises(ClosedError) as caught: await h.open()
        self.assertIsNone(caught.exception.__context__)
        self.assertFalse(marker.exists())
        self.assertTrue(h.closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_path_escape_rejected(self):
        with self.assertRaises(ClosedError):
            ClosedConfig.from_dict(self.f.config(artifact_root=str(self.f.artifacts / '..' / 'outside')))
        self.f.binding.write_text(json.dumps(dict(role='linux-test',
            mario_reference_root=str(self.f.reference / '..' / 'reference'),
            remote_artifact_root=str(self.f.artifacts))), encoding="utf-8")
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        with self.assertRaises(ClosedError): await h.open()
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_real_original_task_separate_no_probe_and_cleanup(self):
        bodies = []
        async def handler(request):
            bodies.append(await request.json())
            return web.json_response(envelope(reply(target='Script_4')))
        h = await self.real(handler)
        job = op(h)
        r = await h.execute(job)
        self.assertEqual(r.status, 'jumped')
        self.assertEqual((h.real_requests, h.mock_requests, len(bodies)), (1, 0, 1))
        self.assertEqual(bodies[0]['model'], 'synthetic-served-alias')
        messages = bodies[0]['messages']
        self.assertIn(PRIVATE, messages[0]['content'])
        self.assertEqual(json.loads(messages[1]['content'])['task'], job.task)
        self.assertFalse(bodies[0]['stream'])
        self.assertNotIn(PRIVATE, json.dumps(r.metadata()))
        await h.close()
        self.assertTrue(h.http_closed)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_duplicate_inflight_one_request_same_receipt(self):
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def handler(request):
            calls.append(1); started.set(); await release.wait()
            return web.json_response(envelope())
        h = await self.real(handler)
        job = op(h)
        first = asyncio.create_task(h.execute(job))
        await asyncio.wait_for(started.wait(), 5)
        second = asyncio.create_task(h.execute(job))
        release.set()
        a, b = await asyncio.gather(first, second)
        self.assertIs(a, b)
        self.assertEqual(len(calls), 1)

    async def test_correction_after_dispatch_prevents_apply_release(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def handler(request):
            started.set(); await release.wait()
            return web.json_response(envelope(reply(target='Script_4')))
        h = await self.real(handler)
        job = op(h)
        task = asyncio.create_task(h.execute(job))
        await asyncio.wait_for(started.wait(), 5)
        h.set_scope('corrected', 2)
        release.set()
        r = await task
        self.assertEqual((r.status, h.revision, h.current_script), ('fenced', 0, 'Script_1'))
        with self.assertRaises(ClosedError): h.release(job)

    async def test_release_scope_cannot_resurrect(self):
        h = await self.open()
        job = op(h)
        await h.execute(job)
        h.set_scope('new', 2)
        with self.assertRaises(ClosedError): h.release(job)
        with self.assertRaises(ClosedError): h.set_scope('input1', 1)

    async def test_cancel_joins_worker_http_no_retry_duplicate_unknown(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def handler(request):
            started.set(); await release.wait()
            return web.json_response(envelope())
        h = await self.real(handler)
        job = op(h)
        task = asyncio.create_task(h.execute(job))
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        release.set()
        self.assertTrue(h.closed)
        self.assertTrue(h.http_closed)
        self.assertIsNotNone(h.worker_returncode)
        receipt = await h.execute(job)
        self.assertEqual(receipt.status, 'outcome_unknown')
        self.assertEqual(receipt.metadata()['planner_diagnostic'],
                         dict(stage='post', failure_category='cancelled'))
        self.assertEqual(h.real_requests, 1)

    async def test_nullable_or_empty_optional_tool_metadata_is_not_a_call(self):
        # OpenAI-compatible envelopes may carry these absent-value fields.
        for tool_calls in (None, []):
            async def handler(request):
                return web.json_response(envelope(message={
                    'tool_calls': tool_calls, 'function_call': None, 'refusal': None}))
            h = await self.real(handler)
            receipt = await h.execute(op(h))
            self.assertEqual((receipt.status, h.revision), ('no_action', 0))
            self.assertEqual((h.real_requests, h.mock_requests), (1, 0))
            await h.close()

    async def test_rejection_diagnostics_are_bounded_and_payload_free(self):
        cases = [
            ('http_status', 401, 'text/plain', PRIVATE, None),
            ('content_type', 200, 'text/plain', PRIVATE, None),
            ('response_json', 200, 'application/json', '{' + PRIVATE, None),
            ('envelope_choices', 200, 'application/json', json.dumps({'choices': []}), None),
            ('finish_reason', 200, 'application/json', json.dumps(envelope(finish='length')), 'length'),
            ('envelope_message', 200, 'application/json', json.dumps(envelope(
                message={'tool_calls': [{'private': PRIVATE}]})), 'stop'),
            ('reply_validation', 200, 'application/json', json.dumps(envelope(
                json.dumps({'response': PRIVATE, 'actions': [{'skill': 'denied', 'params': {}}]}))), 'stop'),
        ]
        for stage, status, content_type, body, finish in cases:
            with self.subTest(stage=stage):
                async def handler(request):
                    return web.Response(status=status, text=body, content_type=content_type)
                h = await self.real(handler)
                job = op(h)
                receipt = await h.execute(job)
                metadata = receipt.metadata()
                diagnostic = metadata['planner_diagnostic']
                self.assertEqual(receipt.status, 'rejected')
                self.assertEqual(diagnostic['stage'], stage)
                self.assertEqual(diagnostic['http_status'], status)
                self.assertNotIn('failure_category', diagnostic)
                if finish is not None:
                    self.assertEqual(diagnostic['finish_reason'], finish)
                self.assertNotIn(PRIVATE, json.dumps(metadata))
                self.assertEqual((h.real_requests, h.mock_requests), (1, 0))
                diagnostic['stage'] = 'caller-mutation'
                self.assertEqual(receipt.metadata()['planner_diagnostic']['stage'], stage)
                self.assertIs(await h.execute(job), receipt)
                await h.close()

    async def test_post_failure_categories_are_fixed_private_and_never_retry(self):
        class UnprintableError(Exception):
            def __str__(self):
                raise AssertionError('Exception text must not be inspected')

            def __repr__(self):
                raise AssertionError('Exception repr must not be inspected')

        # Even exception class names are not receipt data.
        private_error = type(PRIVATE, (UnprintableError,), {})
        cases = [
            (TimeoutError(PRIVATE), 'timeout'),
            (aiohttp.ServerTimeoutError(PRIVATE), 'timeout'),
            (aiohttp.ClientConnectorCertificateError(None, ssl.CertificateError(PRIVATE)), 'tls_error'),
            (aiohttp.ClientSSLError(None, OSError(PRIVATE)), 'tls_error'),
            (aiohttp.ServerFingerprintMismatch(b'private', b'private', PRIVATE, 1), 'tls_error'),
            (aiohttp.ClientConnectionError(PRIVATE), 'connection_error'),
            (aiohttp.ServerDisconnectedError(PRIVATE), 'connection_error'),
            (aiohttp.ClientPayloadError(PRIVATE), 'payload_error'),
            (aiohttp.ClientError(PRIVATE), 'client_error'),
            (private_error(PRIVATE), 'unexpected_error'),
        ]
        for error, category in cases:
            with self.subTest(category=category):
                async def handler(request):
                    self.fail('Patched POST must not reach a server')
                h = await self.real(handler)
                job = op(h)
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.object(h._client, 'post', side_effect=error) as post:
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        receipt = await h.execute(job)
                    self.assertEqual(post.call_count, 1)
                self.assertEqual(receipt.metadata()['planner_diagnostic'],
                                 dict(stage='post', failure_category=category))
                self.assertEqual((receipt.status, h.revision, receipt.revision_after,
                                  h.real_requests, h.mock_requests),
                                 ('outcome_unknown', 0, None, 1, 0))
                self.assertEqual((stdout.getvalue(), stderr.getvalue()), ('', ''))
                self.assertNotIn(PRIVATE, json.dumps(receipt.metadata()))
                self.assertTrue(h.closed)
                self.assertTrue(h.http_closed)
                self.assertIsNotNone(h.worker_returncode)
                self.assertIs(await h.execute(job), receipt)
                with self.assertRaises(ClosedError):
                    h.release(job)
                copy = receipt.metadata()['planner_diagnostic']
                copy['failure_category'] = PRIVATE
                self.assertEqual(receipt.metadata()['planner_diagnostic']['failure_category'], category)

    async def test_response_payload_failure_preserves_observed_http_metadata(self):
        class BrokenContent:
            async def iter_chunked(self, size):
                raise aiohttp.ClientPayloadError(PRIVATE)
                yield b''

        @asynccontextmanager
        async def broken_response():
            yield SimpleNamespace(status=200, content_type='application/json',
                                  content_length=None, content=BrokenContent())

        async def handler(request):
            self.fail('Patched POST must not reach a server')
        h = await self.real(handler)
        job = op(h)
        with patch.object(h._client, 'post', return_value=broken_response()) as post:
            receipt = await h.execute(job)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(receipt.metadata()['planner_diagnostic'], dict(
            stage='response_size', http_status=200, content_type='application/json',
            failure_category='payload_error'))
        self.assertEqual((receipt.status, h.revision, h.real_requests, h.mock_requests),
                         ('outcome_unknown', 0, 1, 0))
        self.assertNotIn(PRIVATE, json.dumps(receipt.metadata()))
        self.assertTrue(h.closed)
        self.assertTrue(h.http_closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertIs(await h.execute(job), receipt)

    async def test_preparation_failure_is_not_labelled_as_planner_failure(self):
        h = await self.open()
        with patch.object(h, '_rpc', side_effect=TimeoutError(PRIVATE)):
            receipt = await h.execute(op(h))
        self.assertEqual(receipt.status, 'outcome_unknown')
        self.assertEqual(receipt.metadata()['planner_diagnostic'], {})
        self.assertEqual((h.real_requests, h.mock_requests), (0, 0))
        self.assertTrue(h.closed)

    async def test_malformed_http_envelopes_no_retry_or_fallback(self):
        variants = [envelope(finish='length'),
                    envelope(message={'tool_calls': [{'id': 'synthetic-call', 'type': 'function'}]}),
                    envelope(message={'tool_calls': {}}),
                    envelope(message={'function_call': {'name': 'synthetic-denied'}}),
                    {'choices': []}, envelope(message={'refusal': 'SYNTHETIC'}),
                    dict(choices=envelope()['choices'] * 2)]
        for body in variants:
            async def handler(request): return web.json_response(body)
            h = await self.real(handler)
            job = op(h)
            r = await h.execute(job)
            self.assertEqual((r.status, h.revision, h.real_requests, h.mock_requests),
                             ('rejected', 0, 1, 0))
            self.assertIs(await h.execute(job), r)
            await h.close()

    async def test_disconnect_unknown_no_retry_or_fallback(self):
        async def handler(request):
            request.transport.close()
            return web.Response()
        h = await self.real(handler)
        job = op(h)
        r = await h.execute(job)
        self.assertEqual((r.status, h.real_requests, h.mock_requests), ('outcome_unknown', 1, 0))
        self.assertIs(await h.execute(job), r)
        self.assertEqual(r.metadata()['planner_diagnostic'],
                         dict(stage='post', failure_category='connection_error'))
        self.assertTrue(h.closed)

    async def test_deadline_after_reply_fenced_with_controlled_clock(self):
        async def handler(request): return web.json_response(envelope(reply(target='Script_4')))
        h = await self.real(handler)
        job = op(h)
        original = h._complete
        async def expire(*args):
            value = await original(*args)
            h._now = lambda: job.deadline + 1
            return value
        h._complete = expire
        r = await h.execute(job)
        self.assertEqual((r.status, h.revision), ('fenced', 0))

    async def test_budget_exhaustion_before_network(self):
        calls = []
        async def handler(request): calls.append(1); return web.json_response(envelope())
        h = await self.real(handler)
        for n in range(2): await h.execute(op(h, identity=f'op{n}'))
        with self.assertRaises(ClosedError): await h.execute(op(h, identity='over'))
        self.assertEqual(len(calls), 2)

    async def test_cli_run_metadata_only_and_strict_config_json(self):
        config = self.f.root / 'config.json'
        config.write_text(json.dumps(self.f.config(mock_reply=reply(target='Script_4'))), encoding="utf-8")
        request = self.f.root / 'request.json'
        request.write_text(json.dumps(dict(schema='sophon.mario-closed.request.v1',
            input_id='input1', generation=1, operation_id='op1', expected_revision=0,
            original_input=PRIVATE, task='synthetic task', deadline_s=5)), encoding="utf-8")
        command = [sys.executable, '-I', '-B', str(CLI), '--run', '--config', str(config),
                   '--request', str(request)]
        result = await asyncio.to_thread(subprocess.run, command, capture_output=True, timeout=15, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['schema'], 'sophon.mario-closed.receipt.v1')
        self.assertEqual(report['status'], 'jumped')
        self.assertNotIn(PRIVATE.encode(), result.stdout + result.stderr)
        config.write_text('{"schema":"x","schema":"y"}', encoding="utf-8")
        result = await asyncio.to_thread(subprocess.run, command, capture_output=True, timeout=10, cwd=ROOT)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b'')
        self.assertNotIn(PRIVATE.encode(), result.stderr)

    async def test_cli_transport_failure_is_safe_json_and_exit_one(self):
        calls = []
        async def handler(request):
            calls.append(1)
            request.transport.close()
            return web.Response()
        h = await self.real(handler)
        # Borrow only the loopback fixture configuration; the CLI owns its own
        # worker/HTTP lifetime and must report cleanup in machine-readable JSON.
        config = self.f.root / 'transport-config.json'
        config.write_text(json.dumps(self.f.real(h._url)), encoding="utf-8")
        await h.close()
        request = self.f.root / 'transport-request.json'
        request.write_text(json.dumps(dict(schema='sophon.mario-closed.request.v1',
            input_id='input1', generation=1, operation_id='op1', expected_revision=0,
            original_input=PRIVATE, task='synthetic task', deadline_s=5)), encoding="utf-8")
        result = await asyncio.to_thread(subprocess.run,
            [sys.executable, '-I', '-B', str(CLI), '--run', '--config', str(config),
             '--request', str(request)], capture_output=True, timeout=15, cwd=ROOT)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, b'')
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'outcome_unknown')
        self.assertEqual(report['planner_diagnostic'],
                         dict(stage='post', failure_category='connection_error'))
        self.assertEqual((report['real_requests'], report['mock_requests'], len(calls)), (1, 0, 1))
        self.assertIsNone(report['revision_after'])
        self.assertIsNone(report['script_jump_applied'])
        self.assertTrue(report['worker_joined'])
        self.assertTrue(report['http_closed'])
        self.assertNotIn(PRIVATE.encode(), result.stdout)

    async def test_http_status_redirect_bad_json_and_oversize_never_retry(self):
        for kind in ['auth', 'redirect', 'json', 'duplicate', 'oversize', 'wrong_model']:
            calls = []
            async def handler(request):
                calls.append(1)
                if kind == 'auth': return web.Response(status=401)
                if kind == 'redirect': return web.Response(status=307, headers={'Location': '/must-not-follow'})
                if kind == 'json': return web.Response(text='malformed', content_type='application/json')
                if kind == 'duplicate':
                    return web.Response(text='{"choices":[],"choices":[]}', content_type='application/json')
                if kind == 'oversize':
                    return web.Response(body=b'x' * 65537, content_type='application/json')
                return web.json_response(envelope(model='wrong-model'))
            with self.subTest(kind=kind):
                h = await self.real(handler)
                job = op(h)
                r = await h.execute(job)
                self.assertEqual((r.status, h.revision, len(calls), h.mock_requests), ('rejected', 0, 1, 0))
                self.assertIs(await h.execute(job), r)
                await h.close()

    async def test_request_timeout_unknown_joins_resources(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def handler(request):
            started.set(); await release.wait()
            return web.json_response(envelope())
        h = await self.real(handler)
        job = op(h)
        deadline_owner = asyncio.timeout(5)
        h._operation_timeout = lambda _: deadline_owner
        task = asyncio.create_task(h.execute(job))
        await asyncio.wait_for(started.wait(), 5)
        deadline_owner.reschedule(asyncio.get_running_loop().time())
        r = await task
        release.set()
        self.assertEqual((r.status, h.real_requests, h.mock_requests), ('outcome_unknown', 1, 0))
        self.assertEqual(r.metadata()['planner_diagnostic'],
                         dict(stage='post', failure_category='timeout'))
        self.assertTrue(h.closed)
        self.assertTrue(h.http_closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertIs(await h.execute(job), r)

    async def test_worker_exit_unknown_no_retry(self):
        h = await self.open()
        h._process.kill()
        await h._process.wait()
        job = op(h)
        r = await h.execute(job)
        self.assertEqual((r.status, h.mock_requests), ('outcome_unknown', 0))
        self.assertIs(await h.execute(job), r)
        self.assertTrue(h.closed)

    async def test_close_cancels_and_joins_active_request(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def handler(request):
            started.set(); await release.wait()
            return web.json_response(envelope(reply(target='Script_4')))
        h = await self.real(handler)
        job = op(h)
        task = asyncio.create_task(h.execute(job))
        await asyncio.wait_for(started.wait(), 5)
        await h.close()
        with self.assertRaises(asyncio.CancelledError): await task
        release.set()
        self.assertEqual(h.revision, 0)
        self.assertTrue(h.http_closed)
        self.assertIsNotNone(h.worker_returncode)

    async def test_open_cancelled_after_spawn_joins_worker(self):
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        started, release = asyncio.Event(), asyncio.Event()
        original = h._rpc
        async def pause(*args, **kwargs):
            started.set(); await release.wait()
            return await original(*args, **kwargs)
        h._rpc = pause
        task = asyncio.create_task(h.open())
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(h.closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_changed_binding_stops_before_post(self):
        calls = []
        async def handler(request): calls.append(1); return web.json_response(envelope())
        h = await self.real(handler)
        self.f.planner.write_text('{}', encoding="utf-8")
        r = await h.execute(op(h))
        self.assertNotIn(r.status, ('jumped', 'no_action'))
        self.assertEqual((calls, h.real_requests, h.revision), ([], 0, 0))

    async def test_wrong_planner_server_binding_no_worker_or_post(self):
        d = self.f.real('http://127.0.0.1:1/v1')
        value = json.loads(self.f.planner.read_text(encoding="utf-8"))
        other = self.f.root / 'other.json'
        other.write_text('{}', encoding="utf-8")
        value['server_session_config'] = str(other)
        self.f.planner.write_text(json.dumps(value), encoding="utf-8")
        h = ClosedHarness(ClosedConfig.from_dict(d))
        with self.assertRaises(ClosedError): await h.open()
        self.assertEqual(h.real_requests, 0)
        self.assertIsNone(h.worker_returncode)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_wrong_path_kind_no_reference_import(self):
        (self.f.reference / 'src/prompts.py').unlink()
        (self.f.reference / 'src/prompts.py').mkdir()
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        with self.assertRaises(ClosedError): await h.open()
        self.assertTrue(h.closed)
        self.assertIsNotNone(h.worker_returncode)

    async def test_release_deadline_and_revision_are_independent(self):
        h = await self.open()
        job = op(h)
        await h.execute(job)
        h._now = lambda: job.deadline + 1
        with self.assertRaises(ClosedError): h.release(job)
        h._now = __import__('time').monotonic
        h.revision += 1  # controlled caller-side stale-state seam, NOT reference proof
        with self.assertRaises(ClosedError): h.release(job)

    async def test_denied_reverse_edge_and_receipt_survives_correction(self):
        h = await self.open(initial_script='Script_4', mock_reply=reply(target='Script_1'))
        r = await h.execute(op(h))
        self.assertEqual((r.status, h.current_script, h.revision), ('rejected', 'Script_4', 0))
        await h.close()
        h = await self.open(mock_reply=reply(target='Script_4'))
        job = op(h)
        r = await h.execute(job)
        h.set_scope('corrected', 2)
        self.assertIs(await h.execute(job), r)
        self.assertEqual((r.status, r.revision_after), ('jumped', 1))
        with self.assertRaises(ClosedError): h.release(job)

    async def test_artifact_outside_binding_and_link_guard(self):
        outside = self.f.root / 'outside'
        outside.mkdir()
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config(artifact_root=str(outside))))
        with self.assertRaises(ClosedError): await h.open()
        self.assertFalse(list(outside.iterdir()))
        from live.sophon_live.mario_closed_worker import safe_path
        # Controlled path-guard seam; not an OS junction/symlink integration test.
        with patch.object(Path, 'is_symlink', return_value=True):
            with self.assertRaises(ClosedError): safe_path(str(self.f.reference), 'dir')

    async def test_cli_invalid_request_has_no_worker_or_artifact_effect(self):
        config = self.f.root / 'config.json'
        config.write_text(json.dumps(self.f.config()), encoding="utf-8")
        request = self.f.root / 'request.json'
        request.write_text(json.dumps(dict(schema='sophon.mario-closed.request.v1',
            input_id='input1', generation=True, operation_id='op1', expected_revision=0,
            original_input=PRIVATE, task='synthetic task', deadline_s=5)), encoding="utf-8")
        result = await asyncio.to_thread(subprocess.run,
            [sys.executable, '-I', '-B', str(CLI), '--run', '--config', str(config),
             '--request', str(request)], capture_output=True, timeout=15, cwd=ROOT)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b'')
        self.assertNotIn(PRIVATE.encode(), result.stderr)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_close_owns_and_joins_in_progress_open(self):
        h = ClosedHarness(ClosedConfig.from_dict(self.f.config()))
        started = asyncio.Event()
        original = h._rpc
        async def pause(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()  # cancelled/joined by the bounded test
            return await original(*args, **kwargs)
        h._rpc = pause
        task = asyncio.create_task(h.open())
        await asyncio.wait_for(started.wait(), 5)
        await asyncio.wait_for(h.close(), 5)
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertTrue(h.closed)
        self.assertIsNotNone(h.worker_returncode)
        self.assertEqual(list(self.f.artifacts.iterdir()), [])

    async def test_apply_ack_loss_is_unknown_not_rollback_or_retry(self):
        h = await self.open(mock_reply=reply(target='Script_4'))
        original = h._rpc
        applied = []
        async def lose_ack(command, **fields):
            result = await original(command, **fields)
            if command == 'apply':
                applied.append(result)
                h._process.kill()
                await h._process.wait()
                raise OSError('SYNTHETIC lost acknowledgement')
            return result
        h._rpc = lose_ack
        job = op(h)
        r = await h.execute(job)
        self.assertEqual(applied, [dict(current_script='Script_4', revision=1)])
        self.assertEqual(r.status, 'outcome_unknown')
        self.assertIsNone(r.revision_after)
        self.assertIsNone(r.metadata()['script_jump_applied'])
        self.assertTrue(r.metadata()['reply_validated'])
        self.assertIs(await h.execute(job), r)
        self.assertEqual((len(applied), h.mock_requests, h.real_requests), (1, 1, 0))
        self.assertTrue(h.closed)
        with self.assertRaises(ClosedError): h.release(job)
