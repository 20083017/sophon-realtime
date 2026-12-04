"""Closed, fictional two-script owner. No provider, model, network or device I/O.

Validation is not execution. The synchronous owner validates first and then
atomically stores one immutable application receipt, independently of delivery.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import threading

from .mario_reply import MarioReplyError, parse_mario_reply_v2

SCRIPTS = ('MOCK_GREETING', 'MOCK_VEHICLE_QUERY')
POLICY = {'MOCK_GREETING': ('MOCK_VEHICLE_QUERY',), 'MOCK_VEHICLE_QUERY': ()}
TERMINAL = 'MOCK：已模拟进入车辆查询流程。这只是模拟工作流，没有查询真实车辆，也没有执行任何真实车辆操作。'
INTENT = json.dumps({'response': '', 'actions': [
    {'skill': 'script_jump', 'params': {'target_script': 'MOCK_VEHICLE_QUERY'}}]})


class MockError(ValueError):
    """Payload-free contract failure."""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def token(value):
    return type(value) is str and 0 < len(value) <= 128 and all(33 <= ord(c) <= 126 for c in value)


def bounded_text(value, limit):
    try:
        return (type(value) is str and bool(value.strip()) and len(value.encode('utf-8')) <= limit
                and all(ord(c) >= 32 or c in '\r\n\t' for c in value) and '\x7f' not in value)
    except UnicodeError:
        return False


@dataclass(frozen=True, repr=False)
class Admission:
    session_id: str
    turn_id: str
    operation_id: str
    generation: int
    expected_revision: int
    input_sha256: str
    source_ids: tuple[str, ...]
    original_input: str
    model_task: str
    public_owner_id: str
    native_owner_id: str | None = None


@dataclass(frozen=True)
class Receipt:
    schema: str
    receipt_id: str
    session_sha256: str
    operation_sha256: str
    turn_id: str
    generation: int
    input_sha256: str
    original_input_sha256: str
    task_sha256: str
    arguments_sha256: str
    before_script: str
    after_script: str
    before_revision: int
    after_revision: int
    application_count: int
    intent_validated: bool
    terminal_response: str

    def metadata(self):
        # Terminal is a fixed public mock label, but routine reports need only
        # its digest, not any original ASR/model task or action payload.
        result = asdict(self)
        result['terminal_sha256'] = digest(result.pop('terminal_response'))
        return result


class MockMario:
    """One state owner per actual session; no reset/rollback/delivery API."""
    def __init__(self, session_id):
        if not token(session_id):
            raise MockError('invalid-mock-session')
        self.session_id = session_id
        self.script, self.revision, self.application_count = SCRIPTS[0], 0, 0
        self.receipt = None
        self._signature = None
        self._operation_id = None
        self._lock = threading.Lock()

    def validate_admission(self, admission: Admission) -> None:
        """Pure structural validation, shared by dispatch and atomic execution."""
        if (type(admission) is not Admission or admission.session_id != self.session_id
                or admission.turn_id != 'get_car' or not token(admission.operation_id)
                or not token(admission.public_owner_id)
                or admission.native_owner_id is not None and not token(admission.native_owner_id)
                or type(admission.generation) is not int or admission.generation != 2
                or type(admission.expected_revision) is not int or not 0 <= admission.expected_revision <= 1
                or type(admission.input_sha256) is not str or len(admission.input_sha256) != 64
                or any(c not in '0123456789abcdef' for c in admission.input_sha256)
                or type(admission.source_ids) is not tuple or not 1 <= len(admission.source_ids) <= 8
                or not all(token(s) for s in admission.source_ids)
                or len(set(admission.source_ids)) != len(admission.source_ids)
                or not bounded_text(admission.original_input, 16384)
                or not bounded_text(admission.model_task, 4096)):
            raise MockError('invalid-mock-admission')

    def execute(self, admission: Admission, *, intent_json=INTENT) -> Receipt:
        with self._lock:
            self.validate_admission(admission)
            if not bounded_text(intent_json, 16384):
                raise MockError('invalid-mock-intent')
            signature = digest(json.dumps([asdict(admission), intent_json], sort_keys=True, ensure_ascii=False))
            if self.receipt is not None:
                if admission.operation_id != self._operation_id:
                    raise MockError('one-mock-operation-per-session')
                if signature != self._signature:
                    raise MockError('conflicting-mock-operation')
                return self.receipt
            if admission.expected_revision != self.revision:
                raise MockError('stale-mock-revision')
            try:
                parsed = parse_mario_reply_v2(intent_json, finish_reason='stop', allowed_scripts=SCRIPTS,
                                             current_script=self.script, allowed_transitions=POLICY)
            except MarioReplyError:
                raise MockError('invalid-mock-intent') from None
            if len(parsed.actions) != 1 or parsed.actions[0].target_script != SCRIPTS[1]:
                raise MockError('mock-jump-required')
            args_sha = digest(json.dumps({'target_script': parsed.actions[0].target_script}, sort_keys=True))
            receipt = Receipt('sophon-mario-mock-operation-v1', signature, digest(self.session_id),
                              digest(admission.operation_id), admission.turn_id, admission.generation,
                              admission.input_sha256, digest(admission.original_input), digest(admission.model_task),
                              args_sha, self.script, parsed.actions[0].target_script, self.revision,
                              self.revision + 1, 1, True, TERMINAL)
            # No await or external effect between validation and the stored state.
            self.script, self.revision, self.application_count = receipt.after_script, receipt.after_revision, 1
            self._operation_id, self._signature, self.receipt = admission.operation_id, signature, receipt
            return receipt
