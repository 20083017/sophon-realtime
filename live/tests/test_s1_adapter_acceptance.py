"""Real adapter/gateway acceptance with inert HTTP peers; never load a model."""
import asyncio
import io
import json
import logging
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import aiohttp
from aiohttp import web

from live.sophon_live.adapters import VllmOmniAdapter
from live.sophon_live.realtime import RealtimeSession


class Wire:
    def __init__(self): self.events=[]
    async def send(self, raw): self.events.append(json.loads(raw))
    async def close(self): pass


class AdapterAcceptanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_and_json_boolean_required_before_gateway_output_receipt(self):
        from live.sophon_live import realtime
        responses=[(200,b'{"ok":false}'),(200,b'{"ok":1}'),(200,b'{}'),
            (200,b'{"ok":true,"ok":false}'),(200,b'{"ok":true,"ok":true}'),
            (200,b'[]'),(200,b'{"ok":true,"extra":NaN}'),(200,b'PRIVATE invalid'),(200,b'\xff'),
            (200,b'{"ok":true}'+b' '*4096),(404,b'{"ok":true}'),(200,b'{"ok":true}')]
        received=[]
        async def result(request):
            received.append(await request.json())
            status,body=responses[len(received)-1]
            return web.Response(status=status,body=body)
        app=web.Application(); app.router.add_post('/bridge/{key}/result',result)
        runner=web.AppRunner(app,access_log=None); await runner.setup()
        await web.TCPSite(runner,'127.0.0.1',0).start()
        try:
            async with aiohttp.ClientSession() as http:
                adapter=VllmOmniAdapter('unused',f'http://127.0.0.1:{runner.addresses[0][1]}')
                adapter._http=http
                wire=Wire()
                gateway=RealtimeSession(wire,SimpleNamespace(),None,asyncio.Lock(),lambda a,*_:a,'synthetic')
                gateway.engine=adapter
                try:
                    with patch.object(realtime,'GROUND',False):
                        for index,(status,body) in enumerate(responses):
                            call='call_'+str(index)
                            await gateway._call(dict(call_id=call,name='synthetic',arguments={}))
                            await gateway.on_event(dict(type='conversation.item.create',item=dict(
                                type='function_call_output',call_id=call,output='SYNTHETIC exact output')))
                            self.assertFalse(any(e['type']=='conversation.item.created' and
                                e.get('item',{}).get('call_id')==call for e in wire.events))
                            await gateway.on_event(dict(type='response.create'))
                            receipts=[e for e in wire.events if e['type']=='conversation.item.created' and
                                e.get('item',{}).get('call_id')==call]
                            if index == len(responses)-1:
                                self.assertEqual(len(receipts),1)
                                self.assertEqual(receipts[0]['item']['output'],'SYNTHETIC exact output')
                            else:
                                self.assertEqual(receipts,[])
                                gateway.pending_outputs.clear()
                finally: await gateway.close()
            self.assertEqual(len(received),len(responses))
            self.assertTrue(all(v['speak'] is True for v in received))
        finally: await runner.cleanup()

    async def test_bounded_read_transport_failure_and_cancellation_no_retry_or_payload_log(self):
        reads=[]; posts=[]; closed=[]
        class Response:
            status=200
            def __init__(self): self.content=self
            async def __aenter__(self): return self
            async def __aexit__(self,*args): closed.append(True)
            async def readexactly(self,n):
                reads.append(n)
                raise asyncio.IncompleteReadError(b'{"ok":true}',n)
        def post(*args,**kwargs): posts.append(kwargs); return Response()
        adapter=VllmOmniAdapter('unused','unused'); adapter._http=SimpleNamespace(post=post)
        self.assertTrue(await adapter.tool_result('call','PRIVATE output'))
        self.assertEqual(reads,[4097]); self.assertEqual(len(closed),1)
        self.assertEqual(posts[0]['timeout'].total,10)
        log=io.StringIO(); handler=logging.StreamHandler(log)
        logger=logging.getLogger('sophon_live.adapter'); logger.addHandler(handler)
        try:
            for failure in (OSError('PRIVATE transport'),asyncio.TimeoutError('PRIVATE timeout'),
                            asyncio.CancelledError()):
                with patch.object(Response,'readexactly',side_effect=failure):
                    if isinstance(failure,asyncio.CancelledError):
                        with self.assertRaises(asyncio.CancelledError):
                            await adapter.tool_result('call','PRIVATE output')
                    else: self.assertFalse(await adapter.tool_result('call','PRIVATE output'))
        finally: logger.removeHandler(handler)
        self.assertEqual(len(posts),4); self.assertEqual(len(closed),4)
        self.assertNotIn('PRIVATE',log.getvalue())
