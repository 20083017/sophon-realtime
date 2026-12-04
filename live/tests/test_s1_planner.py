"""Strict route-local JSON and synthetic loopback HTTP, never a model API."""
import asyncio
from dataclasses import FrozenInstanceError
import io
import json
from contextlib import redirect_stdout, redirect_stderr
import unittest

from aiohttp import web
from live.sophon_live.s1_core import S1Error
from live.sophon_live.s1_planner import (
    HttpPlanner, PlannerError, PlannerRequest, parse_planner_outcome,
)


def request():
    return PlannerRequest('SYNTHETIC model task', 'SYNTHETIC original input',
                          '{"current_script":"Script_1"}', (), 1, 2, 'Fictional policy.')


def envelope(content='{"type":"FINAL","response":"Synthetic answer."}'):
    return {'model': 'synthetic-model', 'object': 'chat.completion', 'choices': [
        {'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': content}}]}


class PlannerParserTests(unittest.TestCase):
    def test_tagged_outcomes_are_immutable_and_preserve_payload_unicode(self):
        final = parse_planner_outcome('{"type":"FINAL","response":"虚构：自然语言；不改写。"}')
        self.assertEqual(final.response.encode('utf-8'), '虚构：自然语言；不改写。'.encode('utf-8'))
        with self.assertRaises(FrozenInstanceError):
            final.response = 'changed'
        self.assertEqual(parse_planner_outcome('{"type":"SWITCH","target_script":"Script_4"}').kind, 'SWITCH')
        skill = parse_planner_outcome('{"type":"SKILL","skill":"vehicle_query","params":{"vehicle_id":"DEMO_CAR"}}')
        self.assertEqual(json.loads(skill.params_json), {'vehicle_id': 'DEMO_CAR'})
        self.assertEqual(ord(':'), 0x3A)
        self.assertEqual(':'.encode('utf-8'), b'\x3a')
        self.assertNotEqual('：'.encode('utf-8'), b'\x3a')

    def test_exact_fields_and_types_reject_without_raw_error_context(self):
        private = 'PRIVATE_SYNTHETIC_MALFORMED_BODY'
        cases = [private, '', None, {}, '[]', 'null', '{',
                 '{"type":"FINAL","response":"x","actions":[]}',
                 '{"type":"FINAL","response":null}', '{"type":"FINAL","response":""}',
                 '{"type":"final","response":"x"}', '{"type":"FINAL"}',
                 '{"type":"FINAL","type":"FINAL","response":"x"}',
                 '{"type"："FINAL","response":"x"}',
                 '{"type":"FINAL"，"response":"x"}',
                 '{"type":"SKILL","skill":"vehicle_query","params":[]}',
                 '{"type":"SKILL","skill":"vehicle_query","params":{"x":1,"x":1}}',
                 '{"type":"SWITCH","target_script":false}',
                 '{"type":"SWITCH","target_script":"Script_4","response":""}',
                 '{"type":"FINAL","response":"<tool_call>private</tool_call>"}',
                 '```json\n{"type":"FINAL","response":"x"}\n```',
                 '{"type":"FINAL","response":"{serialized tool syntax}"}',
                 '{"type":"FINAL","response":"x"} trailing',
                 '{"type":"SKILL","skill":"vehicle_query","params":{"x":NaN}}']
        for content in cases:
            with self.subTest(kind=type(content).__name__), self.assertRaises(S1Error) as caught:
                parse_planner_outcome(content)
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.__cause__)
            self.assertNotIn(private, str(caught.exception))

    def test_endpoint_and_budget_validation_are_explicit_and_inert(self):
        bad = ['http://@127.0.0.1:1', 'http://127.0.0.1:1/v2', 'http://127.0.0.1:1/v1//',
               'http://127.0.0.1:1?x=1', 'http://127.0.0.1:1?', 'http://127.0.0.1:1#', 'http://127.0.0.1:1/#x', 'http://127.0.0.1',
               'http://localhost:1', 'file:///v1', 'http://127.0.0.1:99999',
               'http://127.0.0.1:1/%76%31', ' http://127.0.0.1:1', None]
        for url in bad:
            with self.subTest(url=url), self.assertRaises(S1Error) as caught:
                HttpPlanner(url, 'synthetic-model', request_limit=1)
            self.assertIsNone(caught.exception.__context__)
        for model in ('', '../model', 'model//id', 'model?x', 'model\nprivate'):
            with self.subTest(model=model), self.assertRaises(S1Error):
                HttpPlanner('http://127.0.0.1:1', model, request_limit=1)
        for limit in (0, 4, True, 1.5):
            with self.assertRaises(S1Error):
                HttpPlanner('http://127.0.0.1:1', 'synthetic-model', request_limit=limit)


class HttpPlannerTests(unittest.IsolatedAsyncioTestCase):
    async def start_server(self, handler):
        app = web.Application()
        app.router.add_post('/v1/chat/completions', handler)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=.1)
        await runner.setup()
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        self.addAsyncCleanup(runner.cleanup)
        port = site._server.sockets[0].getsockname()[1]
        return 'http://127.0.0.1:' + str(port)

    async def client(self, url, **kwargs):
        planner = HttpPlanner(url, 'synthetic-model', request_limit=kwargs.pop('request_limit', 1), **kwargs)
        self.addAsyncCleanup(planner.close)
        await planner.open()
        return planner

    async def test_explicit_open_strict_request_and_one_post_no_retry(self):
        seen = []
        async def handler(req):
            seen.append(await req.json())
            return web.json_response(envelope())
        url = await self.start_server(handler)
        p = HttpPlanner(url, 'synthetic-model', request_limit=1)
        self.addAsyncCleanup(p.close)
        self.assertEqual(p.stats()['attempts'], 0)
        with self.assertRaises(S1Error):
            await p.complete(request())
        self.assertEqual(seen, [])
        await p.open()
        self.assertIs(await p.open(), p)
        result = await p.complete(request())
        self.assertEqual(parse_planner_outcome(result).kind, 'FINAL')
        self.assertEqual(len(seen), 1)
        self.assertFalse(seen[0]['stream'])
        self.assertEqual(seen[0]['max_tokens'], 768)
        self.assertEqual(seen[0]['n'], 1)
        user = json.loads(seen[0]['messages'][1]['content'])
        self.assertNotEqual(user['task'], user['original_input'])
        with self.assertRaises(S1Error) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_budget')
        self.assertEqual(p.stats()['attempts'], 1)
        self.assertEqual(p.stats()['completed'], 1)
        self.assertNotIn('127.0.0.1', json.dumps(p.stats()))
        stats = p.stats()
        self.assertNotIn('elapsed_s', stats)
        self.assertGreaterEqual(stats['http_request_active_total_ms'], 0)
        self.assertEqual(stats['clock_domain'], 'backend_monotonic')
        self.assertTrue(stats['clock_origin'].startswith('planner_process_'))
        self.assertEqual(stats['boundary'], 'planner_stats_snapshot')
        self.assertTrue(stats['ts_utc'].endswith('+00:00'))
        self.assertIsInstance(stats['mono_ms'], (int, float))
        self.assertFalse(stats['trace_complete'])
        await p.close()
        await p.close()
        with self.assertRaises(S1Error):
            await p.open()

    async def test_strict_envelope_rejection_matrix(self):
        cases = []
        obj = envelope(); obj['choices'] = []; cases.append(obj)
        obj = envelope(); obj['choices'] *= 2; cases.append(obj)
        obj = envelope(); obj['choices'][0]['finish_reason'] = 'length'; cases.append(obj)
        obj = envelope(); obj['choices'][0]['index'] = False; cases.append(obj)
        obj = envelope(); obj['choices'][0]['message']['tool_calls'] = []; cases.append(obj)
        obj = envelope(); obj['choices'][0]['message']['function_call'] = None; cases.append(obj)
        obj = envelope(); obj['choices'][0]['message']['refusal'] = 'PRIVATE_SYNTHETIC'; cases.append(obj)
        obj = envelope(); obj['model'] = 'wrong'; cases.append(obj)
        obj = envelope(); obj['error'] = 'PRIVATE_SYNTHETIC'; cases.append(obj)
        cases.extend([[], {'choices': None}, envelope('{"type":"FINAL","response":""}')])
        current = [None]
        calls = []
        async def handler(req):
            calls.append(1)
            return web.json_response(current[0])
        url = await self.start_server(handler)
        for obj in cases:
            current[0] = obj
            p = await self.client(url)
            with self.subTest(case=len(calls)), self.assertRaises(PlannerError) as caught:
                await p.complete(request())
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.__cause__)
            self.assertNotIn('PRIVATE_SYNTHETIC', str(caught.exception))
            self.assertEqual(p.stats()['attempts'], 1)
            self.assertEqual(p.stats()['rejected'], 1)
            self.assertEqual(p.stats()['completed'], 0)
            await p.close()
        self.assertEqual(len(calls), len(cases))

    async def test_http_status_mime_malformed_and_duplicate_json(self):
        current = [web.Response(status=503, text='PRIVATE_SYNTHETIC_BODY')]
        async def handler(req):
            return current[0]
        url = await self.start_server(handler)
        fixtures = [web.Response(status=503, text='PRIVATE_SYNTHETIC_BODY'),
                    web.Response(text='PRIVATE_SYNTHETIC_BODY', content_type='text/plain'),
                    web.Response(text='PRIVATE_SYNTHETIC_BODY', content_type='application/json'),
                    web.Response(text='{"choices":[],"choices":[]}', content_type='application/json')]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            for response in fixtures:
                current[0] = response
                p = await self.client(url)
                with self.assertRaises(PlannerError) as caught:
                    await p.complete(request())
                self.assertNotIn('PRIVATE_SYNTHETIC_BODY', str(caught.exception))
                self.assertIsNone(caught.exception.__context__)
                self.assertEqual(p.stats()['attempts'], 1)
                await p.close()
        self.assertEqual(out.getvalue() + err.getvalue(), '')

    async def test_stream_size_cap_without_content_length(self):
        async def handler(req):
            response = web.StreamResponse(headers={'Content-Type': 'application/json'})
            await response.prepare(req)
            await response.write(b' ' * (HttpPlanner.RESPONSE_BYTES + 1))
            await response.write_eof()
            return response
        p = await self.client(await self.start_server(handler))
        with self.assertRaises(PlannerError) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_response_size')
        self.assertEqual(p.stats()['completed'], 0)
        self.assertEqual(p.stats()['attempts'], 1)

    async def test_content_length_cap(self):
        async def handler(req):
            return web.Response(body=b' ' * (HttpPlanner.RESPONSE_BYTES + 1), content_type='application/json')
        p = await self.client(await self.start_server(handler))
        with self.assertRaises(PlannerError) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_response_size')
        self.assertEqual(p.stats()['response_bytes'], 0)

    async def test_redirect_is_not_followed(self):
        async def handler(req):
            return web.Response(status=302, headers={'Location': '/forbidden'})
        p = await self.client(await self.start_server(handler))
        with self.assertRaises(PlannerError) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_http_status')
        self.assertEqual(p.stats()['attempts'], 1)

    async def test_timeout_is_unknown_and_cannot_repeat_with_spent_allowance(self):
        release, started = asyncio.Event(), asyncio.Event()
        self.addCleanup(release.set)
        calls = []
        async def handler(req):
            calls.append(1)
            started.set()
            await release.wait()
            return web.json_response(envelope())
        p = await self.client(await self.start_server(handler), timeout_s=1)
        task = asyncio.create_task(p.complete(request()))
        await asyncio.wait_for(started.wait(), 2)
        with self.assertRaises(PlannerError) as caught:
            await task
        self.assertTrue(caught.exception.outcome_unknown)
        self.assertIsNone(caught.exception.__context__)
        self.assertEqual(p.stats()['outcome_unknown'], 1)
        with self.assertRaises(S1Error):
            await p.complete(request())
        self.assertEqual(calls, [1])
        release.set()

    async def test_concurrency_cancel_and_close_join_http_work(self):
        started, release = asyncio.Event(), asyncio.Event()
        self.addCleanup(release.set)
        async def handler(req):
            started.set()
            await release.wait()
            return web.json_response(envelope())
        p = await self.client(await self.start_server(handler), request_limit=2)
        task = asyncio.create_task(p.complete(request()))
        await asyncio.wait_for(started.wait(), 2)
        with self.assertRaises(S1Error) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_busy')
        await p.close()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(p.stats()['pending'], 0)
        self.assertEqual(p.stats()['outcome_unknown'], 1)
        self.assertEqual(p.stats()['attempts'], 1)
        release.set()

    async def test_cancel_before_http_task_starts_is_counted_unknown(self):
        async def handler(req):
            return web.json_response(envelope())
        p = await self.client(await self.start_server(handler))
        caller = asyncio.create_task(p.complete(request()))
        # One scheduling turn admits the request, but has not run its HTTP task.
        await asyncio.sleep(0)
        await p.close()
        with self.assertRaises(asyncio.CancelledError):
            await caller
        self.assertEqual(p.stats()['attempts'], 1)
        self.assertEqual(p.stats()['outcome_unknown'], 1)
        self.assertEqual(p.stats()['pending'], 0)

    async def test_total_http_budget_is_separate_from_request_count(self):
        release = asyncio.Event()
        self.addCleanup(release.set)
        async def handler(req):
            await release.wait()
            return web.json_response(envelope())
        p = await self.client(await self.start_server(handler), request_limit=3, timeout_s=1, total_s=.02)
        with self.assertRaises(PlannerError) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_deadline')
        self.assertTrue(caught.exception.outcome_unknown)
        with self.assertRaises(S1Error) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_budget')
        self.assertEqual(p.stats()['attempts'], 1)
        release.set()

    async def test_refused_loopback_transport_has_no_payload_exception_context(self):
        import socket
        with socket.socket() as bound:
            bound.bind(('127.0.0.1', 0))
            port = bound.getsockname()[1]
        p = await self.client('http://127.0.0.1:' + str(port))
        with self.assertRaises(PlannerError) as caught:
            await p.complete(request())
        self.assertEqual(caught.exception.code, 'planner_transport')
        self.assertTrue(caught.exception.outcome_unknown)
        self.assertIsNone(caught.exception.__context__)
        self.assertIsNone(caught.exception.__cause__)
        self.assertNotIn(str(port), str(caught.exception))
        self.assertEqual(p.stats()['attempts'], 1)
        self.assertEqual(p.stats()['outcome_unknown'], 1)
