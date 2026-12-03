#!/usr/bin/env python3
"""Independent PCM-only diagnostic frontend. Offline unless --connect is explicit.

Never connects to Sophon/Mario, dispatches tools, or interprets proposals as ASR.
"""
from __future__ import annotations
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from live import mario_diagnostic_gateway as gateway
core = gateway.core


def ready_url(ready, protocol):
    if (type(ready) is not dict or ready.get('schema') != gateway.SCHEMA
            or ready.get('protocol') != protocol or ready.get('host') != '127.0.0.1'
            or ready.get('path') != gateway.PATHS[protocol]
            or type(ready.get('port')) is not int or not 0 < ready['port'] < 65536
            or any(type(ready.get(k)) is not int or ready[k] <= 0 for k in ('pid', 'parent_pid'))):
        raise core.DiagnosticError('invalid-gateway-ready')
    return f"ws://127.0.0.1:{ready['port']}{ready['path']}"


async def run(protocol, config, ready_path, out):
    gateway.validate_config(protocol, config)
    audio = config.audio()
    ready = core.replay.parse_json(core.replay.read_bounded(core.private_path(ready_path), 4096))
    url = ready_url(ready, protocol)
    out = core.private_path(out)
    out.mkdir(parents=True, exist_ok=False)
    core.write_exclusive(out / 'started.json', dict(schema=gateway.SCHEMA, pid=os.getpid(),
        parent_pid=os.getppid(), gateway_pid=ready['pid'], protocol=protocol))
    core.write_exclusive(out / 'gateway-ready.json', ready)
    result = dict(schema=gateway.SCHEMA, protocol=protocol, pid=os.getpid(),
        parent_pid=os.getppid(), gateway_pid=ready['pid'], status='failed', error=None,
        diagnostic_only=True, input_sent_bytes=0, tail_sent_bytes=0, eof_sent=False,
        tool_dispatches=0, websocket_closed=True, cleanup_pending=0, events=[])
    ws = sender = None
    started = time.monotonic()

    async def send_pcm():
        due = time.monotonic()
        for chunk, tail in core.fixture_chunks(audio, config.tail_s):
            await asyncio.wait_for(ws.send(chunk), 5)
            result['tail_sent_bytes' if tail else 'input_sent_bytes'] += len(chunk)
            due += len(chunk) / 48000
            await asyncio.sleep(max(0, due - time.monotonic()))
        await asyncio.wait_for(ws.send(json.dumps({'type': 'diagnostic.eof'})), 5)
        result['eof_sent'] = True

    try:
        async with asyncio.timeout(config.session_s + 20):
            ws = await core.connect_upstream(url, max_size=core.MAX_MESSAGE, max_queue=4,
                compression=None, open_timeout=15, close_timeout=5, ping_timeout=15, proxy=None)
            result['websocket_closed'] = False
            metadata_bytes = 0
            async for raw in ws:
                if type(raw) is not str:
                    raise core.DiagnosticError('unexpected-gateway-binary')
                metadata_bytes += len(raw.encode('utf-8'))
                if metadata_bytes > 3 * 1024 * 1024 or len(result['events']) >= 4096:
                    raise core.DiagnosticError('frontend-event-limit')
                ev = core.probe.decode_event(raw)
                kind = ev['type']
                if kind == 'diagnostic.ready':
                    if (sender is not None or ev.get('protocol') != protocol
                            or ev.get('gateway_pid') != ready['pid'] or ev.get('handshake_validated') is not True
                            or ev.get('fixture') != audio.info or ev.get('tail_chunks') != int(config.tail_s * 10)):
                        raise core.DiagnosticError('gateway-ready-contract-mismatch')
                    result['handshake_validated'] = True
                    result['identity'] = ev.get('identity')
                    sender = asyncio.create_task(send_pcm(), name='client-pcm')
                elif kind == 'diagnostic.event':
                    result['events'].append(ev['event'])
                elif kind == 'diagnostic.result':
                    if ev.get('gateway_pid') != ready['pid'] or ev.get('protocol') != protocol:
                        raise core.DiagnosticError('gateway-result-owner-mismatch')
                    if sender is not None and sender.done():
                        sender.result()
                    if ev.get('status') in ('completed-mock', 'observed-mock-roundtrip') and not result['eof_sent']:
                        raise core.DiagnosticError('gateway-completed-before-eof')
                    result.update(status=ev.get('status'), error=ev.get('error'), result_received=True)
                    break
                else:
                    raise core.DiagnosticError('unexpected-gateway-event')
                if sender is not None and sender.done():
                    sender.result()
            if not result.get('result_received'):
                raise core.DiagnosticError('gateway-ended-without-result')
    except asyncio.CancelledError:
        result.update(status='cancelled', error='client-cancelled')
        raise
    except Exception as exc:
        result.update(transport_close_code=getattr(ws, 'close_code', None), error_class=type(exc).__name__, status='failed', error=(str(exc) if isinstance(exc, core.DiagnosticError)
                                            else 'gateway-transport-failure'))
    finally:
        if sender is not None:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
        if ws is not None:
            try:
                await asyncio.wait_for(ws.close(), 5)
                result['websocket_closed'] = True
            except Exception:
                result.update(status='failed', error='client-socket-cleanup-failure')
        result.update(elapsed_s=round(time.monotonic() - started, 6),
                      cleanup_pending=int(sender is not None and not sender.done()) + int(not result['websocket_closed']))
        core.write_exclusive(out / 'result.json', result)
        core.write_exclusive(out / 'closed.json', dict(schema=gateway.SCHEMA, pid=os.getpid(),
            websocket_closed=result['websocket_closed'], cleanup_pending=result['cleanup_pending']))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--connect', action='store_true')
    parser.add_argument('--protocol', choices=tuple(gateway.PATHS))
    parser.add_argument('--config', help='same private approved-fixture config as gateway; no upstream connection')
    parser.add_argument('--ready', help='gateway ready.json, outside checkout')
    parser.add_argument('--out', help='new private client artifact directory; must not exist')
    args = parser.parse_args(argv)
    if not args.connect:
        if any((args.protocol, args.config, args.ready, args.out)):
            parser.error('arguments require --connect; no network action performed')
        print(json.dumps(dict(schema=gateway.SCHEMA, status='offline', network_connections=0)))
        return 0
    if not all((args.protocol, args.config, args.ready, args.out)):
        parser.error('--connect requires --protocol, --config, --ready and --out')
    try:
        config = (core.Config if args.protocol == 's1' else gateway.s2.Config).load(args.config)
        result = asyncio.run(run(args.protocol, config, args.ready, args.out))
        return 0 if result['status'] in ('completed-mock', 'observed-mock-roundtrip') else 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        print('diagnostic-client: configuration, resource or process failure', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
