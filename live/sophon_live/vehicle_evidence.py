"""FICT-only offline vehicle evidence at a query-only service seam.

No I/O, cache, runtime skill, speech rendering or admission authority. Caller-owned
context and a curated snapshot are mandatory. A matching fixture result is not
semantic commitment, a production fact, an installed option or playback proof.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
import json
import re


FIXTURE_DOMAIN = 'FICT_V13_ONLY'
SNAPSHOT_SCHEMA = 'FICT.vehicle.snapshot.v1'
RESULT_SCHEMA = 'FICT.vehicle.evidence.v1'
NOTICE = 'FICT: INVENTED FIXTURE ONLY; NOT A PRODUCTION CORPUS OR APPROVAL.'
MAX_SNAPSHOT_BYTES = 256 * 1024
MAX_RESULT_BYTES = 32 * 1024
MAX_QUERY_BYTES = 4096
MAX_PASSAGE_BYTES = 1024
MAX_TOP_K = 5
MAX_SOURCES = 32
MAX_EVIDENCE = 128
STATUSES = frozenset({'STANDARD', 'OPTIONAL', 'ABSENT', 'UNSPECIFIED'})
SOURCE_KINDS = frozenset({'SPEC_TABLE', 'MANUAL', 'FEATURE_GUIDE', 'POLICY'})


class EvidenceError(ValueError):
    """Fixed payload-free schema error; never echoes untrusted knowledge text."""


def _require(condition: bool) -> None:
    if not condition:
        raise EvidenceError('Invalid FICT evidence input.')


def _text(value: object, bound: int, *, multiline: bool = False) -> str:
    _require(type(value) is str)
    invalid = False
    try:
        size = len(value.encode('utf-8'))
    except UnicodeError:
        invalid = True
        size = 0
    _require(not invalid and 0 < size <= bound and bool(value.strip()))
    _require(not any((ord(c) < 32 and not (multiline and c in '\t\r\n')) or ord(c) == 127 for c in value))
    return value


def _identifier(value: object) -> str:
    value = _text(value, 96)
    _require(re.fullmatch(r'FICT-[A-Za-z0-9][A-Za-z0-9._-]*', value) is not None)
    return value


def _keys(obj: object, keys: str) -> dict:
    _require(type(obj) is dict and set(obj) == set(keys.split()))
    return obj


def _choice(value: object, choices: set | frozenset) -> str:
    _require(type(value) is str and value in choices)
    return value


def _day(value: object) -> date:
    _require(type(value) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value) is not None)
    invalid = False
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        invalid = True
        parsed = date.min
    _require(not invalid)
    return parsed


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    obj = {}
    for key, value in pairs:
        _require(key not in obj)
        obj[key] = value
    return obj


def _not_number(value: str) -> None:
    raise EvidenceError('Invalid FICT evidence input.')


def _decode(content: object, bound: int) -> object:
    _text(content, bound, multiline=True)
    invalid = False
    try:
        obj = json.loads(content, object_pairs_hook=_pairs, parse_constant=_not_number, parse_float=_not_number)
    except (ValueError, RecursionError):
        invalid = True
        obj = None
    # Do not chain raw JSONDecodeError (it retains the input document).
    _require(not invalid)
    pending = [(obj, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        _require(depth <= 24 and count <= 12000)
        if type(item) is dict:
            pending.extend((k, depth + 1) for k in item)
            pending.extend((v, depth + 1) for v in item.values())
        elif type(item) is list:
            pending.extend((v, depth + 1) for v in item)
        elif type(item) is str:
            # Also rejects escaped lone surrogates, even in unknown fields.
            bad = False
            try:
                item.encode('utf-8')
            except UnicodeError:
                bad = True
            _require(not bad)
    return obj


def _json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))


@dataclass(frozen=True)
class VehicleIdentity:
    product_id: str | None
    model_id: str | None
    year: int | None
    trim_id: str | None
    market: str | None

    def __post_init__(self):
        for value in (self.product_id, self.model_id, self.trim_id, self.market):
            if value is not None:
                _identifier(value)
        _require(self.year is None or (type(self.year) is int and 1900 <= self.year <= 2200))

    @property
    def resolved(self) -> bool:
        return all(v is not None for v in (self.product_id, self.model_id, self.year, self.trim_id, self.market))


@dataclass(frozen=True)
class RequestContext:
    """Trusted current context, supplied independently, never parsed from query.

    request_id/generation must be maintained by the caller at result acceptance.
    They are equality bindings, not evidence of native commitment/authorization.
    """
    fixture_domain: str
    request_id: str
    generation: int
    snapshot_revision: str
    as_of: date
    identity: VehicleIdentity | None
    feature_id: str
    question_kind: str

    def __post_init__(self):
        _require(self.fixture_domain == FIXTURE_DOMAIN)
        for value in (self.request_id, self.snapshot_revision, self.feature_id):
            _identifier(value)
        _require(type(self.generation) is int and 0 <= self.generation <= 2**31 - 1)
        _require(type(self.as_of) is date)
        _require(self.identity is None or type(self.identity) is VehicleIdentity)
        _choice(self.question_kind, {'EQUIPMENT', 'GUIDANCE', 'OPERATIONAL'})

    def to_dict(self) -> dict:
        obj = asdict(self)
        obj['as_of'] = self.as_of.isoformat()
        return obj

@dataclass(frozen=True)
class Source:
    source_id: str
    source_revision: str
    source_kind: str
    title: str
    use_rights: str
    review: str
    valid_from: date
    valid_until: date


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    source_id: str
    source_revision: str
    section_locator: str
    record_kind: str
    identity: VehicleIdentity
    feature_id: str
    equipment_status: str | None
    valid_from: date
    valid_until: date
    support_text: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    """Only load_snapshot constructs a trusted, schema-checked FICT snapshot."""
    snapshot_id: str
    snapshot_revision: str
    sources: tuple[Source, ...]
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class Citation:
    evidence_id: str
    snapshot_revision: str
    source_id: str
    source_revision: str
    source_kind: str
    section_locator: str
    identity: VehicleIdentity
    feature_id: str
    equipment_status: str | None
    valid_from: date
    valid_until: date
    support_text: str

    def to_dict(self) -> dict:
        obj = asdict(self)
        obj['valid_from'] = self.valid_from.isoformat()
        obj['valid_until'] = self.valid_until.isoformat()
        return obj


@dataclass(frozen=True)
class EvidenceResult:
    """Typed fixture evidence or unresolved metadata; never a speech/action."""
    query: str
    binding: RequestContext
    policy: str
    status: str
    reason: str
    equipment_status: str | None
    citations: tuple[Citation, ...]

    def to_dict(self) -> dict:
        return dict(schema=RESULT_SCHEMA, domain=FIXTURE_DOMAIN, query=self.query,
                    binding=self.binding.to_dict(), policy=self.policy, status=self.status,
                    reason=self.reason, equipment_status=self.equipment_status,
                    citations=[c.to_dict() for c in self.citations])

    def to_json(self) -> str:
        content = _json(self.to_dict())
        _require(len(content.encode('utf-8')) <= MAX_RESULT_BYTES)
        return content


def _identity(obj: object) -> VehicleIdentity:
    obj = _keys(obj, 'product_id model_id year trim_id market')
    ident = VehicleIdentity(**obj)
    _require(ident.resolved)
    return ident


def load_snapshot(content: str, *, fixture_domain: str) -> Snapshot:
    """Strict immutable snapshot; FIXTURE_ONLY is not real-corpus permission.

    Bounds are byte/count limits, not truncation. Dates are inclusive UTC civil
    dates supplied explicitly by the caller; there is no implicit current clock.
    """
    _require(fixture_domain == FIXTURE_DOMAIN)
    obj = _keys(_decode(content, MAX_SNAPSHOT_BYTES),
                'schema domain snapshot_id snapshot_revision notice sources evidence')
    _require(obj['schema'] == SNAPSHOT_SCHEMA and obj['domain'] == FIXTURE_DOMAIN and obj['notice'] == NOTICE)
    sid, revision = _identifier(obj['snapshot_id']), _identifier(obj['snapshot_revision'])
    _require(type(obj['sources']) is list and len(obj['sources']) <= MAX_SOURCES)
    _require(type(obj['evidence']) is list and len(obj['evidence']) <= MAX_EVIDENCE)
    sources = {}
    for row in obj['sources']:
        row = _keys(row, 'source_id source_revision source_kind title use_rights review valid_from valid_until')
        source = Source(_identifier(row['source_id']), _identifier(row['source_revision']),
                        _choice(row['source_kind'], SOURCE_KINDS), _text(row['title'], 256),
                        _choice(row['use_rights'], {'FIXTURE_ONLY', 'DENIED', 'UNREVIEWED'}),
                        _choice(row['review'], {'REVIEWED_FICTIONAL', 'UNREVIEWED'}),
                        _day(row['valid_from']), _day(row['valid_until']))
        _require(source.title.startswith('FICT ') and source.valid_from <= source.valid_until)
        _require(source.source_id not in sources)
        sources[source.source_id] = source
    evidence = {}
    for row in obj['evidence']:
        row = _keys(row, 'evidence_id source_id source_revision section_locator record_kind identity feature_id equipment_status valid_from valid_until support_text keywords')
        eid = _identifier(row['evidence_id'])
        source_id, source_revision = _identifier(row['source_id']), _identifier(row['source_revision'])
        _require(eid not in evidence and source_id in sources)
        source = sources[source_id]
        _require(source.source_revision == source_revision)
        kind = _choice(row['record_kind'], {'TABLE', 'PASSAGE'})
        status = row['equipment_status']
        if kind == 'TABLE':
            _choice(status, STATUSES)
            _require(source.source_kind == 'SPEC_TABLE')
        else:
            _require(status is None and source.source_kind != 'SPEC_TABLE')
        keywords = row['keywords']
        _require(type(keywords) is list and len(keywords) <= 16)
        for word in keywords:
            _text(word, 64)
            _require(re.fullmatch(r'[^\W_]+', word) is not None and word == word.casefold())
        _require(len(set(keywords)) == len(keywords))
        _require((kind == 'TABLE' and not keywords) or (kind == 'PASSAGE' and bool(keywords)))
        start, end = _day(row['valid_from']), _day(row['valid_until'])
        support = _text(row['support_text'], MAX_PASSAGE_BYTES, multiline=True)
        section = _text(row['section_locator'], 128)
        _require(start <= end and support.startswith('FICT ') and section.startswith('FICT '))
        evidence[eid] = Evidence(eid, source_id, source_revision, section, kind,
                                 _identity(row['identity']), _identifier(row['feature_id']),
                                 status, start, end, support, tuple(keywords))
    return Snapshot(sid, revision, tuple(sorted(sources.values(), key=lambda s: s.source_id)),
                    tuple(sorted(evidence.values(), key=lambda e: e.evidence_id)))


def query_payload(original_query: str) -> dict[str, str]:
    """Preserve the legacy HTTP contract exactly; no context fields added."""
    return {'query': _text(original_query, MAX_QUERY_BYTES, multiline=True)}


def _inputs(snapshot: Snapshot, original_query: str, expected: RequestContext,
            policy: str, top_k: int) -> None:
    _require(type(snapshot) is Snapshot and type(expected) is RequestContext)
    query_payload(original_query)
    _choice(policy, {'K1', 'K2'})
    _require(type(top_k) is int and 1 <= top_k <= MAX_TOP_K)


def _unresolved(query: str, expected: RequestContext, policy: str, reason: str,
                citations: tuple[Citation, ...] = ()) -> EvidenceResult:
    return EvidenceResult(query, expected, policy, 'UNRESOLVED', reason, None, citations)


def retrieve(snapshot: Snapshot, original_query: str, *, expected: RequestContext,
             policy: str = 'K1', top_k: int = 3) -> EvidenceResult:
    """Exact K1 equipment / optional K2 guidance; no identity inference.

    EQUIPMENT never infers installation from prose or OPTIONAL. GUIDANCE returns
    literal passages only, not paraphrases or equipment claims. OPERATIONAL is
    always unresolved. Missing row means unknown, never ABSENT. Eligibility is
    evaluated before lexical ranking and before top_k; conflicts precede slicing.
    """
    _inputs(snapshot, original_query, expected, policy, top_k)

    def unresolved(reason, citations=()):
        return _unresolved(original_query, expected, policy, reason, citations)

    if snapshot.snapshot_revision != expected.snapshot_revision:
        return unresolved('SNAPSHOT_REVISION_MISMATCH')
    if expected.question_kind == 'OPERATIONAL':
        return unresolved('OPERATIONAL_SERVICE_REQUIRED')
    if expected.identity is None or not expected.identity.resolved:
        return unresolved('CLARIFY_IDENTITY')
    record_kind = 'TABLE' if expected.question_kind == 'EQUIPMENT' else 'PASSAGE'
    if record_kind == 'PASSAGE' and policy == 'K1':
        return unresolved('K2_REQUIRED')
    matched = [row for row in snapshot.evidence
               if row.identity == expected.identity and row.feature_id == expected.feature_id
               and row.record_kind == record_kind]
    if not matched:
        return unresolved('MISSING_ROW')
    sources = {source.source_id: source for source in snapshot.sources}
    applicable = []
    for row in matched:
        source = sources[row.source_id]
        if (source.use_rights == 'FIXTURE_ONLY' and source.review == 'REVIEWED_FICTIONAL'
                and source.valid_from <= expected.as_of <= source.valid_until
                and row.valid_from <= expected.as_of <= row.valid_until):
            applicable.append(row)
    if not applicable:
        return unresolved('NO_APPLICABLE_EVIDENCE')
    if record_kind == 'PASSAGE':
        # Exact words plus reviewed literal Han phrases in unsegmented text.
        # No NFKC, aliases, embedding or inferred paraphrase.
        tokens = frozenset(re.findall(r'[^\W_]+', original_query.casefold()))
        scores = {
            row.evidence_id: len(tokens.intersection(row.keywords) | {
                keyword for keyword in row.keywords
                if re.fullmatch(r'[\u3400-\u4dbf\u4e00-\u9fff]{2,}', keyword)
                and keyword in original_query
            })
            for row in applicable
        }
        applicable = [row for row in applicable if scores[row.evidence_id] > 0]
        applicable.sort(key=lambda row: (-scores[row.evidence_id], row.evidence_id))
        if not applicable:
            return unresolved('NO_KEYWORD_MATCH')
    else:
        applicable.sort(key=lambda row: row.evidence_id)
    citations = tuple(Citation(row.evidence_id, snapshot.snapshot_revision, row.source_id,
                               row.source_revision, sources[row.source_id].source_kind,
                               row.section_locator, row.identity, row.feature_id,
                               row.equipment_status, row.valid_from, row.valid_until, row.support_text)
                      for row in applicable[:top_k])
    if record_kind == 'TABLE':
        statuses = {row.equipment_status for row in applicable}
        if len(statuses) > 1:
            return unresolved('CONFLICT', citations)
        status = next(iter(statuses))
        if status == 'UNSPECIFIED':
            return unresolved('EQUIPMENT_UNSPECIFIED', citations)
    else:
        status = None
    return EvidenceResult(original_query, expected, policy, 'EVIDENCE', 'MATCHED', status, citations)


def validate_result(content: str, snapshot: Snapshot, original_query: str, *,
                    expected: RequestContext, policy: str = 'K1', top_k: int = 3) -> EvidenceResult:
    """Fail closed against CURRENT independent context and canonical snapshot.

    Pass strict serialized JSON at this boundary, not a decoder that already
    discarded duplicate keys. For the old preprocessor's resp.json(), the mock
    seam serializes its object for this check; that does not prove real transport
    JSON uniqueness/status validation. Never reuse the old expected context after
    a correction. Validation recomputes fixture evidence, not just echoed IDs.
    """
    _inputs(snapshot, original_query, expected, policy, top_k)
    invalid = False
    try:
        obj = _decode(content, MAX_RESULT_BYTES)
    except EvidenceError:
        invalid = True
        obj = None
    if invalid or type(obj) is not dict:
        return _unresolved(original_query, expected, policy, 'INVALID_RESULT')
    if 'binding' not in obj or _json(obj['binding']) != _json(expected.to_dict()):
        return _unresolved(original_query, expected, policy, 'CONTEXT_MISMATCH')
    canonical = retrieve(snapshot, original_query, expected=expected, policy=policy, top_k=top_k)
    # Canonical JSON comparison retains strict types (True != 1), rejects all
    # extra fields, and requires exact supporting text, IDs, provenance/status.
    if _json(obj) != canonical.to_json():
        return _unresolved(original_query, expected, policy, 'INVALID_EVIDENCE')
    return canonical
