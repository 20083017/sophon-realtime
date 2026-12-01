"""CLOSED MOCK composition policy at Mario's existing query-vehicle boundary.

Not a planner, production executor, native admission gate or speech renderer.
Only explicit factory V3 with independently owned fixture context can use it.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
import hashlib
import json
import logging
from pathlib import Path
from types import MappingProxyType
import uuid

from .logging_utils import Context, configure

from .mario_reply import FIXTURE_CLARIFICATION
from .vehicle_evidence import (
    EvidenceResult, RequestContext, Snapshot, MAX_RESULT_BYTES, query_payload, retrieve, validate_result,
)

log = logging.getLogger("sophon_live.mario_workflow")
configure(log)


@dataclass(frozen=True)
class FixtureSelection:
    expected: RequestContext
    policy: str
    case_id: str
    lookup_query: str

    def __post_init__(self):
        if type(self.expected) is not RequestContext or self.policy not in ('K1', 'K2'):
            raise ValueError('Independent fixture context and retrieval policy required.')
        if type(self.case_id) is not str or len(self.case_id) > 96:
            raise ValueError('Explicit named synthetic fixture case required.')
        query_payload(self.lookup_query)


@dataclass(frozen=True)
class FixtureRun:
    uid: str
    epoch: int
    run_id: str
    selection: FixtureSelection
    original_query: str
    delegated_task: str


@dataclass(frozen=True)
class FixtureReadReceipt:
    receipt_id: str
    run_id: str
    execution_status: str
    original_query: str
    delegated_task: str
    lookup_query: str
    dispatch_context: RequestContext
    current_context: RequestContext
    response_json: str | None
    result: EvidenceResult | None
    eligible: bool

    def history_record(self) -> dict:
        # Original customer input is already the one global-round user entry.
        # Lookup is separately attributed; it is NEVER relabelled as ASR.
        return dict(receipt_id=self.receipt_id, run_id=self.run_id,
                    execution_status=self.execution_status, lookup_query=self.lookup_query,
                    lookup_source='explicit synthetic fixture selection; NOT ASR',
                    dispatch_context=self.dispatch_context.to_dict(),
                    current_context=self.current_context.to_dict(), response_json=self.response_json,
                    result=None if self.result is None else self.result.to_dict(), eligible=self.eligible,
                    eligibility_scope='fixture context at validation; NOT final library output or speech admission',
                    provenance='CLOSED MOCK read receipt; NOT native exactly-once or playback')


@dataclass(frozen=True)
class FixtureReadOutcome:
    text: str
    receipt: FixtureReadReceipt | None


def _safe(root: Path, relative: str) -> Path:
    path = root / relative
    if (not path.is_file() or any(p.is_symlink() for p in (path, *path.parents))
            or not path.resolve(strict=True).is_relative_to(root) or path.stat().st_size > 256 * 1024):
        raise ValueError('Unsafe supplementary fixture asset.')
    return path


class FixtureVehicleWorkflow:
    """Session-owner contexts, immutable supplementary catalog and read receipts.

    The library still owns prompts/decision loop/state/history and model budget.
    This object supplies closed policy and executes one injected fixture read;
    the TEST supplies the pinned original preprocessor method with mocked HTTP.
    """

    @classmethod
    def open(cls, bindings, *, manifest_sha256: str, snapshot: Snapshot, executor, transport):
        import httpx
        from .mario_bridge import DevBindings
        if (not isinstance(bindings, DevBindings) or DevBindings.from_config(bindings.config) != bindings
                or type(snapshot) is not Snapshot or not callable(executor)
                or not isinstance(transport, httpx.MockTransport)):
            raise ValueError('Closed fixture bindings, snapshot, executor and MockTransport required.')
        root = bindings.assets_root
        path = _safe(root, 'fixture-v24/manifest.json')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest_sha256:
            raise ValueError('Supplementary fixture manifest hash differs.')
        manifest = json.loads(data)
        if manifest.get('schema') != 'FICT.mario.catalog.v24':
            raise ValueError('Unsupported supplementary fixture catalog.')
        names = {f'Script_{i}' for i in (0, 1, 2, 3, 4, 6, 7, 8, 9, 10)}
        scripts = manifest['scripts']
        if len(scripts) != 10 or {r['name'] for r in scripts} != names:
            raise ValueError('Exact supplementary ten-script fixture set required.')
        texts = {}
        for row in scripts:
            name = row['name']
            expected_path = ('' if name in ('Script_1', 'Script_4') else 'fixture-v24/') + name + '.md'
            if row['path'] != expected_path:
                raise ValueError('Supplementary asset path differs.')
            content = _safe(root, expected_path).read_bytes()
            if hashlib.sha256(content).hexdigest() != row['sha256']:
                raise ValueError('Supplementary fixture asset hash differs.')
            texts[name] = (content.decode('utf-8'), str(root / expected_path))
        cases = {}
        for row in manifest['cases']:
            if (set(row) != {'id', 'source', 'target', 'condition', 'source_line', 'condition_authority'}
                    or row['id'] in cases or row['source'] not in names or row['target'] not in names
                    or row['source'] == row['target'] or type(row['source_line']) is not int
                    or row['condition_authority'] != 'EXPLICIT_SYNTHETIC_FIXTURE_ONLY_NOT_NLU'):
                raise ValueError('Invalid named fixture transition.')
            lines = texts[row['source']][0].splitlines()
            if (not 1 <= row['source_line'] <= len(lines)
                    or lines[row['source_line'] - 1] != row['condition']
                    or row['target'] not in row['condition']):
                raise ValueError('Fixture condition differs from pinned source line.')
            cases[row['id']] = MappingProxyType(dict(row))
        owner = cls()
        owner.bindings, owner.snapshot, owner.executor = bindings, snapshot, executor
        owner.manifest_sha256 = manifest_sha256
        owner.cases, owner.texts = MappingProxyType(cases), MappingProxyType(texts)
        owner.receipts, owner._current, owner._outcomes, owner._pending = {}, {}, {}, set()
        owner._diag = Context(log, "mario_workflow", mapping="local_owner")
        return owner

    def load_catalog(self, loader):
        """Extend ONLY this V3 loader instance; never change default loader class."""
        script_type = type(loader.get_script('Script_1'))
        for name, (text, path) in self.texts.items():
            loader._scripts[name] = script_type(name, text, path)
        loader.ALLOWED = tuple(self.texts)
        loader._build_index()

    def begin(self, uid, epoch, selection, original_query, delegated_task):
        if type(selection) is not FixtureSelection:
            raise ValueError('Session-owner fixture selection required.')
        if (selection.case_id not in self.cases
                and selection.case_id not in {'FICT-hold-' + name for name in self.texts}):
            raise ValueError('Unknown synthetic fixture case.')
        run = FixtureRun(uid, epoch, 'FICT-run-' + uuid.uuid4().hex, selection, original_query, delegated_task)
        self._current[uid] = run
        self._diag.event("fixture_begin", "start", "created", run_id=run.run_id, epoch=epoch, policy=selection.policy)
        return run

    def is_current(self, run):
        return isinstance(run, FixtureRun) and self._current.get(run.uid) is run

    def update(self, run, selection):
        if not self.is_current(run) or type(selection) is not FixtureSelection:
            raise ValueError('Current fixture run required for context replacement.')
        self._current[run.uid] = replace(run, selection=selection)

    def invalidate(self, uid, epoch):
        current = self._current.get(uid)
        if current is not None:
            self._current[uid] = replace(current, epoch=epoch)

    def release(self, uid):
        self._current.pop(uid, None)
        # Terminal fixture receipts remain with this owner, not erased by close.

    def policy(self, run):
        policy = {name: () for name in self.texts}
        case = self.cases.get(run.selection.case_id)
        if case is not None:
            policy[case['source']] = (case['target'],)
        return policy

    def check_start(self, run, script):
        case = self.cases.get(run.selection.case_id)
        expected = case['source'] if case else run.selection.case_id.removeprefix('FICT-hold-')
        if not self.is_current(run) or script != expected:
            raise ValueError('Fixture case does not admit this starting script.')

    def check_read(self, run, script, query):
        if not self.is_current(run) or script != 'Script_6' or query != run.selection.lookup_query:
            raise ValueError('Read is not permitted for this fixture selection.')
        return retrieve(self.snapshot, query, expected=run.selection.expected, policy=run.selection.policy)

    async def read(self, run, script, query, *, active):
        # No await between current-context/identity/script/args check and dispatch.
        if not active():
            raise asyncio.CancelledError
        canonical = self.check_read(run, script, query)
        if canonical.status != 'EVIDENCE':
            self._diag.event("fixture_policy", "decision", "clarification", run_id=run.run_id, epoch=run.epoch, reason="clarification", policy=run.selection.policy)
            return FixtureReadOutcome(FIXTURE_CLARIFICATION, None)
        key = run.run_id
        if key in self._outcomes:
            self._diag.once("fixture_read", reason="duplicate", run_id=key)
            return self._outcomes[key]
        if key in self._pending:
            self._diag.once("fixture_read", reason="in_flight", run_id=key)
            raise ValueError('Duplicate in-flight fixture read; never re-execute.')
        self._pending.add(key)
        self._diag.event("fixture_read", "start", "attempt", run_id=key, epoch=run.epoch, reason="evidence", policy=run.selection.policy)
        task = asyncio.create_task(self.executor(None, {'query': query}, None), name='mario-fixture-vehicle-read')
        interrupted = False
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    interrupted = True
                    task.cancel()
                except Exception:
                    break  # inspected below; no raw exception/payload in output
            status = 'CANCELLED' if task.cancelled() else ('FAILED' if task.exception() else 'COMPLETED')
            current = self._current[run.uid].selection
            content, result = None, None
            if status == 'COMPLETED':
                invalid = False
                try:
                    content = json.dumps(task.result(), ensure_ascii=False, allow_nan=False)
                    invalid = len(content.encode('utf-8')) > MAX_RESULT_BYTES
                except (ValueError, TypeError, UnicodeError, RecursionError):
                    invalid = True
                if invalid:
                    content = None
                # CURRENT independent owner context, never the dispatch closure.
                result = validate_result(content or '{}', self.snapshot, query,
                                         expected=current.expected, policy=current.policy)
            eligible = not interrupted and active() and self.is_current(run)
            self._diag.event("fixture_read", "terminal", status.lower(), run_id=key, epoch=run.epoch, eligible=eligible,
                             reason="evidence" if eligible and result is not None and result.status == "EVIDENCE" else "context_changed" if not eligible else "clarification")
            receipt = FixtureReadReceipt('FICT-receipt-' + uuid.uuid4().hex, key, status,
                run.original_query, run.delegated_task, query, run.selection.expected, current.expected,
                content, result, eligible)
            self.receipts.setdefault(run.uid, []).append(receipt)
            text = FIXTURE_CLARIFICATION
            if eligible and result is not None and result.status == 'EVIDENCE':
                if result.equipment_status in ('STANDARD', 'OPTIONAL', 'ABSENT'):
                    text = ('FICT fixture only: selected equipment status is ' + result.equipment_status
                            + '; individual installation is unverified.')
                else:
                    text = 'FICT fixture only: verified guidance retained as typed citations; no speech is authorized.'
            outcome = FixtureReadOutcome(text, receipt)
            self._outcomes[key] = outcome
            return outcome  # library persists receipt BEFORE its next cancellation fence
        finally:
            self._pending.discard(key)
