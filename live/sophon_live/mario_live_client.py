"""Opt-in, single-fixture Live client coordinator; no listener or implicit I/O.

ASR is the business input. The delegated task is retained separately, not fed
back as alleged customer words. Public Live has no trusted turn-finality or
barge-in signal: this mode deliberately fails closed on ambiguous replacement.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
import uuid

from .mario_bridge import BusinessContext
from .mario_runtime import _parse, _InvalidInput
from .logging_utils import Context, configure

log = logging.getLogger("sophon_live.mario_client")
configure(log)


class ClientError(ValueError):
    """Fixed, payload-free local contract failure."""


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def identifier(value):
    return (isinstance(value, str) and 0 < len(value) <= 128
            and all(33 <= ord(c) <= 126 for c in value))


QUERY_VERSION = 'query_evidence_v1'
QUERY_AUTHORITY = 'asr-only; not semantic-commit'


class QueryEvidence:
    """Bounded, immutable source observations. Timestamps are never identity."""
    authority = QUERY_AUTHORITY

    def __init__(self, session_id, rate):
        if not identifier(session_id) or type(rate) is not int or rate not in (16000, 24000):
            raise ClientError('Invalid negotiated query session.')
        self.session_id = session_id
        self.clock = {'input_domain': session_id + ':accepted_pcm', 'input_rate': rate,
                      'asr_domain': session_id + ':asr_16k', 'asr_rate': 16000, 'unit': 'sample', 'origin': 0}
        self.observations, self.events = {}, {}
        self.sequence = self.emitted_ns = 0
        self.query, self.sources = '', []
        self.binding_status, self.horizon = None, None

    @staticmethod
    def _require(ok):
        if not ok:
            raise ClientError('Invalid or incomplete versioned query evidence.')

    @staticmethod
    def _integer(value, lo=0, hi=2**63 - 1):
        return type(value) is int and lo <= value <= hi

    def _envelope(self, event, evidence, limit=4096):
        import json
        try:
            raw = json.dumps(event, sort_keys=True, ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (ValueError, TypeError, UnicodeError):
            raise ClientError('Invalid versioned query encoding.') from None
        self._require(len(raw) <= limit and isinstance(evidence, dict))
        self._require(evidence.get('version') == QUERY_VERSION
                      and evidence.get('session_id') == self.session_id
                      and evidence.get('clock') == self.clock
                      and all(type(evidence['clock'].get(k)) is int for k in ('origin', 'input_rate', 'asr_rate')))
        eid = event.get('event_id')
        self._require(identifier(eid))
        signature = hashlib.sha256(raw).hexdigest()
        if eid in self.events:
            self._require(self.events[eid] == signature)
            return False
        seq, stamp = evidence.get('event_seq'), evidence.get('emitted_ns')
        self._require(self._integer(seq, self.sequence + 1) and self._integer(stamp, self.emitted_ns))
        self._require(len(self.events) < 256)
        self.events[eid] = signature
        self.sequence, self.emitted_ns = seq, stamp
        return True

    def _source(self, source):
        expected = {'source_id', 'input_epoch', 'revision', 'input_range', 'frame_range', 'asr_range',
                    'idle_samples', 'rounding_error_num', 'accepted_ns', 'recognized_range', 'voiced_range'}
        self._require(isinstance(source, dict) and set(source) == expected)
        epoch = source['input_epoch']
        self._require(self._integer(epoch, 1) and identifier(source['source_id']) and source['source_id'] == self.session_id + ':src:' + str(epoch)
                      and type(source['revision']) is int and source['revision'] == 1
                      and self._integer(source['accepted_ns'], 0, self.emitted_ns))
        for key in ('input_range', 'frame_range', 'asr_range', 'recognized_range', 'voiced_range'):
            value = source[key]
            self._require(isinstance(value, list) and len(value) == 2
                          and all(self._integer(v) for v in value) and value[0] <= value[1])
        a, b = source['asr_range']; i, j = source['input_range']; f, g = source['frame_range']
        self._require(a < b and b - a <= 480000 and self._integer(source['idle_samples'], 0, b-a))
        for key in ('recognized_range', 'voiced_range'):
            lo, hi = source[key]; self._require(a <= lo <= hi <= b)
        error = (b-a-source['idle_samples']) * self.clock['input_rate'] - (j-i) * 16000
        self._require(type(source['rounding_error_num']) is int and source['rounding_error_num'] == error
                      and abs(error) <= (g-f) * self.clock['input_rate']
                      and ((j == i and g == f) or (j > i and 0 < g-f <= j-i))
                      and (self.clock['input_rate'] != 16000 or error == 0))
        rlo, rhi = source['recognized_range']; vlo, vhi = source['voiced_range']
        self._require(rlo <= vlo <= vhi <= rhi)
        sid = source['source_id']
        if sid not in self.observations:
            self._require(len(self.observations) < 8)
            import copy
            self.observations[sid] = {'source': copy.deepcopy(source), 'pieces': [], 'result': None, 'hash': None, 'count': None}
        owner = self.observations[sid]
        self._require(owner['source'] == source)
        return owner

    def add(self, event):
        q = event.get('query_evidence')
        if not self._envelope(event, q):
            return False
        owner = self._source(q.get('source'))
        text = event.get('delta')
        self._require(isinstance(text, str) and 0 < len(text.encode('utf-8')) <= 1536)
        index, count, sha = q.get('piece_index'), q.get('piece_count'), q.get('text_sha256')
        self._require(self._integer(index, 0, 15) and self._integer(count, 1, 16) and index < count
                      and isinstance(sha, str) and len(sha) == 64 and all(c in '0123456789abcdef' for c in sha))
        start, end = event.get('start_ms'), event.get('end_ms')
        lo, hi = owner['source']['voiced_range']
        self._require(type(start) is int and type(end) is int
                      and start == lo * 1000 // 16000 and end == (hi * 1000 + 15999) // 16000)
        if owner['hash'] is not None:
            self._require(owner['hash'] == sha and owner['count'] == count)
        owner['hash'], owner['count'] = sha, count
        if index < len(owner['pieces']):
            self._require(owner['pieces'][index] == text)
            return False
        self._require(owner['result'] is None and index == len(owner['pieces']))
        self._require(sum(len(t.encode('utf-8')) for o in self.observations.values() for t in o['pieces'])
                      + len(text.encode('utf-8')) <= 16384)
        owner['pieces'].append(text)
        return True

    def complete(self, event):
        q = event.get('query_evidence')
        if not self._envelope(event, q):
            return False
        owner = self._source(q.get('source'))
        result = {key: q.get(key) for key in ('source', 'status', 'piece_count', 'text_sha256')}
        if owner['result'] is not None:
            self._require(owner['result'] == result)
            return False
        status = result['status']
        self._require(type(result['piece_count']) is int)
        self._require(status in ('complete', 'empty', 'failed', 'cancelled', 'unavailable'))
        if status == 'complete':
            self._require(result['piece_count'] == owner['count'] == len(owner['pieces'])
                          and len(owner['pieces']) > 0 and result['text_sha256'] == owner['hash']
                          == digest(''.join(owner['pieces']))
                          and bool(''.join(owner['pieces']).strip())
                          and owner['source']['voiced_range'][0] < owner['source']['voiced_range'][1]
                          and owner['source']['input_range'][0] < owner['source']['input_range'][1])
        else:
            self._require(result['piece_count'] == 0 and result['text_sha256'] == digest('') and not owner['pieces'])
        owner['result'] = result
        return True

    def bind(self, event):
        q = (event.get('delegation') or {}).get('query_evidence')
        self._envelope(event, q, 16384)
        self._require(q.get('delegation_id') == event['delegation'].get('id')
                      and q.get('authority') == self.authority)
        status = q.get('status')
        self._require(status in ('complete-through-input-horizon', 'empty', 'failed', 'cancelled', 'timeout', 'unavailable'))
        refs, horizon = q.get('sources'), q.get('input_horizon')
        self._require(isinstance(refs, list) and len(refs) <= 8
                      and isinstance(horizon, dict) and set(horizon) == {'input_samples', 'input_frames', 'asr_samples'}
                      and all(self._integer(v) for v in horizon.values()))
        metadata, seen = [], set()
        for ref in refs:
            self._require(isinstance(ref, dict) and set(ref) == {'source', 'status', 'piece_count', 'text_sha256'})
            self._source(ref['source'])
            src = ref['source']; sid = src['source_id']
            self._require(sid not in seen and ref['status'] in ('pending','complete','empty','failed','cancelled','unavailable')
                          and self._integer(ref['piece_count'],0,16) and isinstance(ref['text_sha256'],str)
                          and len(ref['text_sha256']) == 64 and all(c in '0123456789abcdef' for c in ref['text_sha256']))
            seen.add(sid)
            metadata.append(dict(source_id=sid,revision=src['revision'],input_range=list(src['input_range']),
                                 asr_range=list(src['asr_range']),text_sha256=ref['text_sha256'],piece_count=ref['piece_count']))
        self.binding_status, self.horizon = status, dict(horizon)
        if status != 'complete-through-input-horizon':
            self._require(q.get('query') is None)
            self.query, self.sources = '', metadata
            return None
        refs, horizon = q.get('sources'), q.get('input_horizon')
        self._require(isinstance(refs, list) and 0 < len(refs) <= 8
                      and isinstance(horizon, dict) and set(horizon) == {'input_samples', 'input_frames', 'asr_samples'}
                      and all(self._integer(v) for v in horizon.values()))
        texts, ids, previous = [], set(), None
        for ref in refs:
            self._require(isinstance(ref, dict) and set(ref) == {'source', 'status', 'piece_count', 'text_sha256'})
            owner = self._source(ref['source']); sid = ref['source']['source_id']
            self._require(sid not in ids and owner['result'] == ref and ref['status'] in ('complete', 'empty'))
            ids.add(sid)
            source = ref['source']
            if previous is not None:
                self._require(source['input_epoch'] > previous['input_epoch']
                              and source['accepted_ns'] >= previous['accepted_ns'])
                for name in ('input_range', 'frame_range', 'asr_range'):
                    self._require(previous[name][1] == source[name][0])
            previous = source
            texts.append(''.join(owner['pieces']))
        for key, name in (('input_samples', 'input_range'), ('input_frames', 'frame_range'), ('asr_samples', 'asr_range')):
            self._require(previous[name][1] == horizon[key])
        query = ''.join(texts)
        self._require(bool(query.strip()) and len(query.encode('utf-8')) <= 16384
                      and q.get('query') == {'text': query, 'sha256': digest(query)})
        self.query = query
        self.sources = [dict(source_id=ref['source']['source_id'], revision=ref['source']['revision'],
                             input_range=ref['source']['input_range'], asr_range=ref['source']['asr_range'],
                             text_sha256=ref['text_sha256'], piece_count=ref['piece_count']) for ref in refs]
        return query


class ASRWindow:
    authority = 'inferred-single-fixture; not semantic-commit'

    def __init__(self, duration_ms):
        if type(duration_ms) not in (int, float) or not 0 < duration_ms <= 15000:
            raise ClientError('Single-fixture input must be at most 15 seconds.')
        self.duration_ms = duration_ms
        self.query = ''
        self.sources = []

    def add(self, event):
        text = event.get('delta')
        try:
            valid = isinstance(text, str) and bool(text.strip()) and len(text.encode('utf-8')) <= 8192
        except UnicodeError:
            valid = False
        if not valid:
            raise ClientError('ASR query must be bounded nonblank UTF-8 text.')
        start, end, eid = event.get('start_ms'), event.get('end_ms'), event.get('event_id')
        if (eid is not None and not identifier(eid) or (start is None) != (end is None)
                or start is not None and (type(start) is not int or type(end) is not int
                or not 0 <= start < end <= self.duration_ms + 1000)):
            raise ClientError('ASR source metadata is outside the single-fixture window.')
        source = {'event_id': eid, 'start_ms': start, 'end_ms': end, 'sha256': digest(text)}
        for prior in self.sources:
            if source == prior:
                return False
            if eid is not None and eid == prior['event_id']:
                raise ClientError('Conflicting ASR source identity.')
            if start is not None and prior['end_ms'] is not None and start < prior['end_ms']:
                raise ClientError('Overlapping ASR windows lack source/revision authority.')
        if len((self.query + text).encode('utf-8')) > 8192:
            raise ClientError('ASR query must be bounded nonblank UTF-8 text.')
        if len(self.sources) >= 256:
            raise ClientError('Too many ASR source pieces.')
        self.query += text
        self.sources.append(source)
        return True


class MarioLiveClient:
    query_wait_s = 3
    close_timeout_s = 5

    @classmethod
    async def open(cls, factory, session_id, send, *, input_duration_ms, clock=time.monotonic,
                   query_evidence=None, input_rate=16000):
        if not identifier(session_id):
            raise ClientError('Live session needs a bounded actual session ID.')
        owner = cls()
        if query_evidence not in (None, QUERY_VERSION):
            raise ClientError('Unsupported negotiated query evidence.')
        owner.version = query_evidence
        owner.wait_for_input_end = True
        owner.window = QueryEvidence(session_id, input_rate) if query_evidence else ASRWindow(input_duration_ms)
        owner.session_id, owner.send, owner.clock = session_id, send, clock
        owner.closed = False
        owner.invalidated = False
        owner._diag = Context(log, "mario_client", gateway_session=session_id, mapping="local_owner")
        owner.status = 'waiting-delegation'
        owner.records, owner.seen = [], {}
        owner.duplicates = 0
        owner.worker = None
        owner.dispatched = False
        owner.accepted = False
        owner.ack_at = None
        owner._query_ready, owner._input_done = asyncio.Event(), asyncio.Event()
        owner._close_task = None
        owner._saved_state = None
        owner.rejected_source = None
        owner.unresolved_asr_text = None
        owner.failure = None
        owner.bridge = await factory.create(session_id, owner._emit)
        return owner

    @classmethod
    async def open_gateway(cls, factory, session_id, send, *, input_rate, clock=time.monotonic):
        """Upstream evidence owns the horizon; no inferred fixture EOF barrier.

        The existing versioned parser must still bind a complete snapshot before
        _run is created. This does not grant this relay ASR/semantic authority.
        """
        owner = await cls.open(factory, session_id, send, input_duration_ms=15000,
                               input_rate=input_rate, clock=clock, query_evidence=QUERY_VERSION)
        owner.wait_for_input_end = False
        return owner

    @property
    def finished(self):
        return self.worker is not None and self.worker.done()

    def input_finished(self):
        # Local WAV boundary only, never a fabricated semantic commit event.
        self._input_done.set()

    def invalidate(self, status):
        reason = {"conflicting-query": "query_conflict", "replaced-query": "query_replaced",
                  "superseded": "superseded", "conflicting-delegation": "delegation_conflict",
                  "invalid-delegation": "delegation_invalid", "delegation-limit": "delegation_limit",
                  "unnegotiated-query": "query_unnegotiated", "invalid-query-snapshot": "query_snapshot_invalid",
                  "server-closed": "server_closed", "server-error": "server_error", "client-failed": "client_failed"}.get(status, "closed")
        self._diag.once("query_invalidation", reason=reason)
        self.invalidated = True
        self.status = status
        self.bridge.invalidate()
        if self.worker is not None and not self.worker.done():
            self.worker.cancel()

    async def on_event(self, event):
        if self.closed:
            return
        if self.invalidated:
            raise ClientError('This inferred query was invalidated; no further business work is allowed.')
        kind = event.get('type')
        if kind == 'session.input_transcript.delta':
            try:
                changed = self.window.add(event)
            except ClientError as exc:
                self.failure = str(exc)  # fixed local diagnostic only
                # Preserve one bounded unresolved original ASR piece in memory,
                # separately from the accepted prefix/task. It has no authority
                # to enter business input; neither raw string enters receipts.
                text = event.get('delta')
                try:
                    if isinstance(text, str) and len(text.encode('utf-8')) <= 8192:
                        self.unresolved_asr_text = text
                except UnicodeError:
                    pass
                self.rejected_source = {
                    'event_id': event.get('event_id') if identifier(event.get('event_id')) else None,
                    'start_ms': event.get('start_ms') if type(event.get('start_ms')) in (int, float) else None,
                    'end_ms': event.get('end_ms') if type(event.get('end_ms')) in (int, float) else None,
                    'text_chars': len(event['delta']) if isinstance(event.get('delta'), str) else None,
                    'sha256': digest(self.unresolved_asr_text) if self.unresolved_asr_text is not None else None,
                }
                self.invalidate('conflicting-query')
                raise
            if changed:
                if self.dispatched:
                    self.invalidate('replaced-query')
                    raise ClientError('New ASR after business dispatch invalidates this inferred turn.')
                self._query_ready.set()
        elif kind == 'session.input_transcript.completed':
            if self.version != QUERY_VERSION:
                self.invalidate('unnegotiated-query')
                raise ClientError('Unnegotiated query completion.')
            try:
                self.window.complete(event)
            except ClientError:
                self.invalidate('conflicting-query')
                raise
        elif kind == 'session.delegation.created':
            try:
                did, task = _parse(event, 'fixture_turn')
                if not identifier(did) or len(task.encode('utf-8')) > 8192:
                    raise ClientError('Delegation identity/task exceeds its bound.')
            except (_InvalidInput, UnicodeError):
                self.invalidate('invalid-delegation')
                raise ClientError('Invalid client delegation.') from None
            if len(self.seen) >= 32 and did not in self.seen:
                self.invalidate('delegation-limit')
                raise ClientError('Delegation archive capacity exhausted.')
            offset = event.get('offset_ms')
            if offset is not None and (type(offset) not in (int, float) or not 0 <= offset <= 120000):
                self.invalidate('invalid-delegation')
                raise ClientError('Invalid delegation timestamp.')
            # The full snapshot is part of delegation identity, not only the task.
            import json
            import copy
            payload = copy.deepcopy(event['delegation'])
            if isinstance(payload.get('query_evidence'), dict):
                # Per-emission ordering is not stable delegation payload identity.
                payload['query_evidence'].pop('event_seq', None)
                payload['query_evidence'].pop('emitted_ns', None)
            signature = digest(json.dumps(payload, sort_keys=True, ensure_ascii=False))
            query = None
            if self.version == QUERY_VERSION:
                try:
                    query = self.window.bind(event)
                except ClientError:
                    self.invalidate('invalid-query-snapshot')
                    raise
            if did in self.seen:
                if self.seen[did] != signature:
                    self.invalidate('conflicting-delegation')
                    raise ClientError('Conflicting replayed delegation.')
                self.duplicates += 1
                self._diag.once("delegation", reason="duplicate", delegation_id=did)
                return
            if self.records:
                if self.records[0]['task_sha256'] == digest(task) and self.records[0]['query_sha256'] == (digest(query) if query else None):
                    self.seen[did] = signature
                    self.duplicates += 1
                    self._diag.once("delegation", reason="duplicate", delegation_id=did)
                    return
                self.invalidate('superseded')
                raise ClientError('Ambiguous replacement in single-fixture mode; no second model call.')
            self.seen[did] = signature
            record = {'delegation_id': did, 'task_sha256': digest(task), 'task_chars': len(task),
                      'offset_ms': event.get('offset_ms'), 'query_sha256': None,
                      'query_status': self.window.binding_status if self.version else 'unversioned',
                      'input_horizon': self.window.horizon if self.version else None,
                      'commentary_event_id': None, 'ack_event_id': None, 'revision': None,
                      'commentary_sha256': None, 'sent': False}
            self.records.append(record)
            if self.version != QUERY_VERSION or query is None:
                self.status = 'missing-query'
                self._diag.event("query_binding", "decision", "rejected", delegation_id=did, reason="no_query")
                return
            self._diag.event("query_binding", "decision", "bound", delegation_id=did, reason="binding")
            self.status = 'waiting-query'
            self.worker = asyncio.create_task(self._run(event, record, query), name='mario-client-turn')
        elif kind == 'session.commentary.appended':
            eid = event.get('client_event_id')
            for record in self.records:
                if eid is not None and eid == record['commentary_event_id']:
                    record['ack_event_id'] = eid
                    self.accepted = True
                    self.ack_at = self.clock()
                    self.status = 'commentary-accepted'
                    self._diag.event("commentary", "receipt", "acknowledged", delegation_id=record["delegation_id"], playback="unknown")
        elif kind in ('session.closed', 'error'):
            self.invalidate('server-closed' if kind == 'session.closed' else 'server-error')

    async def _run(self, event, record, query):
        try:
            if self.wait_for_input_end:
                async with asyncio.timeout(self.query_wait_s):
                    await self._input_done.wait()
            # The frozen validated snapshot, NOT EOF/silence, is ASR authority.
            if self.closed or self.status != 'waiting-query':
                return
            if not query.strip():
                self.status = 'missing-query'
                return
            record['query_sha256'] = digest(query)
            context = BusinessContext(query, event['delegation']['task'])
            self._diag.event("business_dispatch", "start", "attempt", delegation_id=record["delegation_id"], model_role="external_unobserved")
            self.dispatched = True
            self.status = 'business-running'
            self.bridge.submit(event, turn_id='fixture_turn', business_context=context)
            await self.bridge.drain()
            if self.status == 'business-running':
                self.status = 'business-failed'
        except TimeoutError:
            self.status = 'missing-query'
        except asyncio.CancelledError:
            raise
        except Exception:
            self.invalidate('client-failed')

    async def _emit(self, event, epoch, revision, did):
        record = self.records[0]
        active = lambda: (not self.closed and self.status == 'business-running'
                          and record['delegation_id'] == did and self.bridge.valid(epoch, revision))
        if not active():
            self._diag.once("commentary", reason="stale", delegation_id=did, epoch=epoch, revision=revision)
            return
        if event['type'] != 'session.commentary.append':
            self.status = 'business-failed'
            return
        eid = 'mario_' + uuid.uuid4().hex
        outgoing = dict(event, event_id=eid)
        record.update(commentary_event_id=eid, revision=revision, commentary_sha256=digest(event['content']))
        if await self.send(outgoing, active=active):
            record['sent'] = True
            self._diag.event("commentary", "output", "sent", delegation_id=did, epoch=epoch, revision=revision, playback="unknown")
            if not self.accepted:
                self.status = 'awaiting-commentary-ack'

    def _state(self):
        state = self.bridge.factory.library.manager.get_session(self.bridge.uid)
        outcome = self.bridge.factory.library.last_outcomes.get(self.bridge.uid)
        if state is None:
            return self._saved_state
        return {'revision': state.revision, 'script': state.current_script,
                'global_rounds': state.global_round_count,
                'summary_scripts': sorted(state.script_summaries),
                'history_query_sha256': [digest(r.user_text) for r in state.global_history],
                'history_generated_sha256': [digest(r.mario_text) for r in state.global_history],
                'outcome': outcome.status if outcome else None,
                'segments': len(outcome.segments) if outcome else 0}

    def snapshot(self):
        return {'schema': 'sophon-mario-live-client-v1', 'session_id': self.session_id,
                'uid': self.bridge.uid, 'status': self.status, 'authority': self.window.authority,
                'asr_rejection': self.rejected_source, 'failure': self.failure,
                'cleanup_pending': self._close_task is not None and not self._close_task.done(),
                'asr_sources': list(self.window.sources), 'query_sha256': digest(self.window.query),
                'query_chars': len(self.window.query), 'delegations': [dict(r) for r in self.records],
                'duplicate_delegations': self.duplicates, 'state': self._state(),
                'history_provenance': 'generated/business; not heard or played back'}

    async def drain(self):
        if self.worker is not None:
            await asyncio.gather(self.worker, return_exceptions=True)
        await self.bridge.drain()

    async def _close(self):
        self.closed = True
        if not self.accepted:
            self.invalidate('closed-' + self.status)
        else:
            self.bridge.invalidate()
        await self.drain()
        self._saved_state = self._state()
        await self.bridge.close()
        self._diag.close()

    async def close(self):
        if self._close_task is None:
            self.closed = True
            self.bridge.invalidate()
            if self.worker is not None and not self.worker.done():
                self.worker.cancel()
            self._close_task = asyncio.create_task(self._close(), name='mario-client-close')
            self._close_task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
        # asyncio.wait_for would wait indefinitely if owned work suppresses
        # cancellation. Keep the one cleanup task owned/fenced for a later join;
        # a timeout is NOT proof that the library or remote request was stopped.
        deadline = asyncio.get_running_loop().time() + self.close_timeout_s
        interrupted = False
        while not self._close_task.done():
            try:
                done, _ = await asyncio.wait((self._close_task,), timeout=max(
                    0, deadline - asyncio.get_running_loop().time()))
            except asyncio.CancelledError:
                interrupted = True
                continue
            if not done:
                # Event-loop timers may wake early at the platform clock resolution.
                # An empty wait result alone does not establish deadline expiry.
                if asyncio.get_running_loop().time() < deadline:
                    continue
                if interrupted:
                    raise asyncio.CancelledError
                raise TimeoutError('Mario client cleanup is still pending after its drain budget.')
        self._close_task.result()
        if interrupted:
            raise asyncio.CancelledError
