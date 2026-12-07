"""Application-owned S1 relay; import/help are offline and never start a model.

Private config chooses a loopback S1 gateway. Browser requests cannot choose
planner endpoints, tools or execution policy. Separate Mario inference is OFF
unless a new explicit, persisted allowance is configured by the operator.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass, field, replace
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit
import uuid

import websockets

from .gateway import API_KEYS, static_response
from .mario_closed_worker import strict_json
from .s1_core import S1Error, bounded_number
from .s1_diagnostics import ApplicationDiagnostics, DiagnosticsError, result_fields, validate_target

MAX_MESSAGE = 1048576
TOKEN = re.compile(r'^[\w-]{1,128}$', re.ASCII)


class ApplicationError(ValueError):
    """Fixed diagnostic only; never a remote body or exception message."""


def identity(value):
    return isinstance(value, str) and TOKEN.fullmatch(value) is not None


def read_private(path):
    p = Path(path)
    if not p.is_absolute() or '..' in p.parts or p.is_symlink() or p.resolve() != p:
        raise ApplicationError('private-path-rejected')
    raw = p.read_bytes()
    if len(raw) > MAX_MESSAGE:
        raise ApplicationError('private-config-too-large')
    return strict_json(raw)


@dataclass(frozen=True)
class ApplicationConfig:
    upstream_url: str
    allowed_origins: tuple[str, ...]
    host: str = '127.0.0.1'
    port: int = 8781
    session_timeout_s: int = 300
    session_limit: int = 2
    service_lifetime_s: int = 1800
    planner_binding_file: str = ''
    mario_request_limit: int = 0
    mario_grant_id: str = ''
    mario_ledger_file: str = ''
    artifact_root: str = ''
    diagnostics_file: str = ''

    def __post_init__(self):
        if type(self.diagnostics_file) is not str:
            raise ApplicationError('diagnostics-target-rejected')
        if self.diagnostics_file:
            try: validate_target(self.artifact_root, self.diagnostics_file)
            except DiagnosticsError: raise ApplicationError('diagnostics-target-rejected') from None
        u = urlsplit(self.upstream_url)
        if (u.scheme != 'ws' or u.hostname not in ('127.0.0.1', '::1') or
                u.username or u.password or u.query or u.fragment or u.path != '/v1/realtime'):
            raise ApplicationError('explicit-loopback-s1-upstream-required')
        if self.host not in ('127.0.0.1', '::1') or type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ApplicationError('loopback-listener-required')
        if (type(self.session_timeout_s) is not int or not 10 <= self.session_timeout_s <= 900 or
                type(self.service_lifetime_s) is not int or not 60 <= self.service_lifetime_s <= 7200):
            raise ApplicationError('finite-service-session-bounds-required')
        if type(self.session_limit) is not int or not 1 <= self.session_limit <= 10:
            raise ApplicationError('finite-session-count-required')
        if not self.allowed_origins or any(not isinstance(x, str) or not x or x.endswith('/') for x in self.allowed_origins):
            raise ApplicationError('explicit-browser-origins-required')
        for origin in self.allowed_origins:
            o = urlsplit(origin)
            if (o.scheme not in ('http', 'https') or o.username or o.password or o.path or o.query or o.fragment or
                    not o.hostname or o.scheme == 'http' and o.hostname not in ('localhost','127.0.0.1','::1')):
                raise ApplicationError('secure-browser-origin-required')
        if type(self.mario_request_limit) is not int or not 0 <= self.mario_request_limit <= 30:
            raise ApplicationError('mario-budget-rejected')
        if self.mario_request_limit and (not identity(self.mario_grant_id) or not self.planner_binding_file or
                                        not self.mario_ledger_file or not self.artifact_root):
            raise ApplicationError('new-explicit-mario-grant-required')

    @classmethod
    def from_file(cls, path):
        value = read_private(path)
        fields = set(cls.__dataclass_fields__)
        if not isinstance(value, dict) or set(value) - fields or not {'upstream_url','allowed_origins'} <= set(value):
            raise ApplicationError('application-config-rejected')
        if not isinstance(value['allowed_origins'], list):
            raise ApplicationError('origin-list-required')
        return cls(**dict(value, allowed_origins=tuple(value['allowed_origins'])))


class PlannerAllowance:
    """New grant only, not the historical qualification ledger. Attempt-before-POST."""
    def __init__(self, config):
        self.limit = config.mario_request_limit
        self.path = Path(config.mario_ledger_file)
        root = Path(config.artifact_root)
        if (not root.is_absolute() or root.resolve() != root or not root.is_dir() or
                not self.path.is_absolute() or self.path.resolve() != self.path or
                not self.path.is_relative_to(root) or not self.path.parent.is_dir()):
            raise ApplicationError('mario-ledger-containment-rejected')
        self.grant = config.mario_grant_id
        self.lock = asyncio.Lock()
        self.instance = 'process_' + uuid.uuid4().hex
        if self.path.exists():
            self.value = read_private(self.path)
            if (set(self.value) != {'schema','grant_id','limit','attempts'} or
                    self.value['schema'] != 'sophon.s1-interactive.allowance.v1' or
                    self.value['grant_id'] != self.grant or self.value['limit'] != self.limit or
                    not isinstance(self.value['attempts'], list) or len(self.value['attempts']) > self.limit):
                raise ApplicationError('mario-ledger-identity-rejected')
        else:
            self.value = dict(schema='sophon.s1-interactive.allowance.v1',grant_id=self.grant,
                              limit=self.limit,attempts=[])
        # A second process must not race the same allowance; never remove stale locks automatically.
        self.lock_path = self.path.with_suffix(self.path.suffix + '.lock')
        fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(self.instance)
        try:
            if not self.path.exists(): self._persist()
        except BaseException:
            self.lock_path.unlink(); raise

    def _persist(self):
        temporary = self.path.with_suffix(self.path.suffix + '.tmp-' + self.instance)
        try:
            with temporary.open('x', encoding='utf-8') as stream:
                json.dump(self.value, stream, sort_keys=True)
            os.replace(temporary, self.path)
        finally:
            if temporary.exists(): temporary.unlink()

    async def reserve(self):
        async with self.lock:
            if len(self.value['attempts']) >= self.limit:
                raise ApplicationError('mario-interactive-allowance-exhausted')
            # No raw prompt, task, transcript, credential or response is retained.
            self.value['attempts'].append(dict(ordinal=len(self.value['attempts'])+1,status='attempted'))
            self._persist()

    @property
    def remaining(self):
        return self.limit-len(self.value['attempts'])

    def close(self):
        if self.lock_path.is_file() and self.lock_path.read_text(encoding='utf-8') == self.instance:
            self.lock_path.unlink()


@dataclass
class _PendingResult:
    output: str = field(repr=False)
    future: asyncio.Future = field(repr=False)
    fields: dict | None = field(repr=False)
    operation_state: str | None = None
    submitted: bool = False
    received: bool = False
    observed_at: tuple | None = None
    emitted: bool = False
    failed: bool = False


class S1ApplicationSession:
    """One application owner over an existing public S1 session, never an ASR/model."""
    def __init__(self, browser, upstream, route, session_factory, *, timeout_s=300, diagnostics=None, close_diagnostics=True, result_receipt_timeout_s=10):
        self.browser, self.upstream = browser, upstream
        self.route, self.session_factory = route, session_factory
        self.timeout_s = timeout_s
        self.result_receipt_timeout_s = bounded_number(result_receipt_timeout_s, .001, 30)
        self.session = None
        self.closed = False
        self.ready = asyncio.Event()
        self.update_lock = asyncio.Lock()
        self.pending_update = None
        self.tool_queue = asyncio.Queue(maxsize=8)
        self.tasks = []
        self.current_input = None
        self.input_epoch = 0
        self.transcripts = {}
        self.claims = {}
        self.submitted = set()
        self.pending_results = {}
        self._policy_json = None
        self.diagnostics = diagnostics
        self.close_diagnostics = close_diagnostics
        self.pending_observation = None
        self.configured = False
        self._close_task = None

    def observe(self, event, call=None, *, fields=None, operation_state=None, update_kind=None, observed_at=None):
        if self.diagnostics is None: return
        if observed_at is None: observed_at = self.diagnostics.sample()
        name, _, item, _ = self.claims.get(call, (None, None, None, None))
        values = dict(fields or {})
        if operation_state is not None: values['operation_state'] = operation_state
        self.diagnostics.emit(event, call_id=call, input_id=item, tool_name=name,
                              update_kind=update_kind, observed_at=observed_at, **values)

    def observation_failure(self, event, call=None, *, operation_state='outcome_unknown', fields=None):
        if self.diagnostics is None: return
        self.diagnostics.fail()
        self.observe(event, call, operation_state=operation_state, fields=fields)

    async def error(self, code):
        await self.browser.send(json.dumps(dict(type='error',error=dict(
            type='application_error',code=code,message=code))))

    async def update(self, session):
        async with self.update_lock:
            if self.closed: raise ApplicationError('application-closed')
            if self._policy_json is None: raise ApplicationError('application-session-unavailable')
            owned = dict(session)
            owned.update(json.loads(self._policy_json))
            future = asyncio.get_running_loop().create_future()
            self.pending_update = future
            kind = 'browser_session_config' if self.configured else 'initial_session_config'
            self.pending_observation = kind
            try:
                await self.upstream.send(json.dumps(dict(type='session.update',session=owned)))
                async with asyncio.timeout(10):
                    if not await future: raise ApplicationError('native-context-update-rejected')
            except BaseException:
                # on_upstream observes ACK/refusal at receipt; timeout/send/cancel
                # have no receipt and must not be labelled successful updates.
                if self.pending_observation is not None:
                    self.observation_failure('session_configuration_failed')
                raise
            finally:
                if self.pending_update is future:
                    self.pending_update = None
                    self.pending_observation = None

    def observe_update(self, accepted):
        if self.pending_observation is None: return
        kind = self.pending_observation
        event = 'session_configuration_' + ('completed' if accepted else 'failed')
        if not accepted and self.diagnostics is not None: self.diagnostics.fail()
        self.observe(event, operation_state='completed' if accepted else 'rejected', update_kind=kind)
        self.pending_observation = None
        if accepted: self.configured = True

    async def from_browser(self):
        async for raw in self.browser:
            event = strict_json(raw.encode() if isinstance(raw,str) else raw)
            if not isinstance(event,dict): raise ApplicationError('json-event-required')
            kind = event.get('type')
            if kind == 'session.update':
                async with asyncio.timeout(10): await self.ready.wait()
                config = event.get('session')
                if not isinstance(config,dict): raise ApplicationError('session-config-required')
                owned = {k:v for k,v in config.items() if k in ('audio','output_modalities')}
                await self.update(owned)
            elif kind in ('input_audio_buffer.append','input_audio_buffer.clear','input_audio_buffer.commit',
                          'response.cancel','conversation.item.truncate'):
                if not self.ready.is_set(): raise ApplicationError('session-not-ready')
                if kind in ('response.cancel','conversation.item.truncate'):
                    self.input_epoch += 1
                    self.fence_results()
                await self.upstream.send(json.dumps(event))
            else:
                await self.error('browser-event-not-owned-by-this-route')

    async def on_upstream(self, event):
        kind = event.get('type')
        if kind == 'session.created':
            if self.session is not None: raise ApplicationError('duplicate-native-session')
            sid = (event.get('session') or {}).get('id')
            if not identity(sid): raise ApplicationError('native-session-identity-rejected')
            self.session = self.session_factory(self.route,sid)
            # Freeze once at session creation, including nested tool schemas.
            # Repeated browser config cannot refresh policy from mutable state.
            self._policy_json = json.dumps(dict(instructions=self.session.instructions,
                tools=self.session.tools, tool_choice='auto'))
            if self.diagnostics is not None: self.diagnostics.bind(sid)
            self.ready.set()
        elif kind == 'session.updated':
            if self.pending_update is not None and not self.pending_update.done():
                self.observe_update(True)
                self.pending_update.set_result(True)
        elif kind == 'error':
            self.fence_results()
            if self.pending_update is not None and not self.pending_update.done():
                self.observe_update(False)
                self.pending_update.set_result(False)
            elif self.diagnostics is not None: self.diagnostics.fail('session_failed')
            # Backend errors may contain prompts or connection details, not public diagnostics.
            await self.error('native-request-rejected')
            return
        elif kind == 'input_audio_buffer.speech_started':
            self.input_epoch += 1
            self.fence_results()
        elif kind == 'input_audio_buffer.committed':
            item = event.get('item_id')
            if not identity(item): raise ApplicationError('input-identity-rejected')
            if item != self.current_input: self.fence_results()
            self.current_input = item
        elif kind == 'conversation.item.input_audio_transcription.completed':
            item, text = event.get('item_id'),event.get('transcript')
            if identity(item) and isinstance(text,str) and 0 < len(text) <= 16384:
                if len(self.transcripts)>=64 and item not in self.transcripts:
                    raise ApplicationError('input-capacity-reached')
                if item in self.transcripts and self.transcripts[item]!=text:
                    raise ApplicationError('conflicting-input-transcription')
                self.transcripts[item]=text
        elif kind == 'conversation.item.created':
            item = event.get('item')
            if isinstance(item,dict) and item.get('type') == 'function_call_output':
                self.receive_result(item)
        elif kind == 'response.function_call_arguments.done':
            call, name, arguments = event.get('call_id'),event.get('name'),event.get('arguments')
            if not identity(call) or not isinstance(name,str): raise ApplicationError('call-identity-rejected')
            if call not in self.claims:
                if len(self.claims)>=256: raise ApplicationError('call-capacity-reached')
                self.claims[call]=(name,arguments,self.current_input,self.input_epoch)
                if self.diagnostics is not None: self.diagnostics.unsettled.add(call)
                self.observe('tool_call_proposed', call, operation_state='proposed')
            elif self.claims[call][:2] != (name,arguments):
                self.observation_failure('tool_call_conflict', call, operation_state='rejected')
                raise ApplicationError('conflicting-native-call')
            else:
                if self.diagnostics is not None: self.diagnostics.fail('duplicate')
                self.observe('tool_call_duplicate', call, operation_state='duplicate')
            if call not in self.submitted:
                try: self.tool_queue.put_nowait(call)
                except asyncio.QueueFull: raise ApplicationError('application-tool-queue-full') from None
        await self.browser.send(json.dumps(event))

    async def from_upstream(self):
        async for raw in self.upstream:
            event = strict_json(raw.encode() if isinstance(raw,str) else raw)
            if not isinstance(event,dict): raise ApplicationError('native-json-event-required')
            await self.on_upstream(event)

    def fence_results(self):
        # This revokes local continuation/observation eligibility, not native GPU
        # work already submitted. A failed/ambiguous write is never reposted.
        for pending in self.pending_results.values():
            pending.failed = True
            if not pending.future.done(): pending.future.set_result(False)

    def result_current(self, call, pending):
        _, _, item, epoch = self.claims[call]
        return (not self.closed and not pending.failed and epoch == self.input_epoch
                and item == self.current_input)

    def observe_receipt(self, call, pending):
        if pending.submitted and pending.received and not pending.emitted and self.result_current(call, pending):
            pending.emitted = True
            self.observe('tool_result_accepted', call, fields=pending.fields,
                         operation_state=pending.operation_state, observed_at=pending.observed_at)

    def receive_result(self, item):
        # Sample the receive boundary before validation or browser forwarding.
        observed_at = self.diagnostics.sample() if self.diagnostics is not None else None
        call = item.get('call_id')
        pending = self.pending_results.get(call) if identity(call) else None
        if (pending is None or pending.received or not self.result_current(call, pending)
                or type(item.get('output')) is not str or item['output'] != pending.output):
            if self.diagnostics is not None: self.diagnostics.fail('invalid_observation')
            self.fence_results()
            return
        pending.received = True
        pending.observed_at = observed_at
        if not pending.future.done(): pending.future.set_result(True)
        # A receipt can arrive while send() is still awaited. Retain its actual
        # sample, but emit only after the original output write succeeds.
        self.observe_receipt(call, pending)

    async def submit_result(self, call, output, fields=None, *, operation_state=None):
        if call in self.submitted: raise ApplicationError('result-already-submitted')
        pending = _PendingResult(output, asyncio.get_running_loop().create_future(),
                                 fields, operation_state)
        # Reserve the receipt owner BEFORE the first transport write.
        self.pending_results[call] = pending
        self.submitted.add(call)
        try:
            async with asyncio.timeout(self.result_receipt_timeout_s):
                if not self.result_current(call, pending): raise ApplicationError('result-scope-expired')
                await self.upstream.send(json.dumps(dict(type='conversation.item.create',item=dict(
                    type='function_call_output',call_id=call,output=output))))
                self.observe('tool_result_submitted', call, fields=fields, operation_state=operation_state)
                pending.submitted = True
                self.observe_receipt(call, pending)
                if not self.result_current(call, pending): raise ApplicationError('result-scope-expired')
                await self.upstream.send(json.dumps(dict(type='response.create')))
                self.observe('response_create_submitted', call, fields=fields, operation_state=operation_state)
                if not await pending.future or not self.result_current(call, pending):
                    raise ApplicationError('native-result-not-accepted')
                if self.diagnostics is not None: self.diagnostics.unsettled.discard(call)
        finally:
            self.pending_results.pop(call, None)
            if not pending.future.done(): pending.future.cancel()

    async def execute_tools(self):
        while not self.closed:
            call = await self.tool_queue.get()
            if call in self.submitted: continue
            name, arguments, item, epoch = self.claims[call]
            if epoch!=self.input_epoch or item!=self.current_input:
                self.submitted.add(call)
                self.observation_failure('tool_execution_failed', call, operation_state='stale')
                await self.error('stale-call-not-executed')
                continue
            if not item or item not in self.transcripts:
                self.observation_failure('tool_execution_failed', call, operation_state='rejected')
                await self.error('current-input-transcription-unavailable')
                continue
            if self.session is None: raise ApplicationError('application-session-unavailable')
            fields = None
            try:
                result = await self.session.execute(call,name,arguments,input_id=item,
                    original_input=self.transcripts[item])
                observed_at = self.diagnostics.sample() if self.diagnostics is not None else None
                fields = result_fields(result)
                if fields is None: raise ApplicationError('application-result-rejected')
                if self.diagnostics is not None:
                    self.observe('tool_execution_completed', call, fields=fields, observed_at=observed_at)
                    if result.operation_state != 'completed':
                        self.observation_failure('tool_execution_failed', call, fields=fields,
                                                 operation_state=result.operation_state)
                if self.closed or epoch!=self.input_epoch or item!=self.current_input:
                    self.observation_failure('tool_execution_failed', call, operation_state='stale', fields=fields)
                    await self.error('stale-speech-withheld-business-not-rolled-back')
                    continue
                if result.operation_state == 'outcome_unknown':
                    self.submitted.add(call)
                    await self.error('business-outcome-unknown-no-automatic-retry')
                    continue
                await self.submit_result(call, result.output, fields)
            except asyncio.CancelledError:
                self.observation_failure('tool_execution_failed', call, operation_state='cancelled', fields=fields)
                raise
            except S1Error as error:
                self.observation_failure('tool_execution_failed', call, operation_state='rejected')
                if self.closed or epoch!=self.input_epoch or item!=self.current_input or error.code=='input_outcome_unknown':
                    self.submitted.add(call)
                    await self.error('business-outcome-unknown-no-automatic-retry')
                    continue
                output=json.dumps(dict(schema='sophon.s1.result.v1',status='rejected',error=error.code))
                # A rejected wire output is not a validated RouteResult; keep
                # result_status/skill_result null in this private observation.
                try:
                    await self.submit_result(call, output, operation_state='rejected')
                except asyncio.CancelledError:
                    raise
                except Exception:
                    self.observation_failure('tool_execution_failed', call)
                    await self.error('application-operation-failed-or-unknown')
            except Exception:
                self.submitted.add(call)
                self.observation_failure('tool_execution_failed', call, fields=fields)
                await self.error('application-operation-failed-or-unknown')

    async def run(self):
        self.tasks=[asyncio.create_task(coro) for coro in
                    (self.from_browser(),self.from_upstream(),self.execute_tools())]
        try:
            async with asyncio.timeout(self.timeout_s):
                done,_=await asyncio.wait(self.tasks,return_when=asyncio.FIRST_COMPLETED)
                for task in done: task.result()
        except BaseException:
            if self.diagnostics is not None: self.diagnostics.fail('session_failed')
            raise
        finally:
            await self.close()

    async def close(self):
        if self._close_task is None:
            self._close_task = asyncio.create_task(self._close(asyncio.current_task()))
        try: await asyncio.shield(self._close_task)
        except asyncio.CancelledError:
            await self._close_task
            raise

    async def _close(self, caller):
        self.closed=True
        self.fence_results()
        try:
            for task in self.tasks:
                if task is not caller and not task.done(): task.cancel()
            await asyncio.gather(*(t for t in self.tasks if t is not caller),return_exceptions=True)
            if self.pending_update is not None and not self.pending_update.done(): self.pending_update.cancel()
            for pending in self.pending_results.values():
                if not pending.future.done(): pending.future.cancel()
            self.pending_results.clear()
            if self.session is not None: await self.session.close()
        except BaseException:
            if self.diagnostics is not None: self.diagnostics.fail('cleanup_failed')
            raise
        finally:
            try: await self.upstream.close()
            except BaseException:
                if self.diagnostics is not None: self.diagnostics.fail('cleanup_failed')
                raise
            finally:
                if self.diagnostics is not None and self.close_diagnostics: await self.diagnostics.close()


class _BudgetedPlanner:
    def __init__(self, client, allowance):
        self.client,self.allowance=client,allowance
        self.limit=min(3,allowance.remaining); self.used=0
    async def __call__(self,*args,**kwargs):
        if self.used>=self.limit: raise S1Error('planner_budget')
        await self.client.open()
        await self.allowance.reserve(); self.used+=1
        return await self.client.complete(*args,**kwargs)
    async def close(self):
        await self.client.close()


class ApplicationServer:
    def __init__(self, config, *, session_factory=None, planner_factory=None):
        self.config=config
        self.session_factory=session_factory
        self.planner_factory=planner_factory
        self.binding=None
        self.diagnostics=None
        if config.mario_request_limit and session_factory is None:
            binding=read_private(config.planner_binding_file)
            if not isinstance(binding,dict) or binding.get('role')!='mario-planner':
                raise ApplicationError('selected-mario-binding-required')
            from .s1_planner import HttpPlanner
            # Pure configuration validation before ledger writes or opening any client.
            HttpPlanner(base_url=binding['base_url'],model=binding['model_id'],request_limit=1)
            self.binding=binding
        # With diagnostics enabled, exclusive acquisition must precede *any*
        # ledger write. Disabled mode keeps the existing startup contract.
        self.allowance=PlannerAllowance(config) if config.mario_request_limit and not config.diagnostics_file else None
        self.active=0
        self.accepted_sessions=0
        self.owned_planners=set()

    def capability(self):
        return dict(schema='sophon.s1-application.capabilities.v1',
            routes=dict(s1_b=self.accepted_sessions<self.config.session_limit,
                        s1_a=bool(self.allowance and self.allowance.remaining and self.accepted_sessions<self.config.session_limit)),
            sessions_remaining=max(0,self.config.session_limit-self.accepted_sessions),
            execution='closed-fictional-read-only',backoffice='configured-off-required',
            runtime_activation_proven=False,device_playback_proven=False)

    def process_request(self,connection,request):
        u=urlsplit(request.path)
        origin=request.headers.get('Origin')
        if origin and origin.rstrip('/') not in self.config.allowed_origins:
            return connection.respond(403,'Browser origin not allowed\n')
        if API_KEYS:
            auth=request.headers.get('Authorization','')
            if not auth.startswith('Bearer ') or auth[7:].strip() not in API_KEYS:
                return connection.respond(401,'Authorization required\n')
        if request.headers.get('Upgrade','').lower() != 'websocket':
            if u.path=='/s1-capabilities':
                response=connection.respond(200,json.dumps(self.capability()))
                response.headers['Content-Type']='application/json'
                response.headers['Cache-Control']='no-store'
                return response
            if u.path=='/health': return connection.respond(200,'S1 application listener only; model readiness unverified\n')
            asset=static_response(u.path)
            if asset is not None: return asset
            return connection.respond(404,'Not found\n')
        if u.path not in ('/v1/realtime','/v1/live/sessions'):
            return connection.respond(404,'Unsupported path\n')
        if u.path=='/v1/realtime':
            query=parse_qs(u.query,keep_blank_values=True)
            route=query.get('route',[])
            if set(query)!={'route'} or len(route)!=1 or route[0] not in ('s1_b','s1_a'):
                return connection.respond(400,'Explicit S1 route required\n')
            if not self.capability()['routes'][route[0]]:
                return connection.respond(403,'Separate Mario planner allowance unavailable\n')
        if self.active or self.accepted_sessions>=self.config.session_limit:
            return connection.respond(429,'One manual test session at a time\n')
        return None

    def make_session(self,route,sid):
        if self.session_factory is not None: return self.session_factory(route,sid)
        from .s1_routes import RouteSession
        planner=None
        if route=='s1_a':
            if self.allowance is None or not self.allowance.remaining:
                raise ApplicationError('mario-interactive-allowance-exhausted')
            binding=self.binding
            if binding is None: raise ApplicationError('selected-mario-binding-required')
            if self.planner_factory is None:
                from .s1_planner import HttpPlanner
                client=HttpPlanner(base_url=binding['base_url'],model=binding['model_id'],
                                   request_limit=min(3,self.allowance.remaining))
            else: client=self.planner_factory(binding)
            planner=_BudgetedPlanner(client,self.allowance)
            self.owned_planners.add(planner)
        return RouteSession(route,sid,planner=planner)

    async def handler(self,browser):
        if self.active or self.accepted_sessions>=self.config.session_limit:
            await browser.close(code=1013,reason='One manual session at a time'); return
        self.active+=1; self.accepted_sessions+=1
        upstream=None
        observation=self.diagnostics.session() if self.diagnostics is not None else None
        try:
            u=urlsplit(browser.request.path)
            source=urlsplit(self.config.upstream_url)
            path='/v1/live/sessions' if u.path=='/v1/live/sessions' else '/v1/realtime'
            target=urlunsplit((source.scheme,source.netloc,path,'',''))
            headers={}
            auth=browser.request.headers.get('Authorization')
            if auth: headers['Authorization']=auth
            async with websockets.connect(target,additional_headers=headers or None,proxy=None,
                    max_size=MAX_MESSAGE,max_queue=8,compression=None,open_timeout=10,close_timeout=3) as upstream:
                if path=='/v1/realtime':
                    route=parse_qs(u.query)['route'][0]
                    session=S1ApplicationSession(browser,upstream,route,self.make_session,
                                                  timeout_s=self.config.session_timeout_s, diagnostics=observation, close_diagnostics=False)
                    await session.run()
                else:
                    if observation is not None: observation.fail('unbound_session')
                    async def copy(source,destination):
                        async for raw in source: await destination.send(raw)
                    tasks=[asyncio.create_task(copy(browser,upstream)),asyncio.create_task(copy(upstream,browser))]
                    try:
                        async with asyncio.timeout(self.config.session_timeout_s):
                            done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                            for task in done: task.result()
                    finally:
                        for task in tasks: task.cancel()
                        await asyncio.gather(*tasks,return_exceptions=True)
        except asyncio.CancelledError:
            if observation is not None: observation.fail('session_failed')
            raise
        except Exception:
            if observation is not None: observation.fail('session_failed')
            try:
                await browser.send(json.dumps(dict(type='error',error=dict(type='application_error',
                    code='s1-application-unavailable',message='S1 application unavailable; no automatic fallback.'))))
            except websockets.ConnectionClosed: pass
        finally:
            try:
                for planner in tuple(self.owned_planners):
                    await planner.close(); self.owned_planners.discard(planner)
            except BaseException:
                if observation is not None: observation.fail('cleanup_failed')
                raise
            finally:
                try:
                    try: await browser.close()
                    except BaseException:
                        if observation is not None: observation.fail('cleanup_failed')
                        raise
                finally:
                    try:
                        if observation is not None: await observation.close()
                    finally: self.active-=1

    async def run(self):
        try:
            if self.config.diagnostics_file:
                self.diagnostics = await ApplicationDiagnostics.open(self.config.artifact_root, self.config.diagnostics_file)
                if self.config.mario_request_limit:
                    opening = asyncio.create_task(asyncio.to_thread(PlannerAllowance, self.config))
                    try: self.allowance = await asyncio.shield(opening)
                    except asyncio.CancelledError:
                        self.allowance = await opening
                        raise
            async with websockets.serve(self.handler,self.config.host,self.config.port,
                    process_request=self.process_request,max_size=MAX_MESSAGE,max_queue=8,compression=None):
                await asyncio.wait_for(asyncio.Event().wait(),self.config.service_lifetime_s)
        except TimeoutError:
            pass  # Finite manual-test lifetime expires; context joins owned connections.
        finally:
            try:
                if self.diagnostics is not None: await self.diagnostics.close()
            finally:
                if self.allowance is not None:
                    if self.config.diagnostics_file: await asyncio.to_thread(self.allowance.close)
                    else: self.allowance.close()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True,help='absolute private application JSON; does not start a model')
    parser.add_argument('--diagnostics-file',default='',
        help='optional exclusive private JSONL beneath configured artifact_root; nonempty overrides config, default disabled')
    args=parser.parse_args(argv)
    try:
        config=ApplicationConfig.from_file(args.config)
        if args.diagnostics_file: config=replace(config, diagnostics_file=args.diagnostics_file)
        asyncio.run(ApplicationServer(config).run())
    except (ApplicationError,OSError,ValueError):
        parser.exit(2,'S1 application configuration/startup rejected.\n')


if __name__=='__main__':
    main()
