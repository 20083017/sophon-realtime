"""Strict completed Mario reply validation, without inference or action execution.

This detached boundary supports nonblank speech and at most one script_jump.
It does not unwrap API/SSE envelopes, salvage model prose, or mutate Mario state.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
import json


class MarioReplyError(ValueError):
    """A fixed, payload-free validation error, not a business execution result."""


@dataclass(frozen=True)
class ScriptJump:
    """Validated intent only; even a non-noop transition has not been applied."""

    source_script: str
    target_script: str
    is_noop: bool


@dataclass(frozen=True)
class MarioReply:
    response: str
    actions: tuple[ScriptJump, ...]


def _identifier(value: object) -> bool:
    if (not isinstance(value, str) or not value
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)):
        return False
    try:
        value.encode("utf-8")
    except UnicodeError:
        return False
    return True


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for key, value in pairs:
        if key in obj:
            raise MarioReplyError("Reply JSON contains duplicate keys.")
        obj[key] = value
    return obj


def _constant(value: str) -> None:
    raise MarioReplyError("Reply JSON contains a nonfinite constant.")


def _parse_mario_reply(
    content: str, *, finish_reason: str, allowed_scripts: Collection[str], current_script: str,
    allow_empty: bool = False,
) -> MarioReply:
    """Validate complete content using explicit caller-owned script context.

    Only finish_reason='stop' is supported. Script context is required even for
    empty actions. A response is kept verbatim; actions are immutable metadata,
    not executed commands or receipts. All rejected inputs have fixed messages.
    """
    if (not isinstance(allowed_scripts, Collection)
            or isinstance(allowed_scripts, (str, bytes, bytearray, Mapping))):
        raise MarioReplyError("Allowed scripts must be a non-empty collection of identifiers.")
    names = tuple(allowed_scripts)
    if not names or not all(_identifier(name) for name in names):
        raise MarioReplyError("Allowed scripts must be a non-empty collection of identifiers.")
    allowed = frozenset(names)
    if not _identifier(current_script) or current_script not in allowed:
        raise MarioReplyError("Current script must be an allowed identifier.")
    if not isinstance(finish_reason, str) or finish_reason != "stop":
        raise MarioReplyError("Completion must finish with stop.")
    if not isinstance(content, str) or not content.strip():
        raise MarioReplyError("Reply content must be non-empty JSON text.")

    invalid_json = False
    try:
        obj = json.loads(content, object_pairs_hook=_object, parse_constant=_constant)
    except MarioReplyError:
        raise
    except (ValueError, RecursionError):
        # Includes JSON syntax errors and interpreter-specific integer limits.
        invalid_json = True
    # Raise outside the decoder exception handler: do not retain/chain its raw
    # content-bearing JSONDecodeError into a validation error or traceback.
    if invalid_json:
        raise MarioReplyError("Reply JSON is invalid.")
    if not isinstance(obj, dict) or set(obj) != {"response", "actions"}:
        raise MarioReplyError("Reply must contain exactly response and actions.")
    response = obj["response"]
    if not isinstance(response, str) or (not allow_empty and not response.strip()):
        raise MarioReplyError("Reply response must be nonblank text.")
    invalid_unicode = False
    try:
        response.encode("utf-8")
    except UnicodeError:
        invalid_unicode = True
    if invalid_unicode:
        raise MarioReplyError("Reply response must be valid Unicode text.")
    actions = obj["actions"]
    if not isinstance(actions, list) or len(actions) > 1:
        raise MarioReplyError("Reply actions must be an array with at most one action.")
    if not actions:
        return MarioReply(response, ())

    action = actions[0]
    if not isinstance(action, dict) or set(action) != {"skill", "params"}:
        raise MarioReplyError("Action must contain exactly skill and params.")
    if action["skill"] != "script_jump":
        raise MarioReplyError("Unsupported action; only script_jump metadata is allowed.")
    params = action["params"]
    if not isinstance(params, dict) or set(params) != {"target_script"}:
        raise MarioReplyError("Script jump params must contain exactly target_script.")
    target = params["target_script"]
    if not _identifier(target) or target not in allowed:
        raise MarioReplyError("Script jump target must be an allowed identifier.")
    return MarioReply(response, (ScriptJump(current_script, target, target == current_script),))


def parse_mario_reply(
    content: str, *, finish_reason: str, allowed_scripts: Collection[str], current_script: str,
) -> MarioReply:
    """V1 (unchanged default): nonblank response with zero or one jump intent."""
    return _parse_mario_reply(content, finish_reason=finish_reason,
                              allowed_scripts=allowed_scripts, current_script=current_script)


def parse_mario_reply_v2(
    content: str, *, finish_reason: str, allowed_scripts: Collection[str], current_script: str,
    allowed_transitions: Mapping[str, Collection[str]],
) -> MarioReply:
    """Opt-in V2: an authorized non-noop jump is silent; other replies speak.

    Policy is explicit caller-owned context, not inferred from membership or
    supplied by the model. This validates intent only, never applies a jump.
    No-action silence/omitted fields/internal skill exceptions are unsupported.
    """
    parsed = _parse_mario_reply(content, finish_reason=finish_reason,
                                allowed_scripts=allowed_scripts, current_script=current_script,
                                allow_empty=True)
    allowed = frozenset(allowed_scripts)
    if not isinstance(allowed_transitions, Mapping) or set(allowed_transitions) != allowed:
        raise MarioReplyError("An explicit closed transition policy is required.")
    policy = {}
    for source, targets in allowed_transitions.items():
        if (not isinstance(targets, Collection)
                or isinstance(targets, (str, bytes, bytearray, Mapping))
                or any(not _identifier(target) or target not in allowed or target == source
                       for target in targets)):
            raise MarioReplyError("Transition policy must contain allowed non-noop edges.")
        policy[source] = frozenset(targets)
    if parsed.actions:
        jump = parsed.actions[0]
        if jump.is_noop or jump.target_script not in policy[current_script]:
            raise MarioReplyError("Script transition is not authorized by policy.")
        if parsed.response != "":
            raise MarioReplyError("V2 script jump response must be exactly empty.")
    elif not parsed.response.strip():
        raise MarioReplyError("V2 no-action response must be nonblank text.")
    return parsed


FIXTURE_OPENING = 'FICT fixture opening only; no business action or speech is authorized.'
FIXTURE_CLARIFICATION = 'FICT fixture only: please clarify the current vehicle context; no fact is authorized.'


@dataclass(frozen=True)
class VehicleRead:
    """V3 fixture-only intent; no identity, admission or execution receipt."""
    query: str


@dataclass(frozen=True)
class FixtureMarioReply:
    response: str
    actions: tuple[ScriptJump | VehicleRead, ...]


def parse_mario_reply_v3(
    content: str, *, finish_reason: str, allowed_scripts: Collection[str], current_script: str,
    allowed_transitions: Mapping[str, Collection[str]],
) -> FixtureMarioReply:
    """Closed fixture V3, NOT authorization for arbitrary fact-bearing prose.

    Only a silent named read, a V2-policy jump, or the exact fixture opening.
    The independently owned current context/lookup query is checked at execution.
    """
    invalid = False
    try:
        invalid = type(content) is not str or len(content.encode('utf-8')) > 16384
    except UnicodeError:
        invalid = True
    if invalid or finish_reason != 'stop' or type(finish_reason) is not str:
        raise MarioReplyError('Invalid completed fixture reply.')
    obj = None
    try:
        obj = json.loads(content, object_pairs_hook=_object, parse_constant=_constant)
    except (ValueError, RecursionError):
        invalid = True
    if invalid or type(obj) is not dict or set(obj) != {'response', 'actions'}:
        raise MarioReplyError('Invalid fixture reply schema.')
    actions = obj['actions']
    if type(actions) is not list or len(actions) > 1:
        raise MarioReplyError('Fixture reply permits at most one action.')
    if actions and type(actions[0]) is dict and actions[0].get('skill') == 'skill_query_vehicle':
        action = actions[0]
        if set(action) != {'skill', 'params'} or obj['response'] != '':
            raise MarioReplyError('Fixture vehicle read must be silent and named.')
        params = action['params']
        if type(params) is not dict or set(params) != {'query'}:
            raise MarioReplyError('Fixture read params must contain exactly query.')
        query = params['query']
        try:
            invalid = (type(query) is not str or not query.strip() or len(query.encode('utf-8')) > 4096
                       or any((ord(c) < 32 and c not in '\t\r\n') or ord(c) == 127 for c in query))
        except UnicodeError:
            invalid = True
        if invalid:
            raise MarioReplyError('Invalid fixture lookup query.')
        # Validate the same closed caller-owned script policy for reads too.
        parse_mario_reply_v2(json.dumps({'response': FIXTURE_OPENING, 'actions': []}),
            finish_reason=finish_reason, allowed_scripts=allowed_scripts, current_script=current_script,
            allowed_transitions=allowed_transitions)
        return FixtureMarioReply('', (VehicleRead(query),))
    parsed = parse_mario_reply_v2(content, finish_reason=finish_reason, allowed_scripts=allowed_scripts,
                                 current_script=current_script, allowed_transitions=allowed_transitions)
    if not parsed.actions and parsed.response != FIXTURE_OPENING:
        raise MarioReplyError('Generated fixture prose is not an approved output.')
    return FixtureMarioReply(parsed.response, parsed.actions)
