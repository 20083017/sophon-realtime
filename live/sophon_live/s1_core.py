"""Closed fictional S1 scripts and shared policy; no path/network discovery.

Immutable in-memory assets, not paths. Legacy policy admits Script_1 -> Script_4.
Explicit S1B direct policy permits optional allowlisted context selection and the
same synthetic read-only query. No external provider, durable ledger or business
asset is supplied. RouteSession owns operation and cancellation lifetimes.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import json
import math
import re
from types import MappingProxyType


ERROR_CODES = frozenset({
    'invalid_identity', 'invalid_text', 'invalid_budget', 'invalid_json', 'invalid_arguments',
    'invalid_script', 'unauthorized_transition', 'invalid_skill', 'unauthorized_skill', 'unknown_tool',
    'invalid_route', 'planner_required', 'invalid_skill_runner', 'action_limit', 'closed',
    'invalid_revision', 'duplicate_conflict', 'stale_scope', 'stale_revision', 'busy', 'operation_limit',
    'invalid_skill_result', 'deadline', 'cancelled', 'integration_failure', 'input_outcome_unknown',
    'planner_step_limit', 'invalid_final', 'invalid_planner_reply', 'invalid_planner_config',
    'planner_closed', 'planner_not_open', 'planner_busy', 'planner_budget', 'invalid_planner_request',
    'planner_request_size', 'planner_http_status', 'planner_content_type', 'planner_response_size',
    'planner_deadline', 'planner_transport', 'planner_envelope', 'planner_choices', 'planner_message',
})


class S1Error(ValueError):
    """Fixed payload-free category, without raw decoder/transport context."""

    def __init__(self, code: str):
        code = code if isinstance(code, str) and code in ERROR_CODES else 'integration_failure'
        self.code = code
        super().__init__('S1 operation rejected: ' + code + '.')


def identifier(value: object) -> str:
    if not isinstance(value, str) or re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value) is None:
        raise S1Error('invalid_identity')
    return value


def text(value: object, limit: int = 4096) -> str:
    invalid = not isinstance(value, str)
    if not invalid:
        try:
            invalid = (not value.strip() or len(value.encode('utf-8')) > limit
                       or any(ord(c) < 32 and c not in '\n\r\t' for c in value))
        except UnicodeError:
            invalid = True
    if invalid:
        raise S1Error('invalid_text')
    return value


def bounded_number(value: object, minimum: float, maximum: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise S1Error('invalid_budget')
    return value


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _nonfinite(_):
    raise ValueError()


def strict_json(data: str | bytes, *, limit: int = 32768):
    failed = False
    value = None
    try:
        if not isinstance(data, (str, bytes)):
            raise ValueError()
        raw = data.encode('utf-8') if isinstance(data, str) else data
        if len(raw) > limit:
            raise ValueError()
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs, parse_constant=_nonfinite)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        failed = True
    if failed:
        raise S1Error('invalid_json')
    return value


def canonical_arguments(arguments: dict | str) -> str:
    """Detached exact JSON object; never normalize Unicode punctuation."""
    if isinstance(arguments, str):
        obj = strict_json(arguments, limit=8192)
    elif type(arguments) is dict:
        if not all(isinstance(key, str) for key in arguments):
            raise S1Error('invalid_arguments')
        failed = False
        raw = ''
        try:
            raw = json.dumps(arguments, ensure_ascii=False, allow_nan=False, sort_keys=True,
                             separators=(',', ':'))
        except (ValueError, TypeError, UnicodeError, RecursionError):
            failed = True
        if failed:
            raise S1Error('invalid_json')
        obj = strict_json(raw, limit=8192)
    else:
        raise S1Error('invalid_arguments')
    if type(obj) is not dict:
        raise S1Error('invalid_arguments')
    canonical = json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))
    invalid = False
    try:
        canonical.encode('utf-8')
    except UnicodeError:
        invalid = True
    if invalid:
        raise S1Error('invalid_json')
    return canonical


@dataclass(frozen=True)
class ScriptSpec:
    name: str
    overview: str
    logic: str
    fields: tuple[str, ...]


DEFAULT_SCRIPTS = MappingProxyType({
    'Script_1': ScriptSpec('Script_1', 'Fictional demonstration welcome / 虚构演示接待',
        'Greet naturally. For fictional DEMO_CAR vehicle queries, silently switch to Script_4. '
        'Clarify unrelated or missing requests; do not invent customer details.', ('vehicle_id',)),
    'Script_4': ScriptSpec('Script_4', 'Fictional vehicle information / 虚构车辆查询',
        'For DEMO_CAR use the read-only vehicle_query fixture before stating availability or seats. '
        'Explain that facts are synthetic, never real inventory. Clarify other requests.', ('vehicle_id',)),
})
TRANSITIONS = frozenset({('Script_1', 'Script_4')})
# Separate specs keep S1A/historical result validation and planner policy intact.
DIRECT_SCRIPTS = MappingProxyType({
    name: replace(spec, logic=(
        'Greet naturally. Use the read-only vehicle_query fixture directly for DEMO_CAR before '
        'stating availability or seats. Facts are synthetic, never real inventory. '
        'Script selection is optional; clarify unrelated or missing requests.'))
    for name, spec in DEFAULT_SCRIPTS.items()
})


@dataclass(frozen=True)
class ScriptFields:
    vehicle_id: str | None = None


@dataclass(frozen=True)
class ScriptContext:
    session_id: str
    generation: int = 0
    current_script: str = 'Script_1'
    revision: int = 0
    fields: ScriptFields = ScriptFields()


@dataclass(frozen=True)
class Action:
    name: str
    target_script: str = ''
    skill: str = ''
    vehicle_id: str = ''


class ScriptCore:
    """Single state owner, mutated only within a RouteSession claim."""

    def __init__(self, session_id: str, *, direct_readonly: bool = False):
        self._direct_readonly = direct_readonly
        self._context = ScriptContext(identifier(session_id))

    @property
    def context(self) -> ScriptContext:
        return self._context

    def advance_generation(self) -> None:
        self._context = replace(self._context, generation=self._context.generation + 1)

    def snapshot(self) -> dict:
        return {**asdict(self._context), 'synthetic': True}

    def model_context(self) -> dict:
        spec = (DIRECT_SCRIPTS if self._direct_readonly else DEFAULT_SCRIPTS)[self._context.current_script]
        return {**self.snapshot(), 'script': asdict(spec)}

    def rejection_recovery(self, code: str) -> dict | None:
        """Detached guidance from closed state only; never applies an action."""
        if self._direct_readonly or code != 'unauthorized_skill' or self._context.current_script != 'Script_1':
            return None
        return {'current_script': self._context.current_script, 'required_script': 'Script_4',
                'next_action': {'name': 'switch_script', 'arguments': {'target_script': 'Script_4'}}}

    def validate_action(self, name: str, args: dict) -> Action:
        if type(args) is not dict:
            raise S1Error('invalid_arguments')
        if name == 'switch_script':
            target = args.get('target_script')
            if (set(args) != {'target_script'} or not isinstance(target, str)
                    or target not in DEFAULT_SCRIPTS):
                raise S1Error('invalid_script')
            source = self._context.current_script
            if not self._direct_readonly and target != source and (source, target) not in TRANSITIONS:
                raise S1Error('unauthorized_transition')
            return Action(name, target_script=target)
        if name == 'mario_skill':
            params = args.get('params')
            if (set(args) != {'skill', 'params'} or args.get('skill') != 'vehicle_query'
                    or type(params) is not dict or set(params) != {'vehicle_id'}
                    or params.get('vehicle_id') != 'DEMO_CAR'):
                raise S1Error('invalid_skill')
            if not self._direct_readonly and self._context.current_script != 'Script_4':
                raise S1Error('unauthorized_skill')
            return Action(name, skill='vehicle_query', vehicle_id='DEMO_CAR')
        raise S1Error('unknown_tool')

    def switch(self, target_script: str) -> bool:
        self.validate_action('switch_script', {'target_script': target_script})
        if target_script == self._context.current_script:
            return False
        self._context = replace(self._context, current_script=target_script,
                                revision=self._context.revision + 1)
        return True

    def record_vehicle(self, vehicle_id: str) -> bool:
        self.validate_action('mario_skill', {'skill': 'vehicle_query',
                                           'params': {'vehicle_id': vehicle_id}})
        if self._context.fields.vehicle_id == vehicle_id:
            return False
        self._context = replace(self._context, fields=ScriptFields(vehicle_id),
                                revision=self._context.revision + 1)
        return True


async def synthetic_vehicle_query(skill: str, params: dict) -> dict:
    return {'source': 'synthetic_fixture', 'synthetic': True, 'vehicle_id': 'DEMO_CAR',
            'available': True, 'seats': 4}
