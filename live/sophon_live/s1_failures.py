"""Closed payload-free S1 failure categories shared by observations and relay.

These are diagnostic outcomes, not a product state machine or native identities.
"""
from enum import Enum


class FailureCategory(str, Enum):
    ALLOWANCE_EXHAUSTED = 'allowance_exhausted'
    INPUT_ENDPOINT_TIMEOUT = 'input_endpoint_timeout'
    ASR_READINESS_TIMEOUT = 'asr_readiness_timeout'
    SCRIPT_GUARD_REJECTED = 'script_guard_rejected'
    UPSTREAM_CLOSED = 'upstream_closed'
    CLIENT_DISCONNECTED = 'client_disconnected'
    SESSION_TIMEOUT = 'session_timeout'
    CANCELLED = 'cancelled'
    APPLICATION_FAILURE = 'application_failure'
    UPSTREAM_REJECTED = 'upstream_rejected'


FAILURE_CATEGORIES = frozenset(category.value for category in FailureCategory)
