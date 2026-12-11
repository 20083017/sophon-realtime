"""Opt-in, request-local PRIVATE tool evidence, never a parser or log sink.

SOPHON_TOOL_DIAGNOSTICS_DIR must name a NEW absolute directory beneath the
operator's private task root. Set before process startup; unset/empty is inert.
Persistence is POSIX-only
(fail closed elsewhere), off the projection/event-loop thread, with one bounded
writer per admitted session run. One lazy process inventory shares the request
budget across plugins/sessions. Session close drains only its queued writes asynchronously;
CPython joins the executor at process exit. No background model/async work.

64 requests * (64 KiB raw UTF-8 + 20 KiB JSON) + 24 * 1 KiB footers
= 5529600 bytes < 6 MiB. Independently at most 24 runs, each with at least one admission;
the first uses the configured NEW directory, later runs use .run-02 through
.run-24 sibling leaves. Paths never contain native IDs. Run footers certify
only that closed run, never the whole launch; process counters are snapshots.
An exhausted/closed/unbound admission leaves an explicit request-local rejection
and increments the bounded in-memory inventory, without rewriting a closed footer;

max 128 retained observations with independent byte/count lanes. Optional
token/caption/cache snapshots cannot use critical, call-selection or terminal
capacity; repeated identical announce observations coalesce. Critical overflow
is explicitly incomplete, while the final lifecycle observation is reserved.
Only latest accumulated info['raw'] is stored, not prompt/history/audio. Text
snapshots may be omitted at the event budget; status/limitations are explicit.
mono_ms is sampled after bounded snapshot preparation at observation, not a
duration or the engine generation timestamp. Origin is
this capture-run's process lifetime; UTC is human correlation only. A raw Stage0
finish is observed before projection/accumulation of the current delta, NOT a
claim that raw_cumulative_chars includes it. Projected finished is a separate
observation, never authoritative native completion. Completed requests require
retained native context.segment_finished evidence; interruption need not have it.
Native fence turn/request aliases are NOT client turn IDs. No clock subtraction
is performed.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import stat
import threading
import time

MAX_REQUESTS = 64
MAX_RUNS = 24
FOOTER_BYTES = 1024
_inventory = None
_inventory_lock = threading.Lock()
RAW_BYTES = 65536
METADATA_BYTES = 20480
MAX_EVENTS = 128
# Sum 14050 bytes; the remaining metadata budget holds the <=4 KiB schema,
# bounded IDs/header/footer fields. Each lane also has an independent count cap.
LANES = {'snapshot': (2400, 32), 'critical': (9200, 92),
         'selection': (650, 2), 'terminal': (1800, 1)}
PARENT_FIELDS = ('inventory_id', 'run_id', 'raw_file', 'capture_id', 'planned_request_id',
                 'native_session_id', 'native_fence_turn_id', 'native_epoch', 'clock_origin')

SNAPSHOT_EVENTS = frozenset(('stage0_text', 'caption_projection', 'cached_calls'))
OPTIONAL_LIMITATIONS = frozenset(('snapshot_event_bound', 'text_snapshot_byte_bound',
                                 'cached_calls_byte_bound', 'metadata_snapshot_bound'))


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _safe(method):
    @wraps(method)
    def observe(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except Exception:
            # Diagnostic failures, including serialization, never escape into
            # parsing/publication. Do not expose payload-bearing exceptions.
            self.limitations.add('observer_failure')
    return observe


def start_capture(plugin, info, runtime_config, request_id, fence):
    directory = os.environ.get('SOPHON_TOOL_DIAGNOSTICS_DIR')
    if not directory:
        return
    try:
        buf = info.get('buf')
        # Constrained say requests render no native tools despite session config.
        if (info.get('kind') != 'reply' or info.get('say') is not None or buf is None or not buf.input_correlation
                or buf.tool_mode != 'client' or not runtime_config.get('tools')
                or not (buf._valid_input_item_id(info.get('input_item_id'))
                        or buf._valid_input_item_id(buf.input_item_id))):
            return
        # plan_append is already run in the existing to_thread executor.
        # _spec_lock serializes lazy admission; capture never takes buf.lock.
        with plugin._spec_lock:
            global _inventory
            with _inventory_lock:
                if _inventory is None:
                    _inventory = CaptureInventory(directory)
                inventory = _inventory
            plugin._tool_capture_inventory = inventory
            cap, rejection = inventory.admit(plugin, directory, request_id, fence, runtime_config['tools'])
            if cap is not None:
                plugin._tool_capture_run = cap.run  # latest admission, not close ownership
                info['_tool_capture'] = cap
                cap.header['owner_origin'] = ('tool_continuation' if info.get('_tool_followup_origin') else 'audio')
                cap.provenance(info)
                cap.decision(info, 'admission', 'request_admitted')
            else:
                info['_tool_capture_rejection'] = rejection
    except Exception:
        info['_tool_capture_rejection'] = 'capture_admission_failure'


def accepted_result(state, step):
    """Caller holds buf.lock, AFTER the first receipt was accepted.

    Retain only registered publication metadata with the existing call/history
    lifetime; never retain a request/capture object, output, bridge key or audio.
    No diagnostic failure may change the factual receipt/follow-up decision.
    """
    try:
        origin = state.get('_tool_origin')
        if origin is None or state.get('accepted') is not True:
            return
        link = json.loads(_json(origin))
        if (link['call_id'] != state['call']['id'] or link['call_generation'] != state['gen']
                or link['request_input_item_id'] != step.get('input_item_id')):
            return
        ns = time.monotonic_ns()
        link['receipt'] = dict(call_id=link['call_id'], call_generation=state['gen'],
            request_input_item_id=link['request_input_item_id'], accepted=True,
            output_sha256=hashlib.sha256(state['output'].encode('utf-8')).hexdigest(),
            ts_utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
            mono_ms=round(ns / 1_000_000, 3), clock_domain='backend_monotonic',
            clock_origin=link['parent']['clock_origin'])
        step['_tool_continuation'] = link
    except Exception:
        pass  # Missing proof is explicitly incomplete at continuation admission.


def close_session(plugin, session_id):
    inventory = getattr(plugin, '_tool_capture_inventory', None)
    if inventory is not None:
        with plugin._spec_lock:
            inventory.close_session(plugin, session_id)


class CaptureInventory:
    """One process-wide, finite inventory; never reset by session close or env changes."""
    def __init__(self, directory):
        self.directory = directory
        self.inventory_id = f'pid-{os.getpid()}-capture-{time.monotonic_ns()}'
        self.runs = []
        self.requests_admitted = 0
        self.requests_rejected = 0
        self.lock = threading.RLock()

    def admit(self, plugin, directory, request_id, fence, tools):
        with self.lock:
            session_id = getattr(fence, 'session_id', None)
            # Exact fence ID, bounded for the <=1 KiB footer. Never a filename,
            # current-latch repair or wall-time correlation.
            valid_session = isinstance(session_id, str) and bool(session_id) and len(_json(session_id)) <= 128
            path = Path(directory)
            valid_directory = path.is_absolute() and '..' not in path.parts and len(path.parts) >= 3
            run = next((r for r in self.runs if r.plugin is plugin and r.native_session_id == session_id), None)
            rejection = ('capture_directory_changed' if directory != self.directory else
                         'capture_directory_invalid' if not valid_directory else
                         'native_session_unbound' if not valid_session else
                         'session_closed' if run is not None and run.closed else
                         'process_request_limit' if self.requests_admitted >= MAX_REQUESTS else
                         'process_run_limit' if run is None and len(self.runs) >= MAX_RUNS else None)
            if rejection is not None:
                self.requests_rejected = min(2**53, self.requests_rejected + 1)
                if run is not None and not run.closed:
                    run.requests_rejected = min(2**53, run.requests_rejected + 1)
                return None, rejection
            if run is None:
                index = len(self.runs) + 1
                directory = self.directory if index == 1 else str(path.with_name(path.name + f'.run-{index:02d}'))
                run = CaptureRun(directory, inventory=self, run_index=index,
                                 plugin=plugin, native_session_id=session_id)
            cap = run.admit(request_id, fence, tools)
            if run not in self.runs:
                self.runs.append(run)
            self.requests_admitted += 1
            return cap, None

    def snapshot(self):
        with self.lock:
            return dict(process_requests_admitted=self.requests_admitted,
                        process_requests_rejected=self.requests_rejected,
                        process_runs_created=len(self.runs))

    def close_session(self, plugin, session_id):
        with self.lock:
            for run in self.runs:
                if run.plugin is plugin and run.native_session_id == session_id:
                    run.close()


class CaptureRun:
    def __init__(self, directory, *, inventory=None, run_index=1, plugin=None, native_session_id=None):
        self.directory = directory
        self.inventory = inventory
        self.plugin = plugin
        self.native_session_id = native_session_id
        self.run_index = run_index
        self.run_id = f'run-{run_index:02d}'
        self.origin = inventory.inventory_id if inventory is not None else f'pid-{os.getpid()}-capture-{time.monotonic_ns()}'
        self.lock = inventory.lock if inventory is not None else threading.RLock()
        self.requests = []
        self.futures = []
        self.executor = None
        self.closed = False
        self.root_identity = None
        self.failed = False
        self.requests_rejected = 0

    def admit(self, request_id, fence, tools):
        with self.lock:
            if self.closed:
                return None
            if len(self.requests) >= MAX_REQUESTS:
                self.requests_rejected = min(2**53, self.requests_rejected + 1)
                return None
            cap = RequestCapture(self, len(self.requests) + 1, request_id, fence, tools)
            self.requests.append(cap)
            return cap

    def submit(self, cap):
        with self.lock:
            if self.closed:
                cap.persistence_status = 'failed'
                cap.limitations.add('writer_closed')
                return
            if self.executor is None:
                self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='private-tool-capture')
            # At most one immutable payload per admitted request, no per-chunk I/O.
            raw, metadata = cap.raw, cap.metadata_bytes()
            def write_request():
                try:
                    self._write(cap.index, raw, metadata)
                    cap.persistence_status = 'written'
                except Exception:
                    cap.persistence_status = 'failed'
                    cap.limitations.add('persistence_failure')
            self.futures.append(self.executor.submit(write_request))

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            if not self.requests:
                return
            # Freeze admission at close, not at a later worker callback after
            # another session may already have been admitted.
            inventory_snapshot = self.inventory.snapshot() if self.inventory is not None else {}
            if self.executor is None:
                try:
                    self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='private-tool-capture')
                except Exception:
                    self.failed = True
                    for cap in self.requests: cap.limitations.add('writer_close_failure')
                    return
            if self.executor is not None:
                def write_status():
                    try:
                        ns = time.monotonic_ns()
                        documents = [c.document() for c in self.requests]
                        summary = dict(schema='sophon.private_tool_capture_run.v1', status='closed',
                            inventory_id=self.origin, run_id=self.run_id, run_index=self.run_index,
                            native_session_id=self.native_session_id, inventory_complete=False,
                            capture_scope='admitted_before_close',
                            capture_complete=not self.requests_rejected and all(d['capture_complete'] and
                                c.persistence_status == 'written' for c, d in zip(self.requests, documents)),
                            **inventory_snapshot,
                            ts_utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                            mono_ms=round(ns / 1_000_000, 3), clock_domain='backend_monotonic', clock_origin=self.origin,
                            requests_admitted=len(self.requests), requests_rejected=self.requests_rejected,
                            request_limit=MAX_REQUESTS, request_limit_reached=self.requests_rejected > 0,
                            requests_finished=sum(c.finished for c in self.requests),
                            requests_written=sum(c.persistence_status == 'written' for c in self.requests),
                            requests_failed=sum(c.persistence_status == 'failed' for c in self.requests),
                            requests_incomplete=sum(not c.finished or bool(c.limitations) or c.persistence_status != 'written' for c in self.requests),
                            requests_critical_incomplete=sum(not c.document()['critical_trace_complete'] or c.persistence_status != 'written' for c in self.requests),
                            requests_snapshot_incomplete=sum(not c.document()['snapshot_complete'] for c in self.requests))
                        self._write(None, b'', _json(summary))  # <=1 KiB, never overwritten
                    except Exception:
                        self.failed = True
                try:
                    try:
                        self.futures.append(self.executor.submit(write_status))
                    finally:
                        self.executor.shutdown(wait=False)  # queued finite writes retain their owner
                except Exception:
                    self.failed = True
                    for cap in self.requests: cap.limitations.add('writer_close_failure')

    def wait(self, timeout):
        """Offline checks/explicit non-event-loop callers only."""
        _, pending = wait(self.futures, timeout=timeout)
        if pending:
            raise TimeoutError('private capture writer pending')

    def _write(self, index, raw, metadata):
        if self.failed:
            raise OSError('private capture disabled after write failure')
        fd = None
        try:
            if len(raw) > RAW_BYTES or len(metadata) > (FOOTER_BYTES if index is None else METADATA_BYTES):
                raise OSError('private capture byte bound')
            if os.name != 'posix' or not os.path.isabs(self.directory):
                raise OSError('private capture requires an absolute POSIX path')
            path = Path(self.directory)
            if '..' in path.parts or len(path.parts) < 3:
                raise OSError('invalid private capture directory')
            # Walk with held directory FDs: resolve/check/open would allow a
            # symlink replacement race. Never chmod or reuse existing files.
            fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
            for part in path.parts[1:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd); fd = child
            if self.root_identity is None:
                os.mkdir(path.name, 0o700, dir_fd=fd)  # existing root is refused
            child = os.open(path.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd); fd = child
            st = os.fstat(fd)
            identity = (st.st_dev, st.st_ino)
            if (st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700
                    or self.root_identity is not None and identity != self.root_identity):
                raise OSError('private capture directory identity/permissions')
            self.root_identity = identity
            files = [('capture-status.json', metadata)] if index is None else [
                (f'request-{index:02d}.raw.txt', raw), (f'request-{index:02d}.json', metadata)]
            for name, payload in files:
                file_fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
                with os.fdopen(file_fd, 'wb') as stream:
                    fst = os.fstat(stream.fileno())
                    if (not stat.S_ISREG(fst.st_mode) or fst.st_nlink != 1 or fst.st_uid != os.getuid()
                            or stat.S_IMODE(fst.st_mode) != 0o600):
                        raise OSError('private capture file identity/permissions')
                    stream.write(payload)
        except Exception:
            self.failed = True
            raise
        finally:
            if fd is not None:
                os.close(fd)


class RequestCapture:
    def __init__(self, run, index, request_id, fence, tools):
        self.run, self.index = run, index
        self.raw = b''
        self.status = 'in_progress'
        self.persistence_status = 'not_submitted'
        self.limitations = set()
        self.events = []
        self.event_bytes = 0
        self.lane_bytes = dict.fromkeys(LANES, 0)
        self.lane_counts = dict.fromkeys(LANES, 0)
        self.event_seq = 0
        self.decision_seen = set()  # <=32 fingerprints, no retained payloads
        self.critical_repeats_suppressed = 0
        self.stage0_boundaries = set()  # <=8 raw/projected boundary aliases, never text
        self.stage0_completion_observed = False
        self.finished = False
        self.raw_chars = 0
        schema = _json(tools)
        self.header = dict(schema='sophon.private_tool_capture.v1', planned_request_id=request_id,
            inventory_id=run.origin, run_id=run.run_id, run_index=run.run_index,
            native_session_id=getattr(fence, 'session_id', None),
            native_fence_turn_id=getattr(fence, 'turn_id', None), native_epoch=getattr(fence, 'epoch', None),
            session_id=None, turn_id=None, generation_id=None, delivery_id=None,
            trace_complete=False, clock_domain='backend_monotonic', clock_origin=run.origin,
            schema_sha256=hashlib.sha256(schema).hexdigest(),
            schema_hash_encoding='UTF-8 JSON sorted keys compact separators ensure_ascii=false',
            normalized_tools=tools if len(schema) <= 4096 else None,
            completion_text_contract='RequestOutputKind.DELTA; accumulated by product without deduplication',
            raw_file=f'request-{index:02d}.raw.txt')
        self.header['capture_id'] = hashlib.sha256(_json(
            [self.header[k] for k in ('inventory_id', 'run_id', 'raw_file')])).hexdigest()
        self.header = json.loads(_json(self.header))  # freeze at admission
        if len(schema) > 4096:
            self.limitations.add('schema_omitted_byte_bound')
        self._event('request_start')

    def _event(self, event, **fields):
        if self.finished:
            return
        lane = ('terminal' if fields.get('phase') == 'terminal' else
                'selection' if event == 'calls_selection' else
                'snapshot' if event in SNAPSHOT_EVENTS else 'critical')
        if event == 'publication_decision' and lane != 'terminal':
            signature = hashlib.sha256(_json(fields)).digest()
            if signature in self.decision_seen:
                self.critical_repeats_suppressed = min(2**53, self.critical_repeats_suppressed + 1)
                return
            if len(self.decision_seen) >= 32:
                self.limitations.add('critical_event_bound')
                return
            self.decision_seen.add(signature)
        ns = time.monotonic_ns()
        for key, value in fields.items():
            if isinstance(value, str) and (len(value) > 2048 or len(value.encode('utf-8')) > 2048):
                fields[key] = value[:2048].encode('utf-8')[:2048].decode('utf-8', errors='ignore')
                self.limitations.add('text_snapshot_byte_bound' if lane == 'snapshot' else 'critical_field_bound')
        self.event_seq += 1
        row = dict(event=event, event_seq=self.event_seq,
            ts_utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
            mono_ms=round(ns / 1_000_000, 3), clock_domain='backend_monotonic',
            clock_origin=self.run.origin, **fields)
        size = len(_json(row)) + 1
        byte_limit, count_limit = LANES[lane]
        if self.lane_counts[lane] >= count_limit or self.lane_bytes[lane] + size > byte_limit:
            self.limitations.add(lane + '_event_bound')
            return
        self.events.append(row)
        self.event_bytes += size
        self.lane_bytes[lane] += size
        self.lane_counts[lane] += 1
        return True

    def _raw(self, info):
        text = info.get('raw', '')
        self.raw_chars = len(text)
        self.raw = text[:RAW_BYTES].encode('utf-8')[:RAW_BYTES]
        self.raw = self.raw.decode('utf-8', errors='ignore').encode('utf-8')
        if len(self.raw.decode('utf-8')) != len(text):
            self.limitations.add('raw_byte_bound')

    @_safe
    def provenance(self, info):
        """Frozen buffer witnesses, NOT state sampled later under spec_lock.

        Source timestamps keep their own process clock origin. The enclosing
        event timestamps admission observation; neither is engine completion.
        These records use the existing critical byte lane, before optional text.
        A bound miss is explicit, never silently promoted to complete evidence.
        """
        rows = info.get('_input_owner_witnesses', ())
        complete = info.get('_input_owner_witness_complete') is True
        if len(rows) > 5:
            complete = False
        if not complete:
            self.limitations.add('owner_witness_incomplete')
        self._event('input_owner_provenance', source_witnesses=json.loads(_json(rows[:5])),
            source_witness_complete=complete, request_input_item_id=info.get('input_item_id'),
            mapping='native_buffer_to_planned_request',
            observation='source_snapshots_before_request_allocation_and_planner_entry')
        self.continuation(info)

    @_safe
    def call_origin(self, call, generation, owner):
        """Snapshot successful publication at registration, under buf.lock.

        Late receipts do not mutate the immutable parent file. The child carries
        this reference; a consumer must verify the actual parent independently.
        """
        pushes = [e for e in self.events if e.get('reason') == 'bridge_push_returned'
                  and e.get('call_id') == call['id']]
        if (len(pushes) != 1 or pushes[0].get('call_generation') != generation
                or pushes[0].get('request_input_item_id') != owner or owner is None):
            return
        return dict(schema='sophon.tool_continuation.v1',
            parent={k: self.header[k] for k in PARENT_FIELDS}, call_id=call['id'],
            call_generation=generation, publication_event_seq=pushes[0]['event_seq'],
            request_input_item_id=owner, source='registered_call_accepted_result')

    @_safe
    def continuation(self, info):
        if self.header.get('owner_origin') != 'tool_continuation':
            return
        link = info.get('_tool_continuation')
        if not isinstance(link, dict) or not isinstance(link.get('receipt'), dict):
            self.limitations.add('continuation_provenance_missing')
            return
        parent, receipt = link.get('parent', {}), link['receipt']
        if (link.get('schema') != 'sophon.tool_continuation.v1'
                or set(parent) != set(PARENT_FIELDS)
                or parent.get('inventory_id') != self.header['inventory_id']
                or parent.get('run_id') != self.header['run_id']
                or parent.get('native_session_id') != self.header['native_session_id']
                or parent.get('native_epoch') != self.header['native_epoch']
                or parent.get('clock_origin') != self.header['clock_origin']
                or parent.get('raw_file', '') >= self.header['raw_file']
                or link.get('request_input_item_id') != info.get('input_item_id')
                or receipt.get('accepted') is not True
                or receipt.get('request_input_item_id') != info.get('input_item_id')):
            self.limitations.add('continuation_provenance_invalid')
            return
        self._event('tool_continuation_provenance', **json.loads(_json(link)))

    @_safe
    def stage0(self, info, delta, native_request, finished):
        if self.finished:
            return
        self._raw(info)  # immediately after accumulation, BEFORE cut_tool
        # Native output identity/lifecycle is critical even when every optional
        # text snapshot is clipped. These aliases are observed, not timing joins.
        for boundary in ('first_output', 'projected_finished') if finished else ('first_output',):
            key = (native_request, boundary)
            if key in self.stage0_boundaries:
                continue
            if len(self.stage0_boundaries) >= 8:
                self.limitations.add('critical_alias_bound')
                break
            self.stage0_boundaries.add(key)
            self._event('stage0_lifecycle', native_output_request_id=native_request,
                boundary=boundary, stage_id=0, stage_finished=finished,
                raw_cumulative_chars=len(info.get('raw', '')),
                speculative_release=('dropped' if info.get('dropped') else
                    'released' if info.get('released') else 'held') if info.get('spec') else 'non_speculative')
        self._event('stage0_text', native_output_request_id=native_request,
            stage_id=0, stage_finished=finished, completion_text=delta,
            raw_cumulative_chars=len(info.get('raw', '')))

    @_safe
    def stage0_complete(self, info, native_request, context, mapping):
        """Actual raw hook only; no text accumulation, parsing or publication.

        Native context identity is checked against the frozen admission fence,
        never a current buffer latch. Missing session identity fails closed;
        fence epoch/turn are additionally checked when supplied by the context.
        """
        if self.finished or getattr(context, 'segment_finished', None) is not True:
            return
        identity = getattr(context, 'identity', None)
        if getattr(identity, 'session_id', None) != self.header['native_session_id']:
            return
        fence = getattr(identity, 'fence', None)
        for name, header_name in (('epoch', 'native_epoch'), ('turn_id', 'native_fence_turn_id')):
            if fence is not None and hasattr(fence, name) and getattr(fence, name) != self.header[header_name]:
                return
        key = (native_request, 'stage_finished')
        if key in self.stage0_boundaries:
            return
        if len(self.stage0_boundaries) >= 8:
            self.limitations.add('critical_alias_bound')
            return
        self.stage0_boundaries.add(key)
        release = ('dropped' if info.get('dropped') else
                   'fenced' if info.get('speech_fenced') else
                   'non_speculative' if info.get('spec') is False else
                   ('released' if info.get('released') is True else
                    'held' if info.get('released') is False else 'unknown') if info.get('spec') is True else
                   'unknown')
        retained = self._event('stage0_lifecycle', native_output_request_id=native_request,
            boundary='stage_finished', stage_id=0, stage_finished=True,
            completion_source='native_duplex_output_context.segment_finished', mapping=mapping,
            raw_cumulative_chars=len(info.get('raw', '')),
            raw_text_observation='before_current_output_projection', speculative_release=release)
        if retained:
            self.stage0_completion_observed = True

    @_safe
    def caption(self, info, native_request, previous, delta, route):
        self._event('caption_projection', native_output_request_id=native_request,
            assistant_text_cumulative=info.get('a_text', ''), caption_previous=previous,
            caption_cumulative=info.get('shown', ''), caption_delta=delta,
            projection_route=route, observation='before_framework_handoff_not_client_receipt')

    def parser_observer(self, phase):
        @_safe
        def candidate(capture, values):
            capture._event('parser_candidate', phase=phase, **values)
        return lambda values: candidate(self, values)

    @_safe
    def decision(self, info, phase, reason, **fields):
        buf = info.get('buf')
        owner = info.get('input_item_id')
        self._event('publication_decision', phase=phase, reason=reason,
            request_input_correlation=info.get('input_correlation') is True,
            request_input_item_id=owner, current_input_item_id=getattr(buf, 'input_item_id', None),
            request_owner_retired=owner in getattr(buf, 'input_retired', ()),
            input_suppressed=bool(info.get('input_suppressed')),
            input_superseded=bool(info.get('input_superseded')),
            announced=bool(info.get('announced')), dropped=bool(info.get('dropped')),
            speculative_release=('dropped' if info.get('dropped') else
                'released' if info.get('released') else 'held') if info.get('spec') else 'non_speculative',
            speech_fenced=bool(info.get('speech_fenced')),
            cached_calls_present='calls' in info, cached_call_count=len(info.get('calls') or []), **fields)

    @_safe
    def cache(self, info):
        calls = info.get('calls') or []
        # The selected cache, not a fresh parse of raw (IDs must remain stable).
        self._event('cache_summary', count=len(calls))
        snapshot = _json(calls)
        if len(snapshot) > 2048:
            self.limitations.add('cached_calls_byte_bound')
            self._event('cached_calls', count=len(calls), calls=None)
        else:
            self._event('cached_calls', count=len(calls), calls=json.loads(snapshot))

    @_safe
    def selection(self, source, pre_filter_count, post_filter_count):
        self._event('calls_selection', source=source, pre_filter_count=pre_filter_count,
                    post_filter_count=post_filter_count)

    @_safe
    def finish(self, info, status):
        if self.finished:
            return
        self._raw(info)
        self.decision(info, 'terminal', status,
            publish_reason=info.get('_tool_publish_reason', 'not_evaluated'),
            parser_ran=bool(info.get('_tool_parser_ran')),
            pre_filter_count=info.get('_tool_pre_filter_count', 0),
            post_filter_count=info.get('_tool_post_filter_count', 0),
            published_count=info.get('_tool_published_count', 0))
        if status == 'completed' and not self.stage0_completion_observed:
            self.limitations.add('stage0_completion_missing')
        self.status = status
        self.finished = True
        self.run.submit(self)

    def document(self):
        critical_limits = self.limitations - OPTIONAL_LIMITATIONS
        return dict(self.header, status=self.status, limitations=sorted(self.limitations),
            retention_contract='reserved_lanes_v2',
            raw_observed_chars=self.raw_chars, raw_captured_bytes=len(self.raw),
            raw_sha256=hashlib.sha256(self.raw).hexdigest(),
            raw_truncated='raw_byte_bound' in self.limitations,
            text_snapshots_truncated=bool(self.limitations & OPTIONAL_LIMITATIONS),
            snapshot_complete=not bool(self.limitations & OPTIONAL_LIMITATIONS),
            critical_events_truncated=any(x.endswith('_event_bound') and x != 'snapshot_event_bound'
                                          for x in self.limitations),
            critical_trace_complete=self.finished and not critical_limits,
            critical_repeats_suppressed=self.critical_repeats_suppressed,
            events_truncated=any(x.endswith('_event_bound') for x in self.limitations),
            capture_complete=self.finished and not self.limitations,
            artifact_validation='JSON must fully decode; raw file size and SHA256 must match',
            requests_admitted=len(self.run.requests), request_limit=MAX_REQUESTS, events=self.events)

    def metadata_bytes(self):
        payload = _json(self.document())
        if len(payload) > METADATA_BYTES:
            # Optional fields never evict critical evidence. Keep a fail-closed
            # signal if even the reserved critical/header contract cannot fit.
            self.limitations.add('metadata_snapshot_bound')
            self.events = [e for e in self.events if e['event'] not in SNAPSHOT_EVENTS]
            payload = _json(self.document())
        if len(payload) > METADATA_BYTES:
            self.limitations.add('metadata_critical_bound')
            self.header['normalized_tools'] = None
            payload = _json(self.document())
        if len(payload) > METADATA_BYTES:
            raise ValueError('private capture metadata bound')
        return payload
