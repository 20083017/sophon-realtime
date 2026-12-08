"""Opt-in, task-owned S1 application observations, never public wire/log records.

mono_ms is sampled at the named application boundary before queueing disk work.
It uses this process clock, not a gateway/browser clock. Aliases identify only
the gateway session/input/call. Send is not acceptance: a matching created output
item confirms gateway/bridge acceptance only, not native KV attachment or a full
trace. session.updated remains the real serialized configuration ACK.
"""
from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
import uuid

from .mario_closed_worker import strict_json
from .s1_routes import RouteResult
from .s1_core import DEFAULT_SCRIPTS, DIRECT_SCRIPTS, ERROR_CODES
from .s1_policy import DIRECT_POLICY, DIRECT_RESULT_SCHEMA
from .s1_failures import FAILURE_CATEGORIES

SCHEMA = 'sophon.s1.application-observation.v3'
DIRECT_SCHEMA = 'sophon.s1.application-observation.v4'
MAX_EVENTS = 2048
MAX_BYTES = 4 * 1024 * 1024
MAX_EVENT_BYTES = 4096
QUEUE_SIZE = 128
MAX_SESSIONS = 10
_TOKEN = re.compile(r'^[A-Za-z0-9_-]{1,128}$')
_EVENTS = frozenset(('tool_call_proposed', 'tool_call_duplicate', 'tool_call_conflict',
    'tool_execution_completed', 'tool_execution_failed', 'tool_result_submitted',
    'response_create_submitted', 'tool_result_accepted',
    'session_configuration_completed', 'session_configuration_failed',
    'session_failure', 'application_session_closed', 'asr_observation_completed', 'asr_observation_failed'))
_RESULT_EVENTS = frozenset(('tool_execution_completed', 'tool_execution_failed',
    'tool_result_submitted', 'response_create_submitted', 'tool_result_accepted'))
_STATES = frozenset(('completed', 'rejected', 'outcome_unknown', 'stale', 'cancelled', 'proposed', 'submitted', 'duplicate'))
_ERRORS = frozenset(('queue_full', 'event_limit', 'size_limit', 'write_failed', 'invalid_observation',
    'unbound_session', 'unsettled_calls', 'operation_failed', 'duplicate', 'cleanup_failed', 'session_failure'))
_TOOLS = frozenset(('switch_script', 'mario_skill', 'mario_request'))
_SCRIPTS = frozenset(('Script_1', 'Script_4'))
_STATUSES = frozenset(('switched', 'noop', 'skill', 'final', 'rejected', 'outcome_unknown'))


class DiagnosticsError(ValueError):
    """Fixed, payload-free configuration failure."""


def validate_target(artifact_root: str, diagnostics_file: str) -> Path:
    """No writes; existing parents only, without linked/reparse ancestors."""
    invalid = False
    try:
        if type(artifact_root) is not str or type(diagnostics_file) is not str: raise ValueError()
        root, target = Path(artifact_root), Path(diagnostics_file)
        if (not root.is_absolute() or not target.is_absolute() or '..' in root.parts or
                '..' in target.parts or target == root or not target.is_relative_to(root)):
            raise ValueError()
        # Reject ADS/device/UNC forms on Windows as well as linked ancestors.
        if os.name == "nt" and (target.is_reserved() or target.drive.startswith(chr(92)) or
                any(':' in p or p.endswith((' ', '.')) for p in target.parts[1:])):
            raise ValueError()
        for part in (target, *target.parents, root, *root.parents):
            if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()): raise ValueError()
            if part.exists() and getattr(part.lstat(), 'st_file_attributes', 0) & 0x400: raise ValueError()
        if (root.resolve(strict=True) != root or not root.is_dir() or
                target.parent.resolve(strict=True) != target.parent or not target.parent.is_dir() or target.exists()):
            raise ValueError()
    except (OSError, ValueError, RuntimeError):
        invalid = True
    if invalid: raise DiagnosticsError('diagnostics-target-rejected')
    return target


def _windows_open(target):
    """CREATE_NEW, protected owner-only DACL, and no inherited broad access.

    Hold ancestor handles without FILE_SHARE_DELETE during creation to prevent
    replacement by a junction after validation. Reparse ancestors are rejected.
    """
    import ctypes
    from ctypes import wintypes
    import msvcrt
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    advapi = ctypes.WinDLL('advapi32', use_last_error=True)
    class SecurityAttributes(ctypes.Structure):
        _fields_ = [('length', wintypes.DWORD), ('descriptor', wintypes.LPVOID), ('inherit', wintypes.BOOL)]
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(SecurityAttributes), wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.LocalFree.argtypes = [wintypes.LPVOID]
    convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.LPVOID), ctypes.POINTER(wintypes.DWORD)]
    convert.restype = wintypes.BOOL
    descriptor = wintypes.LPVOID()
    handles = []
    invalid = ctypes.c_void_p(-1).value
    try:
        for parent in reversed(target.parents):
            handle = create(str(parent), 0, 3, None, 3, 0x02200000, None)
            if handle == invalid: raise OSError('diagnostics-open-rejected')
            handles.append(handle)
            if getattr(parent.lstat(), 'st_file_attributes', 0) & 0x400: raise OSError('diagnostics-open-rejected')
        if not convert('D:P(A;;FA;;;OW)', 1, ctypes.byref(descriptor), None):
            raise OSError('diagnostics-private-access-rejected')
        attributes = SecurityAttributes(ctypes.sizeof(SecurityAttributes), descriptor, False)
        handle = create(str(target), 0x40000000, 1, ctypes.byref(attributes), 1, 0x00200080, None)
        if handle == invalid: raise OSError('diagnostics-exclusive-open-rejected')
        try: return msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
        except BaseException:
            kernel.CloseHandle(handle)
            raise
    finally:
        if descriptor: kernel.LocalFree(descriptor)
        for handle in handles: kernel.CloseHandle(handle)


def _open_private(root, path):
    target = validate_target(root, path)
    if os.name == 'nt': fd = _windows_open(target)
    else:
        # Held directory fds prevent traversal races and do not follow links.
        parent = os.open(target.anchor, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in target.parts[1:-1]:
                next_parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent); parent = next_parent
            fd = os.open(target.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        finally: os.close(parent)
    try: return os.fdopen(fd, 'wb', buffering=0)
    except BaseException:
        os.close(fd)
        raise


def result_fields(result):
    """Validate the closed result envelope; project bounded evidence, never text.

    Unknown/extended fixture facts invalidate evidence rather than fabricating
    success. A planner final response is deliberately not copied.
    """
    if not isinstance(result, RouteResult): return None
    try:
        if len(result.output) > 65536: return None
        value = strict_json(result.output)
        if type(value) is not dict: return None
        direct = value.get('schema') == DIRECT_RESULT_SCHEMA
        keys = {'schema', 'status', 'context', 'result', 'error'}
        if direct: keys.add('tool_execution_policy')
        if (set(value) != keys or
                (value.get('tool_execution_policy') != DIRECT_POLICY if direct else value['schema'] != 'sophon.s1.result.v1') or
                value['status'] not in _STATUSES or direct and value['status'] == 'final' or
                result.operation_state not in ('completed', 'rejected', 'outcome_unknown') or
                type(value['context']) is not dict or value['context'].get('current_script') not in _SCRIPTS):
            return None
        context = value['context']
        spec = (DIRECT_SCRIPTS if direct else DEFAULT_SCRIPTS)[context['current_script']]
        expected_script = json.loads(json.dumps(asdict(spec)))
        if (set(context) != {'session_id', 'generation', 'current_script', 'revision', 'fields', 'synthetic', 'script'} or
                type(context['session_id']) is not str or not _TOKEN.fullmatch(context['session_id']) or
                type(result.revision) is not int or result.revision < 0 or
                type(result.generation) is not int or result.generation < 0 or
                type(context['revision']) is not int or context['revision'] != result.revision or
                type(context['generation']) is not int or context['generation'] != result.generation or
                context['synthetic'] is not True or context['script'] != expected_script or
                type(context['fields']) is not dict or set(context['fields']) != {'vehicle_id'} or
                context['fields']['vehicle_id'] not in (None, 'DEMO_CAR')):
            return None
        status = value['status']
        if (status in ('rejected', 'outcome_unknown')) != (result.operation_state != 'completed'): return None
        if status in ('rejected', 'outcome_unknown') and status != result.operation_state: return None
        if result.operation_state == 'completed':
            if value['error'] is not None or result.error is not None: return None
        elif (type(value['error']) is not str or value['error'] not in ERROR_CODES or
              value['error'] != result.error or value['result'] is not None):
            return None
        if status in ('switched', 'noop') and value['result'] is not None: return None
        facts = None
        if status == 'final':
            final = value['result']
            if (type(final) is not dict or set(final) not in ({'response'}, {'response', 'skill_result'}) or
                    type(final['response']) is not str or not final['response'].strip() or
                    len(final['response'].encode('utf-8')) > 4096): return None
        if status == 'skill' or status == 'final' and 'skill_result' in value['result']:
            facts = value['result'] if status == 'skill' else value['result']['skill_result']
            if (type(facts) is not dict or set(facts) != {'source', 'synthetic', 'vehicle_id', 'available', 'seats'} or
                    facts['source'] != 'synthetic_fixture' or facts['synthetic'] is not True or
                    facts['vehicle_id'] != 'DEMO_CAR' or facts['available'] is not True or
                    type(facts['seats']) is not int or facts['seats'] != 4):
                return None
            facts = dict(facts)
        if direct and status == 'skill' and context['fields']['vehicle_id'] != 'DEMO_CAR': return None
        fields = dict(operation_state=result.operation_state, script_after=value['context']['current_script'],
                      result_status=status, skill_result=facts,
                      context_delivery='function_call_output', context_revision=result.revision)
        if direct: fields.update(result_schema=DIRECT_RESULT_SCHEMA, tool_execution_policy=DIRECT_POLICY)
        return fields
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


class ApplicationObservation:
    def __init__(self, owner):
        self.owner = owner
        self.session_id = None
        self.tool_execution_policy = None
        self.dropped = 0
        self.errors = set()
        self.unsettled = set()
        self.complete = False
        self._close_task = None
        self.closed_at = None
        self.failure_category = None
        self._failure_emitted = False

    def sample(self):
        return self.owner.sample()

    def bind(self, session_id, *, tool_execution_policy=None):
        if tool_execution_policy not in (None, DIRECT_POLICY):
            self.fail('invalid_observation'); return
        if type(session_id) is str and _TOKEN.fullmatch(session_id) and self.session_id is None:
            self.session_id = session_id
            self.tool_execution_policy = tool_execution_policy
        else: self.fail('invalid_observation')

    def fail(self, code='operation_failed'):
        self.errors.add(code if code in _ERRORS else 'invalid_observation')
        self.complete = False

    def failure(self, category):
        """Observe the first recognized failure once, before cleanup/terminal.

        Only closed category strings are accepted. Repeated failures cannot
        replace the original boundary or turn an incomplete session into PASS.
        """
        if self._close_task is not None: return
        if type(category) is not str or category not in FAILURE_CATEGORIES:
            self.fail('invalid_observation'); return
        if self.failure_category is not None: return
        self.failure_category = category
        self.fail('session_failure')
        self.emit('session_failure', failure_category=category)

    def emit(self, event, *, input_id=None, call_id=None, tool_name=None,
             operation_state=None, script_after=None, result_status=None, skill_result=None, update_kind=None, context_delivery=None, context_revision=None, observed_at=None, failure_category=None, result_schema=None, tool_execution_policy=None, asr_observation=None):
        if self._close_task is not None: return
        if type(event) is not str:
            self.fail('invalid_observation'); return
        if observed_at is None: observed_at = self.sample()
        direct = self.tool_execution_policy == DIRECT_POLICY
        if (tool_execution_policy is not None and (not direct or tool_execution_policy != DIRECT_POLICY)
                or result_schema is not None and (not direct or result_schema != DIRECT_RESULT_SCHEMA or event not in _RESULT_EVENTS)
                or event.startswith('asr_observation_') and (not direct or input_id is None
                    or (event, asr_observation) not in (('asr_observation_completed', 'available'),
                                                       ('asr_observation_failed', 'unavailable')))
                or direct and result_status is not None and result_schema != DIRECT_RESULT_SCHEMA
                or asr_observation is not None and (not direct or not event.startswith('asr_observation_'))):
            self.fail('invalid_observation'); return
        if (event not in _EVENTS or event == 'application_session_closed' or
                (event == 'session_failure' and (type(failure_category) is not str or
                    failure_category not in FAILURE_CATEGORIES or failure_category != self.failure_category or self._failure_emitted)) or
                (event != 'session_failure' and failure_category is not None) or
                operation_state is not None and operation_state not in _STATES or
                script_after is not None and script_after not in _SCRIPTS or
                result_status is not None and result_status not in _STATUSES or
                update_kind not in (None, 'initial_session_config', 'browser_session_config') or
                (context_delivery is None) != (context_revision is None) or
                context_delivery not in (None, 'function_call_output') or
                context_revision is not None and (type(context_revision) is not int or context_revision < 0) or
                event not in _RESULT_EVENTS and (context_delivery is not None or context_revision is not None)):
            self.fail('invalid_observation'); return
        for value in (input_id, call_id):
            if value is not None and (type(value) is not str or not _TOKEN.fullmatch(value)):
                self.fail('invalid_observation'); return
        if tool_name is not None and tool_name not in _TOOLS:
            self.fail('invalid_observation'); tool_name = None
        if skill_result is not None:
            if (type(skill_result) is not dict or set(skill_result) != {'source', 'synthetic', 'vehicle_id', 'available', 'seats'} or
                    skill_result.get('source') != 'synthetic_fixture' or skill_result.get('synthetic') is not True or
                    skill_result.get('vehicle_id') != 'DEMO_CAR' or skill_result.get('available') is not True or
                    type(skill_result.get('seats')) is not int or skill_result['seats'] != 4):
                self.fail('invalid_observation'); return
            skill_result = dict(skill_result)
        if event == 'session_failure': self._failure_emitted = True
        record = self.owner.record(self, event, observed_at=observed_at, input_id=input_id, call_id=call_id, tool_name=tool_name,
            operation_state=operation_state, script_after=script_after, result_status=result_status,
            skill_result=skill_result, update_kind=update_kind,
            context_delivery=context_delivery, context_revision=context_revision, failure_category=failure_category)
        if direct:
            record.update(result_schema=result_schema, asr_observation=asr_observation)
        self.owner.enqueue(self, record)

    async def close(self):
        if self._close_task is None:
            self.closed_at = self.sample()
            self._close_task = asyncio.create_task(self.owner.finish(self))
        try: await asyncio.shield(self._close_task)
        except asyncio.CancelledError:
            await self._close_task
            raise


class ApplicationDiagnostics:
    def __init__(self, stream):
        self.stream = stream
        self.queue = asyncio.Queue(maxsize=QUEUE_SIZE + MAX_SESSIONS)
        self.sessions = 0
        self.clock_origin = 'process_' + str(os.getpid()) + '_' + uuid.uuid4().hex
        self.event_seq = 0
        self.byte_count = 0
        self.failed = False
        self._close_task = None
        self.task = asyncio.create_task(self._writer())

    @classmethod
    async def open(cls, artifact_root, diagnostics_file):
        # Shield acquisition: cancellation must not orphan an exclusive fd.
        task = asyncio.create_task(asyncio.to_thread(_open_private, artifact_root, diagnostics_file))
        try: stream = await asyncio.shield(task)
        except asyncio.CancelledError:
            stream = await task
            await asyncio.to_thread(stream.close)
            raise
        return cls(stream)

    def session(self):
        if self.sessions >= MAX_SESSIONS or self._close_task is not None:
            raise DiagnosticsError('diagnostics-session-limit')
        self.sessions += 1
        return ApplicationObservation(self)

    @staticmethod
    def sample():
        mono_ns = time.monotonic_ns()
        return datetime.now(timezone.utc).isoformat(timespec='milliseconds'), mono_ns

    def record(self, observer, event, *, observed_at=None, **fields):
        ts_utc, mono_ns = self.sample() if observed_at is None else observed_at
        self.event_seq += 1
        direct = observer.tool_execution_policy == DIRECT_POLICY
        record = dict(schema=DIRECT_SCHEMA if direct else SCHEMA, event=event, event_seq=self.event_seq,
            ts_utc=ts_utc, mono_ms=round(mono_ns / 1_000_000, 3),
            clock_domain='backend_monotonic', clock_origin=self.clock_origin,
            identity_scope='gateway_session_input_call_aliases_not_native', session_id=observer.session_id,
            input_id=None, call_id=None, tool_name=None, operation_state=None, script_after=None,
            result_status=None, skill_result=None, update_kind=None, context_delivery=None, context_revision=None, failure_category=None,
            turn_id=None, generation_id=None, delivery_id=None, speculative_release='unknown', trace_complete=False) | fields
        if direct:
            record.update(tool_execution_policy=DIRECT_POLICY, result_schema=None, asr_observation=None)
        return record

    def enqueue(self, observer, record):
        if self.failed or self._close_task is not None:
            observer.fail('write_failed'); observer.dropped += 1; return
        # Leave room for all ten authorized session-close records.
        if self.event_seq > MAX_EVENTS - MAX_SESSIONS:
            observer.fail('event_limit'); observer.dropped += 1; return
        if self.queue.qsize() >= QUEUE_SIZE:
            observer.fail('queue_full'); observer.dropped += 1; return
        try: self.queue.put_nowait((observer, record, None))
        except asyncio.QueueFull:
            observer.fail('queue_full'); observer.dropped += 1

    def _write_line(self, data):
        start = self.stream.tell()
        try:
            if self.stream.write(data) != len(data): raise OSError('diagnostics-short-write')
            self.stream.flush()
            os.fsync(self.stream.fileno())
        except Exception:
            # Do not leave a syntactically complete success terminal on failed IO.
            self.stream.seek(start); self.stream.truncate()
            raise

    async def _writer(self):
        try:
            while True:
                item = await self.queue.get()
                if item is None:
                    self.queue.task_done()
                    break
                observer, record, finished = item
                try:
                    if self.failed:
                        observer.fail('write_failed'); observer.dropped += 1
                        continue
                    if finished is not None:
                        if observer.session_id is None: observer.fail('unbound_session')
                        if observer.unsettled: observer.fail('unsettled_calls')
                        observer.complete = not observer.dropped and not observer.errors
                        record.update(diagnostics_complete=observer.complete, diagnostics_dropped=observer.dropped,
                            diagnostics_errors=len(observer.errors), diagnostics_error_codes=sorted(observer.errors),
                            unsettled_calls=len(observer.unsettled))
                    data = (json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(',', ':')) + '\n').encode('utf-8')
                    # Reserve 4KiB for each of at most ten session terminals.
                    limit = MAX_BYTES if finished is not None else MAX_BYTES - MAX_SESSIONS * MAX_EVENT_BYTES
                    if len(data) > MAX_EVENT_BYTES or self.byte_count + len(data) > limit:
                        observer.fail('size_limit'); observer.dropped += 1; continue
                    await asyncio.to_thread(self._write_line, data)
                    self.byte_count += len(data)
                except Exception:
                    self.failed = True
                    observer.fail('write_failed'); observer.dropped += 1
                finally:
                    if finished is not None and not finished.done(): finished.set_result(None)
                    self.queue.task_done()
        finally:
            try: await asyncio.to_thread(self.stream.close)
            except Exception:
                # File-close diagnostics must not escape into game handlers or
                # WebSocket exception logging with a payload-bearing OS error.
                self.failed = True

    async def finish(self, observer):
        if self._close_task is not None or self.task.done():
            observer.fail('write_failed'); return
        # Sample at application close, not at later writer scheduling.
        record = self.record(observer, 'application_session_closed', observed_at=observer.closed_at,
                             failure_category=observer.failure_category)
        finished = asyncio.get_running_loop().create_future()
        # Reserved terminal slots make enqueue immediate even under saturation:
        # the file cannot reorder this event_seq behind a later observation.
        self.queue.put_nowait((observer, record, finished))
        await finished

    async def close(self):
        if self._close_task is None: self._close_task = asyncio.create_task(self._close())
        try: await asyncio.shield(self._close_task)
        except asyncio.CancelledError:
            await self._close_task
            raise

    async def _close(self):
        await self.queue.put(None)
        await self.task


_GATEWAY_EVENTS = frozenset(('input_speech_started', 'input_last_voice_observed',
    'input_endpoint_detected', 'asr_enqueued', 'asr_worker_started', 'asr_worker_returned',
    'asr_result_observed', 'asr_transcript_published', 'asr_failed', 'asr_cancelled',
    'asr_unavailable', 'first_public_audio_send'))
_GATEWAY_FIELDS = frozenset(('input_item_id', 'response_id', 'native_request_alias',
    'detector', 'audio_phase', 'asr_status', 'sample_start', 'sample_end', 'consumed_samples',
    'sample_rate_hz', 'source_sample_rate_hz', 'sample_domain', 'position_observation',
    'gateway_endpoint_to_first_public_audio_send_ms', 'asr_queue_delay_ms',
    'asr_worker_duration_ms', 'asr_result_to_publication_ms'))


class GatewayTimingObservation(ApplicationObservation):
    """Metadata-only gateway boundaries on one process monotonic origin.

    Input endpoint is gateway detection/explicit cut, not acoustic speech end.
    ASR worker timestamps bracket the actual callable in its existing executor.
    mono_ms is the named event timestamp on owner.clock_origin, paired with
    correlation-only ts_utc. First audio is sampled AFTER the successful public
    send await, not response construction or native generation start.

    Durations are calculated from raw ns BEFORE reporting rounded milliseconds:
    - asr_queue_delay_ms: ASR task admission to actual executor callable entry.
    - asr_worker_duration_ms: before the callable to its return/raise boundary.
    - asr_result_to_publication_ms: awaited result observation to successful
      public caption send; this is not recognition duration.
    - gateway_endpoint_to_first_public_audio_send_ms: gateway endpoint detection
      to the response's first successful audio delta write for its bound input.
      If any audio precedes endpoint detection, the input's first-any signed
      duration is emitted on the later endpoint event rather than clamped.

    Half-open sample ranges describe the resampled gateway delivery domain.
    consumed_samples counts serializer-consumed samples in that successful send,
    NOT client render consumption or physical audibility. source_sample_rate_hz
    is the native chunk rate, distinct from the delivery sample_rate_hz.
    """
    def emit(self, event, *, observed_at=None, **fields):
        if self._close_task is not None: return
        if type(event) is not str or event not in _GATEWAY_EVENTS or set(fields) - _GATEWAY_FIELDS:
            self.fail('invalid_observation'); return
        for key, value in fields.items():
            if key in ('input_item_id', 'response_id', 'native_request_alias'):
                if value is not None and (type(value) is not str or not _TOKEN.fullmatch(value)):
                    self.fail('invalid_observation'); return
            elif key.endswith('_ms'):
                import math
                if value is not None and (type(value) not in (int, float) or not math.isfinite(value)
                        or value != round(value, 3)):
                    self.fail('invalid_observation'); return
            elif key in ('sample_start', 'sample_end', 'consumed_samples', 'sample_rate_hz', 'source_sample_rate_hz'):
                if type(value) is not int or value < (1 if key.endswith('_hz') else 0):
                    self.fail('invalid_observation'); return
            elif key == 'detector' and value not in ('energy', 'silero', 'explicit_cut'):
                self.fail('invalid_observation'); return
            elif key == 'audio_phase' and value not in ('before_or_without_tool_result', 'tool_result_acceptance_pending', 'after_tool_result'):
                self.fail('invalid_observation'); return
            elif key == 'asr_status' and value not in ('completed', 'failed'):
                self.fail('invalid_observation'); return
            elif key == 'sample_domain' and value != 'gateway_output_delivery':
                self.fail('invalid_observation'); return
            elif key == 'position_observation' and value != 'successful_public_send':
                self.fail('invalid_observation'); return
        sample_keys = {'sample_start', 'sample_end', 'consumed_samples', 'sample_rate_hz',
                       'sample_domain', 'position_observation'}
        if (sample_keys.intersection(fields) and not sample_keys <= set(fields)
                or event == 'first_public_audio_send' and (not sample_keys <= set(fields)
                    or fields.get('response_id') is None or fields.get('consumed_samples', 0) <= 0)):
            self.fail('invalid_observation'); return
        if 'sample_start' in fields and (fields.get('sample_end', -1) < fields['sample_start']
                or fields.get('consumed_samples') != fields['sample_end'] - fields['sample_start']):
            self.fail('invalid_observation'); return
        self.owner.enqueue(self, self.owner.record(self, event, observed_at=observed_at, **fields))


class GatewayTimingDiagnostics(ApplicationDiagnostics):
    """Opt-in journal using the same private bounded writer/cleanup owner.

    This deliberately does not change separately installed Tag logging schemas.
    Event mono_ms and durations use only this gateway journal's clock_origin.
    Native identities/release not verified here remain explicit unknowns.
    """
    def session(self):
        if self.sessions >= MAX_SESSIONS or self._close_task is not None:
            raise DiagnosticsError('diagnostics-session-limit')
        self.sessions += 1
        return GatewayTimingObservation(self)

    def record(self, observer, event, *, observed_at=None, **fields):
        ts_utc, mono_ns = self.sample() if observed_at is None else observed_at
        self.event_seq += 1
        if event == 'application_session_closed': event = 'gateway_timing_closed'
        return dict(schema='sophon.gateway.timing.v1', event=event, event_seq=self.event_seq,
            ts_utc=ts_utc, mono_ms=round(mono_ns / 1_000_000, 3),
            clock_domain='backend_monotonic', clock_origin=self.clock_origin,
            identity_scope='gateway_session_input_response_aliases_not_native',
            session_id=observer.session_id, native_session_id=None, input_item_id=None, response_id=None, native_request_alias=None,
            turn_id=None, generation_id=None, delivery_id=None,
            speculative_release='unknown', trace_complete=False) | fields
