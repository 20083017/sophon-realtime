"""Metadata-only Sophon records. Keep the separately installed Tag copy identical.

Only callers select metadata; this is not a general payload redactor. No payload
serialization, traceback, credential-derived identity, sink or thread is added.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import math
import os
import re
import threading
import time

_IDS = frozenset(('gateway_session', 'native_session', 'input_item', 'response_id',
                  'native_request', 'planned_request', 'call_id', 'delegation_id',
                  'control_id', 'owner_id', 'owner_buffer', 'capture_id', 'run_id', 'update_id', 'clock_origin',
                  'session_id', 'turn_id', 'generation_id', 'delivery_id', 'planned_request_id', 'client_request_id'))
# These owner operands preserve JSON null, distinct from a real ID named unbound.
_OWNER_IDS = frozenset(('utt_input_item_id_before', 'utt_input_item_id_after',
                        'contributing_input_item_id', 'previous_input_item_id',
                        'current_input_item_id', 'source_input_item_id', 'payload_input_item_id'))
_NUMBERS = frozenset(('epoch', 'revision', 'generation', 'turn', 'count', 'byte_count',
                      'audio_samples', 'audio_bytes', 'text_chars', 'chunks', 'rate',
                      'attempt', 'step', 'status_code', 'queue_size', 'suppressed',
                      'threshold', 'probability', 'backchannel_probability', 'speech_ms',
                      'silence_ms', 'audio_ms', 'position_ms', 'history_count', 'elapsed_ms',
                      'mono_ms', 'http_timeout_ms', 'http_open_headers_ms', 'http_body_read_ms',
                      'warmup_turn_check_ms', 'warmup_realtime_ms', 'warmup_ready_ms', 'completed_checks',
                      'initial_attempts', 'initial_completed', 'realtime_attempts', 'realtime_completed', 'audio_chunks',
                      'pre_filter_count', 'post_filter_count', 'published_count', 'owner_observation_seq', 'owner_utterance_seq'))
_FLAGS = frozenset(('has_tools', 'has_history', 'has_instructions', 'interruptible', 'eligible',
                    'request_owner_present', 'current_owner_present', 'input_owner_current', 'input_correlated',
                    'input_suppressed', 'input_superseded', 'parser_ran', 'has_cached_calls',
                    'utt_input_seen_before', 'utt_input_seen_after', 'source_owner_verified', 'previous_owner_retired',
                    'owner_witness_complete', 'completed', 'accepted', 'capture_dir', 'capture_wav', 'trace_complete', 'has_audio', 'strict_status', 'native_mapping_verified'))
_LABEL_FIELDS = frozenset(('reason', 'mapping', 'operation', 'direction', 'detector',
                          'position_source', 'playback', 'native_stop', 'native_drain',
                          'history', 'model_source', 'model_role', 'level', 'control_mode', 'control_status',
                          'http_phase', 'response_status', 'speculative_release', 'selection_source', 'owner_boundary', 'owner_source'))
_LABELS = frozenset('''first_assignment null_transition recovery_decision reservation_creation planner_entry
preroll frame recovery payload same_owner previous_unbound source_unbound cross_owner merge_expired witness_limit
exact prefix_compat local_owner unbound unknown estimated client_claimed
unsupported unverified fenced accepted not_accepted receipt followup generation gateway_send
request response connect update close say tool_result poll capabilities claim cancel truncate release
input output energy silero INFO DEBUG configured reported asr backoffice stage_0 stage_2
local_only opt_in disabled retired malformed capacity duplicate conflict stale superseded
closed disconnected transport timeout invalid_receipt invalid_capabilities invalid_target
not_current owner_changed not_registered not_published result_size no_query grounding binding
feedback_limit queue_full snapshot_unavailable invalid_proposal contract_changed query_unavailable
non_interruptible_say released held fallback merge resume rollback speculative minimum_pause
not_allowed not_ready exhausted retry rejected unchanged business_run external_unobserved
clarification evidence in_flight context_changed capture_enabled unavailable ignored completed
failed cancelled start stop native_error engine_cancel gateway_vad no_binding replay_limit
short_sound turn_threshold request_planned output_matched refusal protocol local_invalidation
send_failure cleanup_incomplete cleanup_complete invalid_json private_capture schema name arguments query_conflict query_replaced delegation_conflict delegation_invalid
open_headers body_read models turn_check incomplete non_speculative dropped
input_unbound input_stale input_superseded input_suppressed speech_fenced already_announced
no_calls no_bridge mock_mode bridge_queued bridge_push_failed request_admitted not_evaluated
announced_cache parsed_at_finish interrupted_no_parse finish_failed superseded_muted superseded_unreleased
delegation_limit response_finished query_unnegotiated query_snapshot_invalid server_error server_closed client_failed'''.split())
_EXCEPTIONS = frozenset(('TimeoutError', 'ValueError', 'TypeError', 'RuntimeError', 'OSError',
                         'ConnectionError', 'ConnectionClosed', 'ConnectionClosedError',
                         'ConnectionClosedOK', 'CancelledError', 'ClientError', 'JSONDecodeError',
                         'UnicodeError', 'OtherError', 'URLError', 'HTTPError'))
_TOKEN = re.compile(r'[A-Za-z0-9_.:-]{1,128}\Z')
_CLOCK_ORIGIN = f'module-{time.monotonic_ns()}'


class _LevelBridge(logging.Handler):
    """Forward only records filtered by inherited handler levels, without changing them."""
    def __init__(self, targets):
        super().__init__()
        self.targets = targets

    def emit(self, record):
        forwarded = getattr(record, "_sophon_forwarded", None)
        if forwarded is None:
            forwarded = record._sophon_forwarded = set()
        for target in self.targets:
            if record.levelno < target.level and id(target) not in forwarded:
                forwarded.add(id(target))
                try:
                    target.handle(record)
                except Exception:
                    # A diagnostic sink must not interrupt product work or other sinks.
                    pass


def configure(logger):
    level = os.environ.get('SOPHON_LOG_LEVEL', 'INFO')
    if level not in ('INFO', 'DEBUG'):
        raise ValueError('SOPHON_LOG_LEVEL must be INFO or DEBUG')
    logger.setLevel(getattr(logging, level))
    # Respect existing destinations/formatters/filters, including vLLM init_logger.
    # Logger ancestor levels do not filter propagation, but handler levels do.
    targets, node = [], logger
    bridged = set()
    while node is not None:
        for handler in node.handlers:
            if getattr(handler, '_sophon_level_bridge', False):
                bridged.update(handler.targets)
            else:
                targets.append(handler)
        if not node.propagate:
            break
        node = node.parent
    targets = [h for h in targets if h not in bridged]
    if targets:
        bridge = _LevelBridge(targets)
        bridge._sophon_level_bridge = True
        logger.addHandler(bridge)
    return level


def _metadata(fields):
    result = {}
    omitted = False
    for key, value in fields.items():
        if value is None:
            if key in _OWNER_IDS:
                result[key] = None
            continue
        valid = False
        if key in _IDS or key in _OWNER_IDS:
            valid = type(value) is str and _TOKEN.fullmatch(value) is not None and not value.startswith('bk_')
        elif key in _NUMBERS:
            valid = type(value) in (int, float) and 0 <= value <= 2**53 and math.isfinite(value)
        elif key in _FLAGS:
            valid = type(value) is bool
        elif key in _LABEL_FIELDS:
            valid = type(value) is str and value in _LABELS
        elif key == 'clock_domain':
            valid = type(value) is str and value == 'backend_monotonic'
        elif key == 'notice':
            valid = type(value) is str and value == 'Sophon Live gateway on'
        elif key == 'policy':
            valid = type(value) is str and value in ('K1', 'K2')
        elif key == 'exception_type':
            valid = type(value) is str and value in _EXCEPTIONS
        elif key in ('configured_model', 'reported_model'):
            # Paths, URLs and repository references are not safe model labels.
            valid = type(value) is str and len(value) <= 64 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', value) is not None
        if valid:
            result[key] = value
        else:
            omitted = True
    if omitted:
        result['metadata_omitted'] = True
    return result


def emit(logger, component, event, phase, outcome, *, debug=False, **fields):
    try:
        level = logging.DEBUG if debug else logging.INFO
        if not logger.isEnabledFor(level):
            return
        # These four names are source constants, never upstream event/payload names.
        names = (component, event, phase, outcome)
        if any(type(v) is not str or _TOKEN.fullmatch(v) is None for v in names):
            return
        record = dict(schema='sophon.log.v1', timestamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                      pid=os.getpid(), thread=threading.get_ident(), component=component,
                      event=event, phase=phase, outcome=outcome)
        metadata = _metadata(fields)
        if 'mono_ms' in metadata:
            # Opt-in timed traces only; preserve the legacy envelope/default output.
            record['ts_utc'] = record['timestamp']
        # Omit rather than truncate identities; never turn distinct IDs into a join.
        for key, value in metadata.items():
            candidate = dict(record, **{key: value})
            if len(json.dumps(candidate, ensure_ascii=True, separators=(',', ':')).encode('utf-8')) <= 4000:
                record[key] = value
            else:
                record['metadata_omitted'] = True
        logger.log(level, json.dumps(record, ensure_ascii=True, separators=(',', ':')))
    except Exception:
        # Best-effort diagnostics: never recurse into logging on a sink/format failure.
        # BaseException (including cancellation) and configure() validation still propagate.
        return


class Context:
    """Diagnostic state follows one existing session/buffer owner; max256 reasons."""
    def __init__(self, logger, component, **fields):
        self.logger, self.component = logger, component
        self.fields = _metadata(fields)
        self._seen = {}
        self._suppressed = 0
        self._closed = False

    def bind(self, **fields):
        if self._closed:
            return
        for key in fields:
            self.fields.pop(key, None)  # malformed/missing new identity must not retain an old join
        self.fields.update(_metadata(fields))

    def event(self, event, phase='decision', outcome='observed', *, debug=False, **fields):
        if self._closed:
            return
        emit(self.logger, self.component, event, phase, outcome, debug=debug, **dict(self.fields, **fields))

    def timed_event(self, event, phase='decision', outcome='observed', **fields):
        """Opt-in observation AFTER caller state snapshot, on this process clock.

        mono_ms is an event timestamp, not generation time or a duration. Native
        scoped aliases in Context do not establish the missing four-hop join.
        Legacy records remain unchanged; only explicit callers opt in.
        """
        timed = dict(mono_ms=round(time.monotonic_ns() / 1_000_000, 3),
            clock_domain='backend_monotonic', clock_origin=f'process-{os.getpid()}-{_CLOCK_ORIGIN}',
            session_id='unbound', turn_id='unbound', generation_id='unbound',
            delivery_id='unbound', trace_complete=False, **fields)
        # A bounded caller may retain this metadata-only observation even when
        # its logger is disabled. UTC is sampled beside mono_ms, before emission;
        # the routine envelope independently samples UTC at serialization.
        snapshot = dict(ts_utc=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                        **_metadata(dict(self.fields, **timed)))
        self.event(event, phase, outcome, **timed)
        return snapshot

    def once(self, event, *, reason, scope=None, **fields):
        if self._closed:
            return
        # Only mapping observations use a bounded observed-ID scope; drops aggregate by reason.
        scope = scope if type(scope) is str and _TOKEN.fullmatch(scope) is not None else None
        key = (event, reason, scope)
        if key in self._seen or len(self._seen) >= 256:
            self._suppressed += 1
            return
        self._seen[key] = True
        self.event(event, reason=reason, **fields)

    def close(self):
        if self._closed:
            return
        self.event('diagnostic_summary', 'terminal', 'closed', suppressed=self._suppressed)
        self._closed = True
        self._seen.clear()


class Output:
    """First/terminal metadata, not a per-chunk logger or device playback clock."""
    def __init__(self, context, *, operation='generation', **fields):
        self.context, self.fields = context, fields
        self.operation = operation
        self.started = time.monotonic()
        self.audio_samples = self.audio_bytes = self.text_chars = self.chunks = 0
        self.audio_ms = 0.0
        self._first = set()
        self.done = False

    def chunk(self, kind, *, samples=0, rate=0, byte_count=0, count=0):
        if self.done:
            return
        self.chunks += 1
        self.audio_samples += samples
        self.audio_bytes += byte_count
        self.text_chars += count
        if rate:
            self.audio_ms += samples * 1000 / rate
        if kind not in self._first:
            self._first.add(kind)
            self.context.event('first_' + kind, 'output', 'observed', operation=self.operation,
                               playback='unknown', elapsed_ms=(time.monotonic() - self.started) * 1000, **self.fields)

    def finish(self, outcome):
        if self.done:
            return
        self.done = True
        self.context.event('output_terminal', 'terminal', outcome, operation=self.operation,
                           playback='unknown', native_stop='unverified' if outcome in ('cancelled', 'disconnected', 'interrupted') else None,
                           audio_samples=self.audio_samples, audio_bytes=self.audio_bytes,
                           text_chars=self.text_chars, chunks=self.chunks, audio_ms=self.audio_ms, suppressed=self.context._suppressed,
                           elapsed_ms=(time.monotonic() - self.started) * 1000, **self.fields)
