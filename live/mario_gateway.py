#!/usr/bin/env python3
"""Thin business gateway over an existing Live S2S service; no local model/ASR.

Import and --help are offline. Only explicit CLI execution starts a listener.
The upstream, not this relay, owns ASR identities and query completeness.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
from dataclasses import dataclass
import json
import logging
import os
import time
from urllib.parse import urlsplit
import uuid

if __package__:
    from . import replay
else:
    # -I omits the script directory. Load only this trusted sibling, not cwd.
    import importlib.util
    from pathlib import Path
    import sys
    spec = importlib.util.spec_from_file_location('_sophon_gateway_replay', Path(__file__).resolve().with_name('replay.py'))
    replay = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = replay
    spec.loader.exec_module(replay)

MAX_MESSAGE = 1024 * 1024
MAX_METADATA = 2 * 1024 * 1024
MAX_PCM = 32 * 1024 * 1024
QUEUE_SIZE = 32
LIVE_PATH = '/v1/live/sessions'
QUERY_VERSION = 'query_evidence_v1'


class GatewayError(ValueError):
    """Fixed local error code, never remote payloads, URLs or credentials."""


def decode(raw):
    if not isinstance(raw, str):
        raise GatewayError('text-json-required')
    try:
        if len(raw.encode('utf-8')) > MAX_MESSAGE:
            raise GatewayError('message-limit')
        event = replay.parse_json(raw)
    except (replay.ReplayError, UnicodeError):
        raise GatewayError('invalid-json') from None
    if not isinstance(event, dict) or not isinstance(event.get('type'), str):
        raise GatewayError('invalid-event')
    return event


def validate_start(event):
    session = event.get('session')
    allowed = {'model', 'audio', 'delegation', 'store', 'instructions', 'input', 'query_evidence'}
    if (event.get('type') != 'session.start' or set(event) - {'type', 'session', 'event_id'}
            or not isinstance(session, dict) or set(session) - allowed):
        raise GatewayError('invalid-start')
    audio = session.get('audio')
    if not isinstance(audio, dict) or set(audio) != {'format', 'output'}:
        raise GatewayError('invalid-start')
    fmt = audio.get('format')
    if (not isinstance(fmt, dict) or set(fmt) != {'type', 'rate'}
            or fmt.get('type') != 'audio/pcm' or type(fmt.get('rate')) is not int
            or fmt['rate'] not in (16000, 24000) or audio.get('output') != {'voice': replay.VOICE}
            or session.get('model') != replay.MODEL or session.get('store') is not False
            or session.get('delegation') != {'type': 'client'}
            or session.get('query_evidence') not in (None, QUERY_VERSION)
            or 'instructions' in session and not isinstance(session['instructions'], str)
            or 'input' in session and not isinstance(session['input'], list)):
        raise GatewayError('invalid-start')
    # History/instructions remain upstream-owned and are not rewritten into a query.
    return fmt['rate']


@dataclass(frozen=True, repr=False)
class GatewayConfig:
    upstream_url: str
    host: str = '127.0.0.1'
    port: int = 8781
    mode: str = 'record-only'
    token_env: str | None = None
    ca_file: str | None = None
    concurrency: int = 1
    lifetime_s: float = 120
    handshake_s: float = 15
    close_s: float = 5
    lease_s: float = 600
    insecure_test_tls: bool = False
    nonsensitive_test: bool = False
    test_wav: str | None = None

    def __post_init__(self):
        if not isinstance(self.upstream_url, str):
            raise GatewayError('invalid-upstream-url')
        try:
            url = urlsplit(self.upstream_url)
            valid = (url.scheme == 'wss' and url.hostname and url.port != 0
                     and '@' not in url.netloc and not url.query and not url.fragment
                     and url.path == LIVE_PATH and not any(c.isspace() for c in self.upstream_url))
        except (ValueError, TypeError):
            valid = False
        if not valid:
            raise GatewayError('invalid-upstream-url')
        if (self.host not in ('127.0.0.1', '::1') or type(self.port) is not int
                or not 1 <= self.port <= 65535 or type(self.concurrency) is not int
                or self.concurrency not in (1, 2) or self.mode not in ('record-only', 'mario')):
            raise GatewayError('invalid-local-policy')
        for value, maximum in ((self.lifetime_s, 120), (self.handshake_s, 15),
                               (self.close_s, 5), (self.lease_s, 600)):
            if type(value) not in (int, float) or not 0 < value <= maximum:
                raise GatewayError('invalid-resource-bound')

        if type(self.insecure_test_tls) is not bool or type(self.nonsensitive_test) is not bool:
            raise GatewayError('invalid-test-tls-policy')
        if self.insecure_test_tls:
            if (not self.nonsensitive_test or self.token_env is not None or self.ca_file is not None
                    or self.concurrency != 1 or self.mode != 'record-only'):
                raise GatewayError('invalid-test-tls-policy')
            self.test_fixture()
        elif self.nonsensitive_test or self.test_wav is not None:
            raise GatewayError('invalid-test-tls-policy')

    def test_fixture(self):
        # Exact repository fixture plus hashes, not an arbitrary insecure proxy.
        try:
            expected = replay.checked_path(replay.Path(replay.__file__).resolve().parent / 'cases/zh_chat1.wav')
            if self.test_wav is None or replay.checked_path(self.test_wav) != expected:
                raise GatewayError('test-fixture-required')
            audio = replay.load_wav(expected)
            if (audio.info['sha256'] != replay.TEST_TLS_SHA256
                    or audio.info['pcm_sha256'] != replay.TEST_TLS_PCM_SHA256
                    or audio.info['duration_s'] > 15 or audio.info['sample_rate'] != 24000):
                raise GatewayError('test-fixture-required')
            return audio
        except (OSError, replay.ReplayError, TypeError):
            raise GatewayError('test-fixture-required') from None

    def connection_options(self):
        try:
            options = replay.connection_options(self.upstream_url, self.token_env, self.ca_file,
                insecure_test_tls=self.insecure_test_tls, nonsensitive_test=self.nonsensitive_test)
        except replay.ReplayError:
            raise GatewayError('invalid-upstream-tls-or-credential') from None
        # Never inherit a proxy or follow redirects to an alternate target.
        options.update(max_queue=QUEUE_SIZE, proxy=None, open_timeout=self.handshake_s,
                       close_timeout=self.close_s)
        return options


def quiet_transport_logger():
    # Library exceptions/handshake diagnostics may include private wire payloads.
    # Keep only our bounded metadata receipts, without altering global logging.
    logger = logging.Logger('sophon.upstream_live.transport')
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


async def connect_upstream(url, **options):
    from websockets.asyncio.client import connect

    class ExactTargetConnect(connect):
        def process_redirect(self, exc):
            return exc

    return await ExactTargetConnect(url, logger=quiet_transport_logger(), **options)


async def join_owned(tasks, timeout):
    """Join only specified owned tasks; timeout never claims cleanup succeeded."""
    if not tasks:
        return
    done, pending = await asyncio.wait(tasks, timeout=timeout)
    for task in done:
        if not task.cancelled():
            task.exception()
    if pending:
        raise GatewayError('cleanup-pending')


class RelaySession:
    def __init__(self, app, downstream):
        self.app, self.config, self.downstream = app, app.config, downstream
        self.upstream = self.broker = None
        self.upstream_connection_attempts = 0
        self.upstream_tls = {'mode': 'unverified-test' if self.config.insecure_test_tls else 'strict',
                             'server_identity_verified': False, 'version': None, 'cipher': None}
        self.input_events = self.output_events = 0
        self.relay_id = 'relay_' + uuid.uuid4().hex
        self.protocol_session_id = None
        self.business_status = 'record-only' if self.config.mode == 'record-only' else 'unsupported-query-evidence'
        self.failure = None
        self.closed = False
        self.input_bytes = self.output_bytes = self.metadata_bytes = 0
        self.started_at = app.clock()
        self.to_upstream, self.to_downstream = asyncio.Queue(QUEUE_SIZE), asyncio.Queue(QUEUE_SIZE)
        self.tasks = []
        self._close_task = None
        self.cleanup_tasks = []
        self.stop = asyncio.Event()
        self.front_closing = False
        self.run_task = None

    def account(self, event, *, upstream):
        if self.app.test_audio is not None:
            if upstream:
                self.output_events += 1
                count = self.output_events
            else:
                self.input_events += 1
                count = self.input_events
            if count > replay.MAX_EVENTS:
                raise GatewayError('event-limit')
        kind = event['type']
        if not upstream and self.app.test_audio is not None:
            keys = {'session.start': {'type', 'session'},
                    'session.input_audio.append': {'type', 'audio'}, 'session.close': {'type'}}
            if kind not in keys or set(event) != keys[kind]:
                raise GatewayError('test-fixture-input-only')
        if kind in ('session.input_audio.append', 'session.output_audio.delta'):
            key = 'delta' if upstream else 'audio'
            value = event.get(key)
            try:
                pcm = base64.b64decode(value, validate=True) if isinstance(value, str) else None
            except (ValueError, binascii.Error):
                pcm = None
            if pcm is None or len(pcm) % 2:
                raise GatewayError('invalid-pcm')
            if not upstream and self.app.test_audio is not None:
                allowed = self.app.test_audio.pcm
                end = self.input_bytes + len(pcm)
                maximum = len(allowed) + 24000 * 2 * 5
                expected = allowed[self.input_bytes:end]
                expected += b'\0' * max(0, end - max(self.input_bytes, len(allowed)))
                if end > maximum or pcm != expected:
                    raise GatewayError('test-fixture-pcm-required')
            if upstream:
                self.output_bytes += len(pcm)
                count = self.output_bytes
            else:
                self.input_bytes += len(pcm)
                count = self.input_bytes
            if count > MAX_PCM:
                raise GatewayError('pcm-limit')
        else:
            self.metadata_bytes += len(json.dumps(event, ensure_ascii=True).encode('utf-8'))
            if self.metadata_bytes > MAX_METADATA:
                raise GatewayError('metadata-limit')

    @staticmethod
    def enqueue(queue, raw, active=None, delivered=None):
        try:
            queue.put_nowait((raw, active, delivered))
        except asyncio.QueueFull:
            raise GatewayError('queue-limit') from None

    async def send_business(self, event, *, active):
        if self.closed or not active():
            return False
        raw = json.dumps(event, ensure_ascii=True)
        decode(raw)
        self.account(event, upstream=False)
        delivered = asyncio.get_running_loop().create_future()
        try:
            self.enqueue(self.to_upstream, raw, active, delivered)
        except GatewayError:
            self.failure = 'queue-limit'
            self.stop.set()
            raise
        # Only the broker worker waits for delivery; audio readers never wait on LLM.
        return await delivered

    async def writer(self, ws, queue):
        while True:
            raw, active, delivered = await queue.get()
            try:
                valid = not self.closed and (active is None or active())
                if valid:
                    await ws.send(raw)
                if delivered is not None and not delivered.done():
                    delivered.set_result(valid)
            finally:
                queue.task_done()

    async def read_downstream(self):
        while True:
            raw = await self.downstream.recv()
            event = decode(raw)
            kind = event['type']
            if kind in ('session.commentary.append', 'session.thinking.append'):
                raise GatewayError('frontend-business-result-denied')
            if kind not in ('session.input_audio.append', 'session.instructions.append', 'session.close'):
                raise GatewayError('unsupported-client-event')
            if self.app.test_audio is not None and kind == 'session.instructions.append':
                raise GatewayError('test-fixture-input-only')
            if self.front_closing:
                raise GatewayError('event-after-close')
            self.account(event, upstream=False)
            self.enqueue(self.to_upstream, raw)
            if kind == 'session.close':
                self.front_closing = True
                # Keep the upstream reader alive for the actual close ACK.
                async with asyncio.timeout(self.config.close_s):
                    await self.stop.wait()
                return

    async def read_upstream(self):
        from_module = replay.mario_module('mario_live_client') if self.broker is not None else None
        while True:
            raw = await self.upstream.recv()
            event = decode(raw)
            if event['type'] == 'session.started':
                raise GatewayError('duplicate-start')
            self.account(event, upstream=True)
            if self.broker is not None and self.business_status != 'invalid-query-evidence':
                try:
                    await self.broker.on_event(event)
                    self.business_status = self.broker.status
                except from_module.ClientError:
                    self.broker.invalidate('invalid-query-evidence')
                    self.business_status = 'invalid-query-evidence'
            self.enqueue(self.to_downstream, raw)
            if event['type'] in ('session.closed', 'error'):
                await self.to_downstream.join()
                return

    async def handshake(self):
        raw = await self.downstream.recv()
        event = decode(raw)
        rate = validate_start(event)
        if self.app.test_audio is not None and (rate != 24000 or
                set(event['session']) != {'model', 'audio', 'delegation', 'store'}):
            raise GatewayError('test-fixture-start-required')
        self.account(event, upstream=False)
        self.upstream_connection_attempts += 1
        self.upstream = await self.app.connector(self.config.upstream_url, **self.app.upstream_options)
        transport = getattr(self.upstream, 'transport', None)
        tls = transport.get_extra_info('ssl_object') if transport is not None else None
        if tls is not None:
            self.upstream_tls.update(version=tls.version(), cipher=tls.cipher(),
                                     server_identity_verified=not self.config.insecure_test_tls)
        await self.upstream.send(raw)
        raw = await self.upstream.recv()
        ack = decode(raw)
        echoed = (ack.get('session') or {}).get('query_evidence') if isinstance(ack.get('session'), dict) else None
        requested = event['session'].get('query_evidence')
        # Missing legacy echo is relayed honestly, never upgraded into authority.
        if echoed is not None and (echoed != QUERY_VERSION or requested != echoed):
            raise GatewayError('query-capability-mismatch')
        try:
            replay.verify_started(ack, rate, query_evidence=echoed == QUERY_VERSION)
        except replay.ReplayError:
            raise GatewayError('invalid-upstream-start') from None
        sid = ack['session'].get('id')
        module = replay.mario_module('mario_live_client')
        if not module.identifier(sid):
            raise GatewayError('invalid-upstream-session-id')
        self.protocol_session_id = sid
        self.account(ack, upstream=True)
        if self.config.mode == 'mario' and requested == echoed == QUERY_VERSION:
            self.broker = await module.MarioLiveClient.open_gateway(
                self.app.factory, sid, self.send_business, input_rate=rate, clock=self.app.clock)
            self.business_status = self.broker.status
        await self.downstream.send(raw)

    async def run(self):
        self.run_task = asyncio.current_task()
        try:
            async with asyncio.timeout(self.config.lifetime_s):
                async with asyncio.timeout(self.config.handshake_s):
                    await self.handshake()
                self.tasks = [asyncio.create_task(coro, name=name) for coro, name in (
                    (self.writer(self.upstream, self.to_upstream), 'relay-upstream-send'),
                    (self.writer(self.downstream, self.to_downstream), 'relay-downstream-send'),
                    (self.read_upstream(), 'relay-upstream-recv'),
                    (self.read_downstream(), 'relay-downstream-recv'),
                    (self.stop.wait(), 'relay-stop'))]
                done, _ = await asyncio.wait(self.tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
        except TimeoutError:
            self.failure = 'timeout'
        except GatewayError as exc:
            self.failure = str(exc)
        except asyncio.CancelledError:
            self.failure = 'cancelled'
            raise
        except Exception:
            self.failure = 'transport-closed'
        finally:
            await self.close()

    async def _close(self):
        self.closed = True
        self.stop.set()
        for task in self.tasks:
            if not task.done():
                task.cancel()
        self.cleanup_tasks = [asyncio.create_task(ws.close(), name='relay-transport-close')
                              for ws in (self.upstream, self.downstream) if ws is not None]
        if self.broker is not None:
            if self.business_status != 'invalid-query-evidence':
                self.business_status = self.broker.status
            self.broker.invalidate('gateway-closed')
            self.cleanup_tasks.append(asyncio.create_task(self.broker.close(), name='relay-broker-close'))
        try:
            await join_owned(self.tasks + self.cleanup_tasks, self.config.close_s)
            for task in self.cleanup_tasks:
                try:
                    task.result()
                except Exception:
                    raise GatewayError('cleanup-failed') from None
        finally:
            for queue in (self.to_upstream, self.to_downstream):
                while not queue.empty():
                    _, _, delivered = queue.get_nowait()
                    if delivered is not None and not delivered.done():
                        delivered.set_result(False)
                    queue.task_done()

    async def close(self):
        if self.run_task is not None and asyncio.current_task() is not self.run_task and not self.run_task.done():
            self.run_task.cancel()
        if self._close_task is None:
            self._close_task = asyncio.create_task(self._close(), name='relay-session-close')
        # Shield ownership from handler cancellation; retain the task on timeout.
        interrupted = False
        while not self._close_task.done():
            try:
                await join_owned([self._close_task], self.config.close_s + .1)
            except asyncio.CancelledError:
                interrupted = True
                continue
        self._close_task.result()
        if interrupted:
            raise asyncio.CancelledError

    def receipt(self):
        return {'schema': 'sophon-upstream-live-gateway-v1', 'relay_id': self.relay_id,
                'protocol_session_id': self.protocol_session_id,
                'client_session_id': self.protocol_session_id, 'upstream_session_id': self.protocol_session_id,
                'id_mapping': 'actual upstream ID preserved downstream; relay_id is transport-only',
                'failure': self.failure, 'business_status': self.business_status,
                'upstream_connection_attempts': self.upstream_connection_attempts,
                'upstream_tls': dict(self.upstream_tls), 'downstream_transport': 'ws-loopback-only',
                'input_events': self.input_events, 'output_events': self.output_events,
                'query_authority': 'upstream evidence only; legacy transcripts advisory',
                'input_pcm_bytes': self.input_bytes, 'output_pcm_bytes': self.output_bytes,
                'metadata_bytes': self.metadata_bytes,
                'counters_authority': 'relay-received; not upstream ASR acceptance',
                'delegations': [dict(r) for r in self.broker.records] if self.broker else [],
                'elapsed_s': round(max(0, self.app.clock() - self.started_at), 3),
                'cleanup_pending': any(not t.done() for t in self.tasks + self.cleanup_tasks)
                    or self._close_task is not None and not self._close_task.done(),
                'mario_dispatched': bool(self.broker and self.broker.dispatched),
                'commentary_accepted': bool(self.broker and self.broker.accepted)}


class GatewayApp:
    def __init__(self, config, *, connector=connect_upstream, factory=None, clock=time.monotonic, record=None):
        if (config.mode == 'mario') != (factory is not None):
            raise GatewayError('mario-factory-mode-mismatch')
        self.config, self.connector, self.factory = config, connector, factory
        self.upstream_options = config.connection_options()
        self.clock, self.record = clock, record
        self.sessions = set()
        self.accepted_sessions = 0
        self.test_audio = config.test_fixture() if config.insecure_test_tls else None
        self.closed = False

    async def handle(self, downstream):
        request = getattr(downstream, 'request', None)
        if (self.closed or len(self.sessions) >= self.config.concurrency
                or self.config.insecure_test_tls and self.accepted_sessions >= 1
                or request is not None and request.path != LIVE_PATH):
            try:
                async with asyncio.timeout(self.config.close_s):
                    await downstream.send(json.dumps({'type': 'error', 'error': {'code': 'session-limit', 'message': 'Session unavailable.'}}))
            finally:
                async with asyncio.timeout(self.config.close_s):
                    await downstream.close()
            return
        self.accepted_sessions += 1
        session = RelaySession(self, downstream)
        self.sessions.add(session)
        try:
            await session.run()
        finally:
            if self.record:
                self.record(session.receipt())
            if not session.receipt()["cleanup_pending"]:
                self.sessions.discard(session)

    async def close(self):
        self.closed = True
        sessions = list(self.sessions)
        tasks = [asyncio.create_task(session.close()) for session in sessions]
        await join_owned(tasks, self.config.close_s + .2)
        await join_owned([s.run_task for s in sessions if s.run_task is not None], self.config.close_s)
        for task in tasks:
            task.result()


async def serve(config, *, mario_config, log, pid_file):
    # Explicit future operational entrypoint, never imported by offline checks.
    from websockets.asyncio.server import serve as websocket_serve
    factory = None
    app = None
    lease_deadline = asyncio.get_running_loop().time() + config.lease_s
    try:
        config.connection_options()  # validate TLS/credential before allocating resources
        if mario_config:
            module = replay.mario_module('mario_bridge')
            bindings = module.DevBindings.from_config(replay.parse_json(replay.read_bounded(mario_config, 65536)))
            async with asyncio.timeout(config.handshake_s):
                factory = await module.MarioFactory.open(bindings)
        with replay.checked_path(log).open('x', encoding='utf-8') as output:
            def record(value):
                raw = json.dumps(value, ensure_ascii=True) + '\n'
                if output.tell() + len(raw) > 3 * 1024 * 1024:
                    raise GatewayError('log-limit')
                output.write(raw)
                output.flush()
            app = GatewayApp(config, factory=factory, record=record)
            with replay.checked_path(pid_file).open('x', encoding='utf-8') as pid:
                json.dump({'pid': os.getpid(), 'lease_s': config.lease_s, 'host': config.host,
                           'port': config.port, 'started_unix_s': time.time()}, pid)
            try:
                async with websocket_serve(app.handle, config.host, config.port, origins=[None],
                                           logger=quiet_transport_logger(),
                                           max_size=MAX_MESSAGE, max_queue=QUEUE_SIZE,
                                           compression=None, open_timeout=config.handshake_s,
                                           close_timeout=config.close_s):
                    try:
                        async with asyncio.timeout_at(lease_deadline):
                            await asyncio.Future()
                    except TimeoutError:
                        pass
                    finally:
                        await app.close()
            finally:
                if not app.closed:
                    await app.close()
    finally:
        if factory is not None:
            closing = asyncio.create_task(factory.close(), name='relay-factory-close')
            await join_owned([closing], config.close_s)
            closing.result()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream-url', required=True, help='Operator-selected wss://HOST[:PORT]/v1/live/sessions')
    parser.add_argument('--upstream-token-env', help='Optional real credential env; never taken from frontend')
    parser.add_argument('--upstream-ca-file', help='Verified CA bundle; incompatible with test TLS')
    parser.add_argument('--upstream-insecure-test-tls', action='store_true',
                        help='TEST ONLY: encrypted WSS with UNVERIFIED server identity; one pinned fixture/session, no credentials')
    parser.add_argument('--nonsensitive-test', action='store_true', help='Required explicit acknowledgment for upstream test TLS')
    parser.add_argument('--upstream-test-wav', help='Required exact repository zh_chat1.wav with pinned file/PCM hashes')
    parser.add_argument('--host', default='127.0.0.1', choices=('127.0.0.1', '::1'))
    parser.add_argument('--port', type=int, default=8781)
    parser.add_argument('--concurrency', type=int, choices=(1, 2), default=1)
    parser.add_argument('--lease-seconds', type=float, default=600)
    parser.add_argument('--mario-config', help='Optional existing isolated Mario bindings; no new business implementation')
    parser.add_argument('--log', required=True, help='Exclusive new metadata-only log, parent must exist')
    parser.add_argument('--pid-file', required=True, help='Exclusive new owned PID receipt, parent must exist')
    args = parser.parse_args(argv)
    try:
        config = GatewayConfig(args.upstream_url, host=args.host, port=args.port,
                               concurrency=args.concurrency, lease_s=args.lease_seconds,
                               mode='mario' if args.mario_config else 'record-only',
                               token_env=args.upstream_token_env, ca_file=args.upstream_ca_file,
                               insecure_test_tls=args.upstream_insecure_test_tls,
                               nonsensitive_test=args.nonsensitive_test, test_wav=args.upstream_test_wav)
        for path in (args.log, args.pid_file):
            resolved = replay.checked_path(path)
            if resolved.exists() or not resolved.parent.is_dir():
                raise GatewayError('exclusive-output-required')
        if replay.checked_path(args.log) == replay.checked_path(args.pid_file):
            raise GatewayError('distinct-outputs-required')
        asyncio.run(serve(config, mario_config=args.mario_config, log=args.log, pid_file=args.pid_file))
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception:
        # Dependency/transport errors may contain a URL or request; never print them.
        print('mario-gateway: failed; activation/cleanup not proven. Check owned metadata receipts.', file=replay.sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
