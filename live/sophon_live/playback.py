"""Opt-in transmitted-PCM ledger, not native/device playback authority."""
from __future__ import annotations

import base64
from collections import deque
import uuid

VERSION = 'playback_evidence_v1'
MAX_OWNERS = 256
MAX_BYTES = 16 * 1024 * 1024
MAX_REPORTS = 4096


class PlaybackError(ValueError):
    """A bounded, payload-free protocol error."""


class PlaybackEvidence:
    def __init__(self, session_id: str, rate: int):
        self.session_id, self.rate = session_id, rate
        self.owners = {}
        # Unknown native terminals consume the same finite session lifetime
        # budget as owners. Never evict either: exhaustion blocks all new IDs.
        self.native_tombstones = set()
        self.events = deque()
        self.byte_count = 0

    def open(self, rid: str, *, source=None):
        if (rid in self.owners or rid in self.native_tombstones
                or len(self.owners) + len(self.native_tombstones) >= MAX_OWNERS):
            raise PlaybackError('Output owner unavailable or session capacity reached.')
        identity = dict(version=VERSION, session_id=self.session_id,
                        delivery_id='del_' + uuid.uuid4().hex,
                        audio_generation_id='ag_' + uuid.uuid4().hex)
        p = dict(identity, format='pcm16le', rate=self.rate, start_sample=0,
                 deadline_ms=120000, reorder_timeout_ms=1000)
        if source is not None:
            p['replay_of'] = dict(source)
        r = dict(identity=identity, start=p, end=0, sequence=0, chunks=[], native_done=False,
                 terminal=None, consumed=0, reports={}, controls={}, control_receipts={}, final_report=None, natural_end=None)
        self.owners[rid] = r
        self.events.append(dict(type='session.output_audio.started', playback=dict(p)))
        return r

    def accepts(self, rid):
        r = self.owners.get(rid)
        return bool(r and not r['native_done'] and r['terminal'] is None)

    def chunk(self, rid, raw: bytes):
        r = self.owners[rid]
        if r['terminal'] is not None:
            return
        if not raw or len(raw) % 2 or r['sequence'] >= 4096 or self.byte_count + len(raw) > MAX_BYTES:
            raise PlaybackError('Output PCM capacity or format rejected.')
        p = dict(r['identity'], format='pcm16le', rate=self.rate, sequence=r['sequence'],
                 start_sample=r['end'], end_sample=r['end'] + len(raw) // 2)
        r['sequence'] += 1
        r['end'] = p['end_sample']
        r['chunks'].append(raw)
        self.byte_count += len(raw)
        self.events.append(dict(type='session.output_audio.delta', playback=p,
                                delta=base64.b64encode(raw).decode('ascii')))

    def done(self, rid):
        if rid in self.owners:
            self.owners[rid]['native_done'] = True
        elif rid not in self.native_tombstones:
            if len(self.owners) + len(self.native_tombstones) >= MAX_OWNERS:
                raise PlaybackError('Native terminal session capacity reached.')
            self.native_tombstones.add(rid)

    def finish_ready(self, queued):
        for rid, r in self.owners.items():
            if r['native_done'] and r['terminal'] is None and rid not in queued:
                r['terminal'] = 'done'
                r['natural_end'] = r['end']
                self.events.append(dict(type='session.output_audio.done',
                                        playback=dict(r['identity'], end_sample=r['end'])))

    def find(self, p):
        if not isinstance(p, dict):
            raise PlaybackError('Missing playback identity.')
        for rid, r in self.owners.items():
            if all(p.get(k) == v for k, v in r['identity'].items()):
                return rid, r
        raise PlaybackError('Unknown playback identity.')

    def stop(self, rid, kind='stop', control_id=None):
        r = self.owners[rid]
        if r['terminal'] in ('stop', 'discard') or r['final_report'] is not None:
            return
        r['native_done'] = True
        r['terminal'] = kind
        cid = control_id or 'ctrl_' + uuid.uuid4().hex
        r['controls'][cid] = kind
        self.events.append(dict(type='session.output_audio.' + kind,
                                playback=dict(r['identity'], control_id=cid)))

    def request_control(self, p, kind):
        rid, r = self.find(p)
        cid = p.get('control_id')
        if not isinstance(cid, str) or not 1 <= len(cid) <= 128:
            raise PlaybackError('Invalid playback control.')
        if cid in r['controls']:
            if r['controls'][cid] != kind:
                raise PlaybackError('Conflicting playback control.')
            return rid
        if len(r['controls']) >= 32:
            raise PlaybackError('Playback control capacity reached.')
        if r['terminal'] in ('stop', 'discard') or r['final_report'] is not None:
            r['controls'][cid] = kind
            self.events.append(dict(type='session.output_audio.' + kind,
                                    playback=dict(r['identity'], control_id=cid)))
        else:
            self.stop(rid, kind, cid)
        return rid

    def report(self, p):
        _, r = self.find(p)
        report_id = p.get('report_id')
        status = p.get('status')
        start, end = p.get('start_sample'), p.get('end_sample')
        cid = p.get('control_id')
        if (not isinstance(report_id, str) or not 1 <= len(report_id) <= 128
                or type(start) is not int or type(end) is not int or start != 0
                or not 0 <= end <= r['end'] or status not in
                ('rendering', 'complete', 'stopped', 'discarded', 'gap', 'deadline', 'disconnected')
                or cid is not None and (not isinstance(cid, str) or cid not in r['controls'])
                or status in ('stopped', 'discarded') and
                (not isinstance(cid, str) or r['controls'].get(cid) !=
                 ('stop' if status == 'stopped' else 'discard'))):
            raise PlaybackError('Invalid consumed prefix or control binding.')
        canonical = (start, end, status, cid)
        previous = r['reports'].get(report_id)
        if previous is not None and previous != canonical:
            raise PlaybackError('Conflicting consumed report.')
        if previous is None:
            # Keep one final prefix slot, also used by every control receipt.
            # Progress cannot exhaust it; total storage remains MAX_REPORTS.
            limit = MAX_REPORTS - 1 if status == 'rendering' else MAX_REPORTS
            if (len(r['reports']) >= limit or end < r['consumed']
                    or r['final_report'] is not None and canonical != r['final_report']
                    or status == 'complete' and end != r['natural_end']):
                raise PlaybackError('Invalid consumed report progression.')
            r['reports'][report_id] = canonical
            r['consumed'] = end
            if status != 'rendering':
                r['final_report'] = canonical
                if status in ('gap', 'deadline', 'disconnected'):
                    r['native_done'] = True
                    r['terminal'] = 'discard'
        return dict(type='session.playback.ack', playback=dict(r['identity'], report_id=report_id,
                    start_sample=start, end_sample=end, status=status, control_id=cid,
                    meaning='recorded-client-render-only'))

    def control_ack(self, p):
        _, r = self.find(p)
        cid, report_id, outcome = p.get('control_id'), p.get('report_id'), p.get('outcome')
        if (not isinstance(cid, str) or not isinstance(report_id, str)
                or cid not in r['controls'] or report_id not in r['reports']
                or r['reports'][report_id][2] == 'rendering'
                or outcome not in ('flushed', 'already-retired')
                or outcome == 'flushed' and r['reports'][report_id][3] != cid):
            raise PlaybackError('Invalid render-control receipt.')
        receipt = (report_id, outcome)
        if cid in r['control_receipts'] and r['control_receipts'][cid] != receipt:
            raise PlaybackError('Conflicting render-control receipt.')
        r['control_receipts'][cid] = receipt
        return dict(type='session.playback.control_acknowledged', playback=dict(r['identity'],
                    control_id=cid, report_id=report_id, outcome=outcome,
                    meaning='recorded-client-render-control-only'))

    def replay(self, p):
        _, original = self.find(p)
        if original['terminal'] is None or not original['chunks']:
            raise PlaybackError('Replay requires a closed retained delivery.')
        size = sum(map(len, original['chunks']))
        if self.byte_count + size > MAX_BYTES:
            raise PlaybackError('Replay capacity reached.')
        new_rid = 'replay_' + uuid.uuid4().hex
        self.open(new_rid, source={k: original['identity'][k]
                  for k in ('delivery_id', 'audio_generation_id')})
        for raw in original['chunks']:
            self.chunk(new_rid, raw)
        self.done(new_rid)
        self.finish_ready(set())
        return new_rid

    def close(self):
        self.events.clear()
        self.owners.clear()
        self.native_tombstones.clear()
        self.byte_count = 0
