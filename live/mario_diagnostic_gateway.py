#!/usr/bin/env python3
"""One-shot diagnostic application gateway; forced owned HTTP MOCK, never Mario.

Offline by default. --serve binds a literal-loopback, port0 WebSocket.
The separate client may send only configured approved PCM and bounded zeros.
"""
from __future__ import annotations
import argparse
import asyncio
import copy
import json
import logging
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from live import mario_model_process as core
from live import mario_s2_process as s2

SCHEMA = 'sophon-dual-path-diagnostic-v1'
PATHS = {'s1': '/v1/realtime', 's2': '/v1/live/sessions'}


def validate_config(protocol, config):
    if protocol not in PATHS or (hasattr(config, 'realtime_url') != (protocol == 's1')):
        raise core.DiagnosticError('protocol-config-mismatch')
    config.validate()
    if config.mario_mode != 'mock':
        raise core.DiagnosticError('gateway-requires-forced-mock')
    core.private_path(config.fixture_wav)
    if config.fixture_receipt is not None:
        core.private_path(config.fixture_receipt)
    return config


def load_config(protocol, path, deployment_session=None):
    config = (core.Config if protocol == 's1' else s2.Config).load(path)
    validate_config(protocol, config)
    if not config.test_loopback:
        if deployment_session is None:
            raise core.DiagnosticError('selected-deployment-binding-required')
        binding = core.replay.parse_json(core.replay.read_bounded(
            core.private_path(deployment_session), 65536))
        field = 'realtime_ws_url' if protocol == 's1' else 'live_ws_url'
        url = config.realtime_url if protocol == 's1' else config.live_url
        if binding.get('role') != 'sophon-deployment' or binding.get(field) != url:
            raise core.DiagnosticError('selected-deployment-mismatch')
    return config


def event_summary(ev):
    """Only bounded protocol IDs/times; never PCM, payloads, headers or URLs."""
    summary = {'type': ev.get('type') if s2.safe_id(ev.get('type')) else 'invalid-type'}
    for key in ('event_id', 'session_id', 'delegation_id', 'client_event_id', 'call_id',
                'response_id', 'item_id', 'name'):
        if s2.safe_id(ev.get(key)):
            summary[key] = ev[key]
    for key in ('offset_ms', 'start_ms', 'end_ms', 'timestamp', 'audio_start_ms', 'audio_end_ms'):
        value = ev.get(key)
        if type(value) in (int, float) and 0 <= value < 2**63:
            summary[key] = value
    for key in ('session', 'response', 'delegation', 'item'):
        nested = ev.get(key)
        if type(nested) is dict:
            for name in ('id', 'call_id', 'name'):
                if s2.safe_id(nested.get(name)):
                    summary[key + '_' + name] = nested[name]
    return summary


def selected_handshake(ev):
    obj = ev.get('session')
    keys = ('id', 'object', 'status', 'model', 'audio', 'delegation', 'query_evidence',
            'store', 'tools', 'tool_choice', 'output_modalities')
    return dict(type=ev.get('type'), session=(
        {k: copy.deepcopy(obj[k]) for k in keys if k in obj} if type(obj) is dict else None))


class FrontendInput:
    """Exact ordered frames; not arbitrary audio or arbitrary upstream events."""
    def __init__(self, audio, tail_s):
        self.expected = list(core.fixture_chunks(audio, tail_s))
        self.index = 0
        self.ready = False
        self.eof = False
        self.queue = asyncio.Queue(maxsize=256)

    def accept(self, value):
        if not self.ready:
            raise core.DiagnosticError('frontend-pcm-before-handshake')
        if type(value) is bytes:
            if self.eof or self.index >= len(self.expected) or value != self.expected[self.index][0]:
                raise core.DiagnosticError('frontend-pcm-contract-mismatch')
            self.queue.put_nowait(self.expected[self.index])
            self.index += 1
        elif value == {'type': 'diagnostic.eof'} and not self.eof and self.index == len(self.expected):
            self.eof = True
            self.queue.put_nowait(None)
        else:
            raise core.DiagnosticError('frontend-invalid-eof-or-event')

    async def chunks(self):
        while True:
            value = await self.queue.get()
            if value is None:
                return
            yield value


async def serve(protocol, config, out):
    """Own one frontend, upstream and actual ephemeral-loopback HTTP mock."""
    from aiohttp import web, WSMsgType
    validate_config(protocol, config)
    audio = config.audio()
    out = core.private_path(out)
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    finished = asyncio.Event()
    used = False
    active = None
    ready = None
    listener = None
    front_closed = True

    async def handle(request):
        nonlocal used, active, front_closed
        if any(k in request.headers for k in ('Origin', 'Authorization', 'Cookie')) or request.query_string:
            return web.json_response({'error': 'frontend-headers-or-query-rejected'}, status=403)
        if used:
            return web.json_response({'error': 'frontend-already-claimed'}, status=409)
        ws = web.WebSocketResponse(max_msg_size=4801, compress=False, heartbeat=None)
        if not ws.can_prepare(request).ok:
            return web.Response(status=426)
        used = True
        await ws.prepare(request)
        front_closed = False
        core.write_exclusive(out / 'claim.json', dict(schema=SCHEMA, protocol=protocol,
            pid=os.getpid(), parent_pid=os.getppid(), claimed_unix_s=time.time(), execution_authority=False))
        source = FrontendInput(audio, config.tail_s)
        notices = asyncio.Queue(maxsize=4096)
        timeline, handshakes, recognized, proposals = [], [], [], []
        metadata_bytes = 0
        continuation_metadata = []
        returned_continuation_metadata = []
        result = None
        engine_result = None
        workers = []

        def observe(direction, ev):
            nonlocal metadata_bytes, engine_result
            if direction == 'closed':
                engine_result = ev
                return
            if direction == 'selected':
                if timeline and timeline[-1]['direction'] == 'incoming':
                    timeline[-1]['disposition'] = 'observed-by-coordinator'
                return
            if direction == 'ready':
                source.ready = True
                notices.put_nowait(dict(type='diagnostic.ready', protocol=protocol,
                    fixture=audio.info, tail_chunks=int(config.tail_s * 10),
                    handshake_validated=True, gateway_pid=os.getpid(),
                    identity=('loopback-test' if config.test_loopback else
                              'UNVERIFIED' if config.insecure_test_tls else 'strict-TLS')))
                return
            metadata = {k: v for k, v in ev.items() if k != 'audio' and not
                        (ev.get('type') in ('response.output_audio.delta', 'session.output_audio.delta') and k == 'delta')}
            metadata_bytes += len(json.dumps(metadata, ensure_ascii=True).encode('utf-8'))
            if metadata_bytes > 3 * 1024 * 1024 or len(timeline) >= 4096:
                raise core.DiagnosticError('diagnostic-metadata-limit')
            entry = dict(event_summary(ev), direction=direction,
                         elapsed_s=round(time.monotonic() - started, 6),
                         disposition='raw-before-engine-selection' if direction == 'incoming' else 'send-attempt')
            timeline.append(entry)
            notices.put_nowait(dict(type='diagnostic.event', event=dict(entry)))
            kind = ev.get('type')
            if direction == 'incoming':
                if kind == 'response.created':
                    obj = ev.get('response')
                    metadata = obj.get('metadata') if type(obj) is dict else None
                    if len(returned_continuation_metadata) < 16:
                        marker = metadata.get('diagnostic_correlation') if type(metadata) is dict else None
                        returned_continuation_metadata.append(dict(response_id=s2.safe_id(obj.get('id'))
                            if type(obj) is dict else None, diagnostic_correlation=s2.safe_id(marker)))
                if kind in ('session.created', 'session.updated', 'session.started'):
                    handshakes.append(selected_handshake(ev))
                if kind in ('conversation.item.input_audio_transcription.completed', 'session.input_transcript.delta'):
                    value = ev.get('transcript') if protocol == 's1' else ev.get('delta')
                    if (type(value) is str and len(value.encode('utf-8')) +
                            sum(len(x.encode('utf-8')) for x in recognized) <= 16384):
                        recognized.append(core.text(value, 16384))
                if kind == 'response.function_call_arguments.done' and len(proposals) < 2:
                    value = core.replay.parse_json(ev.get('arguments', ''))
                    if type(value) is dict and type(value.get('task')) is str:
                        proposals.append(core.text(value['task'], 4096))
                if kind == 'session.delegation.created' and len(proposals) < 2:
                    obj = ev.get('delegation')
                    if type(obj) is dict and type(obj.get('task')) is str:
                        proposals.append(core.text(obj['task'], 4096))
            elif kind == 'response.create':
                continuation_metadata.append(copy.deepcopy(ev.get('response', {}).get('metadata')))

        async def receive_front():
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    source.accept(msg.data)
                elif msg.type == WSMsgType.TEXT:
                    source.accept(core.replay.parse_json(msg.data))
                else:
                    break
            raise core.DiagnosticError('frontend-disconnected')

        async def publish_events():
            while True:
                item = await notices.get()
                try:
                    await asyncio.wait_for(ws.send_json(item), 5)
                finally:
                    notices.task_done()

        try:
            diagnostic = core.run_diagnostic if protocol == 's1' else s2.run_diagnostic
            active = asyncio.create_task(diagnostic(config, audio, input_source=source.chunks(),
                                                    event_observer=observe), name='gateway-engine')
            inbound = asyncio.create_task(receive_front(), name='frontend-input')
            publisher = asyncio.create_task(publish_events(), name='frontend-events')
            workers.extend((inbound, publisher))
            done, _ = await asyncio.wait([active, *workers], return_when=asyncio.FIRST_COMPLETED)
            # Frontend loss wins over simultaneous completion; never publish late results.
            for worker in workers:
                if worker in done:
                    worker.result()
                    raise core.DiagnosticError('frontend-ended')
            result = active.result()
            result.update(frontend_eof=source.eof, frontend_frames=source.index)
        except asyncio.CancelledError:
            result = dict(status='cancelled', error='frontend-or-lease-cancelled')
            raise
        except Exception as exc:
            result = dict(status='failed', error=(str(exc) if isinstance(exc, core.DiagnosticError)
                                                else 'frontend-or-engine-failure'))
        finally:
            if active is not None and not active.done():
                active.cancel()
            if active is not None:
                await asyncio.wait_for(asyncio.gather(active, return_exceptions=True), 15)
            if result is None:
                result = dict(status='failed', error='frontend-or-engine-failure')
            if engine_result is not None and engine_result is not result:
                # Cancellation still retains real engine/HTTP/socket cleanup evidence.
                terminal = result
                result = dict(engine_result)
                result.update(terminal)
            result.update(transport_schema=SCHEMA, protocol=protocol, gateway_pid=os.getpid(),
                parent_pid=os.getppid(), diagnostic_only=True, business_admission=False,
                native_attachment='UNVERIFIED', semantic_commit='UNVERIFIED', device_playback='UNVERIFIED',
                transport_timeline=timeline, observed_handshakes=handshakes,
                recognized_synthetic_transcripts=recognized, proposed_tasks=proposals,
                continuation_metadata=continuation_metadata,
                returned_continuation_metadata=returned_continuation_metadata,
                engine_task_closed=active is None or active.done())
            core.write_exclusive(out / 'result.json', result)
            try:
                if not ws.closed and active is not None and not active.cancelled():
                    await asyncio.wait_for(notices.join(), 5)
                    await asyncio.wait_for(ws.send_json(dict(type='diagnostic.result', protocol=protocol,
                        status=result['status'], error=result.get('error'),
                        gateway_pid=os.getpid(), diagnostic_only=True)), 5)
            except Exception:
                pass
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            await asyncio.wait_for(ws.close(), 5)
            front_closed = ws.closed
            finished.set()
        return ws

    app = web.Application(client_max_size=4800)
    app.router.add_get(PATHS[protocol], handle)
    logger = logging.Logger('diagnostic-frontend')
    logger.addHandler(logging.NullHandler())
    runner = web.AppRunner(app, access_log=None, logger=logger, shutdown_timeout=5, handler_cancellation=True)
    try:
        await runner.setup()
        listener = web.TCPSite(runner, '127.0.0.1', 0)
        await listener.start()
        ready = dict(schema=SCHEMA, protocol=protocol, host='127.0.0.1',
            port=listener._server.sockets[0].getsockname()[1], path=PATHS[protocol],
            pid=os.getpid(), parent_pid=os.getppid(), lease_s=config.lease_s,
            started_unix_s=time.time(), upstream_connections=0, execution_authority=False)
        core.write_exclusive(out / 'ready.json', ready)
        try:
            await asyncio.wait_for(finished.wait(), max(0, config.lease_s - (time.monotonic() - started)))
        except TimeoutError:
            pass
    finally:
        if listener is not None:
            await listener.stop()
        if active is not None and not active.done():
            active.cancel()
            await asyncio.wait_for(asyncio.gather(active, return_exceptions=True), 15)
        await runner.cleanup()
        front_closed = True  # AppRunner has now awaited all owned handlers/sockets.
        if ready is not None:
            path = core.replay.checked_path(out / 'ready.json')
            if core.replay.parse_json(core.replay.read_bounded(path, 4096)) == ready:
                path.unlink()
        core.write_exclusive(out / 'closed.json', dict(schema=SCHEMA, pid=os.getpid(),
            parent_pid=os.getppid(), protocol=protocol, frontend_claimed=used,
            listener_closed=True, frontend_closed=front_closed,
            cleanup_pending=int(active is not None and not active.done())))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--protocol', choices=tuple(PATHS))
    parser.add_argument('--config', help='private S1 v30 or S2 v18 config; forced mock required')
    parser.add_argument('--deployment-session', help='private selected binding; required unless test_loopback')
    parser.add_argument('--out', help='new private artifact directory; must not exist')
    args = parser.parse_args(argv)
    if not args.serve:
        if any((args.protocol, args.config, args.deployment_session, args.out)):
            parser.error('arguments require --serve; no network action performed')
        print(json.dumps(dict(schema=SCHEMA, status='offline', network_connections=0)))
        return 0
    if not all((args.protocol, args.config, args.out)):
        parser.error('--serve requires --protocol, --config and --out')
    try:
        config = load_config(args.protocol, args.config, args.deployment_session)
        asyncio.run(serve(args.protocol, config, args.out))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception:
        print('diagnostic-gateway: configuration, resource or process failure', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
