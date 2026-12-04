"""Opt-in CLOSED reference harness; no imports/startup/network on module import.

Normal gateway/mock/runner contracts are untouched. open() resolves private paths;
execute() owns one shared task per scoped claim; close() joins tasks, HTTP and the
fresh worker. Receipts/deduplication last ONLY this lifetime, not across restarts.
No provider effects, native history, speech delivery or persistence are implied.
"""
import asyncio
from dataclasses import asdict, dataclass, field
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urlsplit

from .mario_closed_worker import (
    ACTUAL_PINS, ClosedError, IPC_BYTES, IPC_SCHEMA, identifier, number,
    read_pinned_document, safe_path, strict_json, text,
)


@dataclass(frozen=True)
class Budget:
    requests: int
    max_tokens: int
    timeout_s: float
    total_s: float
    response_bytes: int

    @classmethod
    def parse(cls, value):
        if not isinstance(value, dict) or set(value) != set(cls.__dataclass_fields__):
            raise ClosedError('Explicit request/token/time/response budget required.')
        number(value['requests'], 1, 2, integer=True)
        number(value['max_tokens'], 1, 1536, integer=True)
        number(value['timeout_s'], .01, 30)
        number(value['total_s'], .01, 75)
        number(value['response_bytes'], 1, IPC_BYTES, integer=True)
        return cls(**value)


def absolute(value):
    text(value, 4096)
    p = Path(value)
    if not p.is_absolute() or '..' in p.parts:
        raise ClosedError('Absolute private path required.')
    return str(p)


@dataclass(frozen=True)
class ClosedConfig:
    mario_mode: str
    reference_binding_file: str
    artifact_root: str
    source_kind: str
    source_sha256: tuple
    session_id: str
    initial_script: str
    scripts: tuple
    transitions: tuple
    template: str = field(repr=False)
    budget: Budget
    mock_reply: str = field(default='', repr=False)
    planner_binding_file: str = ''

    @classmethod
    def from_dict(cls, d):
        required = {'schema', 'mario_mode', 'reference_binding_file', 'artifact_root',
                    'source_kind', 'fixture_provenance', 'session_id', 'initial_script',
                    'scripts', 'transitions', 'template', 'budget'}
        if not isinstance(d, dict):
            raise ClosedError('Configuration object required.')
        mode = d.get('mario_mode')
        extra = {'mock_reply'} if mode == 'mock' else {'planner_binding_file'}
        if d.get('source_kind') == 'synthetic-double':
            extra.add('source_sha256')
        if (set(d) != required | extra or d.get('schema') != 'sophon.mario-closed.config.v1'
                or mode not in ('real', 'mock') or d['fixture_provenance'] != 'synthetic'
                or d['source_kind'] not in ('reference', 'synthetic-double')):
            raise ClosedError('Invalid closed harness configuration.')
        identifier(d['session_id'])
        scripts = d['scripts']
        edges = d['transitions']
        if not isinstance(scripts, dict) or not 1 <= len(scripts) <= 16:
            raise ClosedError('Bounded synthetic scripts required.')
        for name, content in scripts.items():
            identifier(name)
            if not name.startswith('Script') or '.' in name:
                raise ClosedError('Invalid reference fixture script name.')
            text(content, 16384)
        if (not isinstance(d['initial_script'], str) or d['initial_script'] not in scripts
                or not isinstance(edges, dict) or set(edges) != set(scripts)):
            raise ClosedError('Explicit closed transition table required.')
        for source, targets in edges.items():
            if (not isinstance(targets, list) or any(not isinstance(t, str) for t in targets)
                    or len(targets) != len(set(targets)) or source in targets
                    or not set(targets) <= set(scripts)):
                raise ClosedError('Invalid closed transition table.')
        text(d['template'], 32768)
        pins = d.get('source_sha256', ACTUAL_PINS)
        if (not isinstance(pins, dict) or set(pins) != set(ACTUAL_PINS)
                or any(not isinstance(v, str) or len(v) != 64
                       or any(c not in '0123456789abcdef' for c in v) for v in pins.values())):
            raise ClosedError('Exact source SHA256 pins required.')
        if mode == 'mock':
            text(d['mock_reply'], 65536, blank=True)
        budget = Budget.parse(d['budget'])
        return cls(mode, absolute(d['reference_binding_file']), absolute(d['artifact_root']),
                   d['source_kind'], tuple(sorted(pins.items())), d['session_id'], d['initial_script'],
                   tuple(sorted(scripts.items())), tuple((k, tuple(v)) for k, v in sorted(edges.items())),
                   d['template'], budget, d.get('mock_reply', ''),
                   absolute(d['planner_binding_file']) if mode == 'real' else '')


@dataclass(frozen=True)
class Operation:
    session_id: str
    input_id: str
    generation: int
    operation_id: str
    expected_revision: int
    original_input: str = field(repr=False)
    task: str = field(repr=False)
    deadline: float

    def fingerprint(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, ensure_ascii=True,
                                         allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class ClosedReceipt:
    operation_hash: str
    status: str
    revision_before: int
    revision_after: int | None
    mode: str
    source_kind: str
    real_requests: int
    mock_requests: int
    reply_validated: bool
    reference_pins_sha256: str
    model_alias_sha256: str = ''
    planner_diagnostic: tuple = ()

    def metadata(self):
        return dict(schema='sophon.mario-closed.receipt.v1', operation_hash=self.operation_hash,
                    status=self.status, revision_before=self.revision_before,
                    revision_after=self.revision_after, requested_mode=self.mode,
                    effective_mode=self.mode, source_kind=self.source_kind,
                    real_requests=self.real_requests, mock_requests=self.mock_requests,
                    effect_scope='closed-local-script-state', durable=False,
                    reply_validated=self.reply_validated,
                    script_jump_applied=None if self.status == 'outcome_unknown' else self.status == 'jumped',
                    business_effects=False, reference_pins_sha256=self.reference_pins_sha256,
                    served_alias_sha256=self.model_alias_sha256,
                    provider_exactly_once=False, native_integration=False,
                    planner_diagnostic=dict(self.planner_diagnostic))


@dataclass
class _Claim:
    fingerprint: str
    revision_before: int
    task: asyncio.Task[ClosedReceipt] | None = None
    receipt: ClosedReceipt | None = None
    response: str = field(default='', repr=False)
    validated: bool = False
    planner_diagnostic: dict = field(default_factory=dict)


class ClosedHarness:
    def __init__(self, config: ClosedConfig):
        self.config = config
        self.revision = 0
        self.current_script = config.initial_script
        self.real_requests = 0
        self.mock_requests = 0
        self.closed = False
        self.worker_returncode = None
        self.http_closed = True
        self._used = False
        self._opened = False
        self._process = None
        self._client = None
        self._scratch = None
        self._claims = {}
        self._scope = None
        self._now = time.monotonic
        self._expires = 0
        self._model = ''
        self._url = ''
        self._dispose_lock = asyncio.Lock()
        self._operation_timeout = asyncio.timeout
        self._binding_pins = {}
        self._opening_task = None

    def _resolve(self):
        c = self.config
        binding_path = safe_path(c.reference_binding_file, 'file')
        binding, binding_hash = read_pinned_document(binding_path)
        if binding.get('role') != 'linux-test':
            raise ClosedError('Selected linux-test reference binding required.')
        root = safe_path(binding.get('mario_reference_root'), 'dir')
        allowed = safe_path(binding.get('remote_artifact_root'), 'dir')
        artifact = safe_path(c.artifact_root, 'dir')
        if (not artifact.is_relative_to(allowed) or artifact.is_relative_to(root)
                or root.is_relative_to(artifact)):
            raise ClosedError('Owned artifact containment required.')
        if c.source_kind == 'reference' and sys.platform != 'linux':
            raise ClosedError('Actual selected reference must run on Linux.')
        url, model = '', ''
        if c.mario_mode == 'real':
            planner, planner_hash = read_pinned_document(c.planner_binding_file)
            if (planner.get('role') != 'mario-planner'
                    or safe_path(planner.get('server_session_config'), 'file') != binding_path):
                raise ClosedError('Planner/reference selected-server binding mismatch.')
            url = text(planner.get('base_url'), 4096)
            model = text(planner.get('model_id'), 256)
            parts = urlsplit(url)
            if (parts.scheme not in ('http', 'https') or parts.username is not None
                    or parts.password is not None or parts.query or parts.fragment
                    or parts.path.rstrip('/') not in ('', '/v1') or not parts.port
                    or not ipaddress.ip_address(parts.hostname).is_loopback):
                raise ClosedError('Explicit credential-free loopback planner required.')
            url = url.rstrip('/')
            if not parts.path.rstrip('/'):
                url += '/v1'
        self._binding_pins = {str(binding_path): binding_hash}
        if c.mario_mode == 'real':
            self._binding_pins[c.planner_binding_file] = planner_hash
        return str(root), artifact, url, model

    @staticmethod
    def _binding_hash(path):
        path = safe_path(str(path), 'file')
        with path.open('rb') as source:
            data = source.read(IPC_BYTES + 1)
        if len(data) > IPC_BYTES:
            raise ClosedError('Binding exceeds bound.')
        return hashlib.sha256(data).hexdigest()

    def _check_bindings(self):
        for path, digest in self._binding_pins.items():
            if self._binding_hash(path) != digest:
                raise ClosedError('Selected binding changed during lifetime.')

    @staticmethod
    async def _offload(function, *args):
        task = asyncio.create_task(asyncio.to_thread(function, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise

    async def open(self):
        if self._used or self.closed:
            raise ClosedError('Harness lifetime cannot be reopened.')
        self._used = True
        self._opening_task = asyncio.create_task(self._open())
        try:
            return await asyncio.shield(self._opening_task)
        except asyncio.CancelledError:
            self._opening_task.cancel()
            await asyncio.gather(self._opening_task, return_exceptions=True)
            await self._dispose()
            raise

    async def _open(self):
        # Reserve bounded cleanup time inside the declared whole-run budget.
        self._expires = self._now() + self.config.budget.total_s - min(5, self.config.budget.total_s / 3)
        failed = False
        cancelled = False
        try:
            async with asyncio.timeout(self.config.budget.total_s):
                root, artifact, self._url, self._model = await self._offload(self._resolve)
                self._scratch = tempfile.TemporaryDirectory(prefix='closed-', dir=artifact)
                cwd = self._scratch.name
                env = os.environ.copy()
                for key in ('HOME', 'USERPROFILE', 'TMP', 'TEMP', 'TMPDIR', 'XDG_CACHE_HOME',
                            'HF_HOME', 'TORCH_HOME', 'MPLCONFIGDIR'):
                    env[key] = cwd
                env['PYTHONDONTWRITEBYTECODE'] = '1'
                worker = str(Path(__file__).with_name('mario_closed_worker.py').resolve())
                spawn = asyncio.create_task(asyncio.create_subprocess_exec(
                    sys.executable, '-I', '-B', worker, '--worker', cwd=cwd, env=env,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, limit=IPC_BYTES))
                try:
                    self._process = await asyncio.shield(spawn)
                except asyncio.CancelledError:
                    self._process = await spawn
                    raise
                result = await self._rpc('open', reference_root=root,
                    pins=dict(self.config.source_sha256), scripts=dict(self.config.scripts),
                    template=self.config.template, session_id=self.config.session_id,
                    initial_script=self.config.initial_script,
                    transitions=dict(self.config.transitions))
                if result != dict(current_script=self.current_script, revision=0):
                    raise ClosedError('Unexpected worker initial state.')
                if self.config.mario_mode == 'real':
                    import aiohttp
                    self._client = aiohttp.ClientSession(trust_env=False,
                        timeout=aiohttp.ClientTimeout(total=self.config.budget.timeout_s),
                        connector=aiohttp.TCPConnector(force_close=True),
                        cookie_jar=aiohttp.DummyCookieJar())
                    self.http_closed = False
                self._opened = True
        except asyncio.CancelledError:
            cancelled = True
        except Exception:
            failed = True
        if failed or cancelled:
            await self._dispose()
            if cancelled:
                raise asyncio.CancelledError()
            raise ClosedError('Closed harness open failed.')
        return self

    async def _rpc(self, command, **fields):
        data = json.dumps(dict(schema=IPC_SCHEMA, command=command, **fields),
                          ensure_ascii=True, allow_nan=False).encode() + b'\n'
        if len(data) > IPC_BYTES:
            raise ClosedError('Worker request exceeds IPC bound.')
        remaining = min(self.config.budget.timeout_s, self._expires - self._now())
        if remaining <= 0 or self._process is None or self._process.returncode is not None:
            raise ClosedError('Worker lifetime unavailable.')
        async with asyncio.timeout(remaining):
            self._process.stdin.write(data)
            await self._process.stdin.drain()
            raw = await self._process.stdout.readline()
        if len(raw) > IPC_BYTES or not raw.endswith(b'\n'):
            raise ClosedError('Worker protocol failed.')
        packet = strict_json(raw)
        if (not isinstance(packet, dict) or set(packet) != {'schema', 'ok', 'result'}
                or packet['schema'] != IPC_SCHEMA or packet['ok'] is not True
                or not isinstance(packet['result'], dict)):
            raise ClosedError('Worker operation failed.')
        return packet['result']

    def set_scope(self, input_id: str, generation: int):
        identifier(input_id)
        number(generation, 0, 2**53, integer=True)
        if self.closed or not self._opened:
            raise ClosedError('Harness not open.')
        scope = (input_id, generation)
        if self._scope is not None and scope != self._scope and generation <= self._scope[1]:
            raise ClosedError('Retired scope cannot be restored.')
        self._scope = scope

    def _shape(self, job):
        if type(job) is not Operation:
            raise ClosedError('Explicit operation required.')
        for value in (job.session_id, job.input_id, job.operation_id):
            identifier(value)
        number(job.generation, 0, 2**53, integer=True)
        number(job.expected_revision, 0, 2**53, integer=True)
        number(job.deadline, 0, 1e20)
        text(job.original_input, 16384)
        text(job.task, 4096)

    def _eligible(self, job, revision):
        return (not self.closed and self._opened and job.session_id == self.config.session_id
                and (job.input_id, job.generation) == self._scope and self.revision == revision
                and self._now() < min(job.deadline, self._expires))

    async def execute(self, job: Operation) -> ClosedReceipt:
        self._shape(job)
        fingerprint = job.fingerprint()
        claim = self._claims.get(job.operation_id)
        if claim is not None:
            if fingerprint != claim.fingerprint:
                raise ClosedError('Scoped operation conflict.')
            if claim.receipt is not None:
                return claim.receipt
        else:
            if not self._eligible(job, job.expected_revision):
                raise ClosedError('Operation admission fence rejected.')
            if any(c.task is not None and not c.task.done() for c in self._claims.values()):
                raise ClosedError('Another closed operation is active.')
            if len(self._claims) >= self.config.budget.requests:
                raise ClosedError('Closed run request budget exhausted.')
            claim = _Claim(fingerprint, job.expected_revision)
            self._claims[job.operation_id] = claim
            claim.task = asyncio.create_task(self._perform(job, claim))
        try:
            return await asyncio.shield(claim.task)
        except asyncio.CancelledError:
            # Cancelling ANY waiter revokes this shared operation/lifetime. A
            # second waiter cannot detach an uncertain HTTP/worker operation.
            claim.task.cancel()
            await asyncio.gather(claim.task, return_exceptions=True)
            if claim.receipt is None:
                claim.receipt = self._receipt(claim, 'outcome_unknown')
            await self._dispose()
            raise

    def _receipt(self, claim, status):
        return ClosedReceipt(claim.fingerprint, status, claim.revision_before,
                             None if status == 'outcome_unknown' else self.revision,
                             self.config.mario_mode, self.config.source_kind,
                             self.real_requests, self.mock_requests, claim.validated,
                             hashlib.sha256(json.dumps(dict(self.config.source_sha256),
                                 sort_keys=True).encode()).hexdigest(),
                             hashlib.sha256(self._model.encode()).hexdigest() if self._model else '',
                             tuple(sorted(claim.planner_diagnostic.items())))

    async def _perform(self, job, claim):
        try:
            return await self._run_operation(job, claim)
        finally:
            if claim.receipt is None:
                claim.receipt = self._receipt(claim, 'outcome_unknown')

    async def _run_operation(self, job, claim):
        status, response = 'outcome_unknown', ''
        try:
            remaining = min(job.deadline, self._expires) - self._now()
            async with self._operation_timeout(min(remaining, self.config.budget.timeout_s)):
                if not self._eligible(job, job.expected_revision):
                    status = 'fenced'
                else:
                    prepared = await self._rpc('prepare', operation=asdict(job),
                                               fingerprint=claim.fingerprint)
                    if (set(prepared) != {'prompt', 'current_script', 'revision'}
                            or prepared['revision'] != self.revision
                            or prepared['current_script'] != self.current_script):
                        raise ClosedError('Worker preparation state mismatch.')
                    text(prepared['prompt'], IPC_BYTES // 2)
                    if not self._eligible(job, job.expected_revision):
                        status = 'fenced'
                    else:
                        content = await self._complete(prepared['prompt'], job)
                        claim.planner_diagnostic['stage'] = 'reply_validation'
                        parsed = self._validate_reply(content)
                        claim.validated = True
                        claim.planner_diagnostic['stage'] = 'reply_validated'
                        if not self._eligible(job, job.expected_revision):
                            status = 'fenced'
                        else:
                            target = parsed.actions[0].target_script if parsed.actions else None
                            applied = await self._rpc('apply', operation=asdict(job),
                                fingerprint=claim.fingerprint, target=target)
                            expected = job.expected_revision + int(target is not None)
                            if applied != dict(current_script=target or self.current_script, revision=expected):
                                raise ClosedError('Worker application state mismatch.')
                            self.current_script = applied['current_script']
                            self.revision = applied['revision']
                            status = 'jumped' if target is not None else 'no_action'
                            # Application receipts survive lost speech rights.
                            # release() independently checks current scope/time.
                            response = parsed.response
        except _Rejected:
            status = 'rejected'
        except asyncio.CancelledError as error:
            self._record_http_failure(claim, error)
            claim.receipt = self._receipt(claim, 'outcome_unknown')
            raise
        except Exception as error:
            self._record_http_failure(claim, error)
            # Worker/model uncertainty poisons the lifetime. Never retry/fallback
            # or infer rollback from a missing pipe/HTTP acknowledgement.
            await self._dispose()
        claim.response = response
        claim.receipt = self._receipt(claim, status)
        return claim.receipt

    def _record_http_failure(self, claim, error: BaseException):
        # Only classify failures while HTTP is active, not worker preparation or
        # reply/application errors. These are exception buckets, NOT root causes
        # or proof of server receipt. Never inspect exception text or class names.
        diagnostic = claim.planner_diagnostic
        if diagnostic.get('stage') not in ('post', 'http_status', 'content_type', 'response_size'):
            return
        import aiohttp
        if isinstance(error, asyncio.CancelledError):
            category = 'cancelled'
        elif isinstance(error, TimeoutError):
            category = 'timeout'
        elif isinstance(error, (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch)):
            category = 'tls_error'
        elif isinstance(error, aiohttp.ClientPayloadError):
            category = 'payload_error'
        elif isinstance(error, aiohttp.ClientConnectionError):
            category = 'connection_error'
        elif isinstance(error, aiohttp.ClientError):
            category = 'client_error'
        else:
            category = 'unexpected_error'
        diagnostic['failure_category'] = category

    def _validate_reply(self, content):
        from .mario_reply import MarioReplyError, parse_mario_reply_v2
        rejected = False
        try:
            result = parse_mario_reply_v2(content, finish_reason='stop',
                allowed_scripts=set(dict(self.config.scripts)), current_script=self.current_script,
                allowed_transitions={k: set(v) for k, v in self.config.transitions})
        except MarioReplyError:
            rejected = True
        if rejected:
            raise _Rejected()
        return result

    def release(self, job: Operation) -> str:
        """Return eligible speech only; no audio/native/terminal slot is written."""
        self._shape(job)
        claim = self._claims.get(job.operation_id)
        if (claim is None or claim.fingerprint != job.fingerprint() or claim.receipt is None
                or claim.receipt.status not in ('jumped', 'no_action')
                or not self._eligible(job, claim.receipt.revision_after)):
            raise ClosedError('Closed receipt has no current speech rights.')
        return claim.response

    async def _complete(self, prompt, job):
        c = self.config
        diagnostic = self._claims[job.operation_id].planner_diagnostic
        diagnostic['stage'] = 'mock_reply' if c.mario_mode == 'mock' else 'binding'
        if c.mario_mode == 'mock':
            self.mock_requests += 1
            return c.mock_reply
        payload = dict(model=self._model, stream=False, n=1, temperature=0,
                       max_tokens=c.budget.max_tokens, response_format={'type': 'json_object'},
                       messages=[{'role': 'system', 'content': prompt +
                           '\nCLOSED harness: only nonblank response/actions=[] OR response="" and '
                           'one authorized script_jump. Never emit external skills or tool calls.'},
                           {'role': 'user', 'content': json.dumps({'task': job.task,
                               'closed_transitions': dict(c.transitions)}, ensure_ascii=True)}])
        # Validate/serialize every budget and payload BEFORE the attempted POST.
        encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode()
        if len(encoded) > IPC_BYTES:
            raise _Rejected()
        if self.real_requests >= c.budget.requests or not self._eligible(job, job.expected_revision):
            raise _Rejected()
        changed = False
        try:
            await self._offload(self._check_bindings)
        except (ClosedError, OSError):
            changed = True
        if changed:
            raise _Rejected()
        if not self._eligible(job, job.expected_revision):
            raise _Rejected()
        self.real_requests += 1  # every attempted POST, including uncertain errors
        diagnostic['stage'] = 'post'
        async with self._client.post(self._url + '/chat/completions', data=encoded,
                headers={'Content-Type': 'application/json'}, allow_redirects=False) as response:
            diagnostic['http_status'] = response.status
            diagnostic['content_type'] = (response.content_type if response.content_type in
                ('application/json', 'text/plain', 'text/html') else 'other')
            diagnostic['stage'] = 'http_status'
            if response.status != 200:
                raise _Rejected()
            diagnostic['stage'] = 'content_type'
            if response.content_type != 'application/json':
                raise _Rejected()
            diagnostic['stage'] = 'response_size'
            if response.content_length is not None and response.content_length > c.budget.response_bytes:
                raise _Rejected()
            raw = bytearray()
            async for chunk in response.content.iter_chunked(16384):
                raw.extend(chunk)
                if len(raw) > c.budget.response_bytes:
                    raise _Rejected()
        diagnostic['response_bytes'] = len(raw)
        diagnostic['stage'] = 'response_json'
        rejected = False
        try:
            envelope = strict_json(bytes(raw))
        except ClosedError:
            rejected = True
        if rejected:
            raise _Rejected()
        diagnostic['stage'] = 'envelope_root'
        if not isinstance(envelope, dict):
            raise _Rejected()
        diagnostic['stage'] = 'envelope_identity'
        if ('error' in envelope or envelope.get('model', self._model) != self._model
                or envelope.get('object', 'chat.completion') != 'chat.completion'):
            raise _Rejected()
        diagnostic['stage'] = 'envelope_choices'
        choices = envelope.get('choices')
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise _Rejected()
        choice = choices[0]
        diagnostic['stage'] = 'finish_reason'
        finish = choice.get('finish_reason')
        diagnostic['finish_reason'] = (finish if finish in
            ('stop', 'length', 'tool_calls', 'function_call', 'content_filter', 'error') else 'other')
        if finish != 'stop':
            raise _Rejected()
        diagnostic['stage'] = 'envelope_message'
        message = choice.get('message')
        if (type(choice.get('index')) is not int
                or choice['index'] != 0 or not isinstance(message, dict)
                or message.get('role') != 'assistant' or not isinstance(message.get('content'), str)
                or message.get('tool_calls') not in (None, [])
                or message.get('function_call') is not None
                or message.get('refusal') is not None):
            raise _Rejected()
        diagnostic['stage'] = 'envelope_validated'
        return message['content']

    async def _dispose(self):
        async with self._dispose_lock:
            await self._dispose_locked()

    async def _dispose_locked(self):
        self.closed = True
        self._opened = False
        if self._client is not None:
            await self._client.close()
            self.http_closed = self._client.closed
        process = self._process
        if process is not None:
            if process.stdin is not None:
                process.stdin.close()
            if process.returncode is None:
                try:
                    await asyncio.wait_for(process.wait(), .25)
                except TimeoutError:
                    if process.returncode is None:
                        try:
                            process.terminate()
                        except ProcessLookupError:
                            pass
                    try:
                        await asyncio.wait_for(process.wait(), 2)
                    except TimeoutError:
                        if process.returncode is None:
                            try:
                                process.kill()
                            except ProcessLookupError:
                                pass
                        await asyncio.wait_for(process.wait(), 2)
            self.worker_returncode = process.returncode
        if self._scratch is not None:
            # TemporaryDirectory was exclusively created/owned above, outside
            # the reference. Never clean arbitrary caller-supplied directories.
            scratch, self._scratch = self._scratch, None
            await self._offload(scratch.cleanup)

    async def close(self):
        self.closed = True
        self._opened = False
        current = asyncio.current_task()
        if self._opening_task is not None and not self._opening_task.done():
            self._opening_task.cancel()
            await asyncio.gather(self._opening_task, return_exceptions=True)
        tasks = [c.task for c in self._claims.values()
                 if c.task is not None and c.task is not current and not c.task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for claim in self._claims.values():
            if claim.receipt is None:
                claim.receipt = self._receipt(claim, 'outcome_unknown')
        await self._dispose()

    async def __aenter__(self):
        return await self.open()

    async def __aexit__(self, *_):
        await self.close()


class _Rejected(Exception):
    """A complete known rejection; no private exception escapes the boundary."""
