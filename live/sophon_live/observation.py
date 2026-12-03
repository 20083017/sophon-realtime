"""Private, opt-in bounded Live metadata, never a wire capability.

One task-owned journal / query-evidence Live session. Exclusive header creation
precedes model startup. Async writes are serialized and joined on cancellation.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat

SCHEMA = 'sophon-live-observation-v1'
CONFIG_SCHEMA = 'sophon-live-observation-config-v1'
PRODUCER = 'sophon_live.gateway'
VERSION = 1
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 4096
MAX_LINE = 32768
ROOT = Path(__file__).resolve().parents[2]


class ObservationError(ValueError):
    """Fixed codes; no private path or payload disclosure."""


def require(ok, code='invalid-internal-witness'):
    if not ok:
        raise ObservationError(code)


def identifier(value):
    return type(value) is str and 0 < len(value) <= 128 and all(33 <= ord(c) <= 126 for c in value)


def checked_path(value):
    require(isinstance(value, (str, Path)), 'invalid-witness-path')
    path = Path(value)
    try:
        require(path.is_absolute() and '..' not in path.parts and path.resolve() == path
                and not path.is_relative_to(ROOT)
                and not any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)()
                            for p in (path, *path.parents)), 'linked-or-noncanonical-witness-path')
    except (OSError, RuntimeError):
        raise ObservationError('invalid-witness-path') from None
    return path


def identity(info):
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'linked-or-nonregular-witness')
    return info.st_dev, info.st_ino


def parse(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'duplicate-witness-key')
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=pairs,
                          parse_constant=lambda _: require(False, 'invalid-witness-number'))
    except (ValueError, UnicodeError, RecursionError):
        raise ObservationError('corrupt-witness') from None


def read_file(path, limit):
    path = checked_path(path)
    before = path.stat()
    ident = identity(before)
    require(before.st_size <= limit, 'oversize-witness')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
    with os.fdopen(fd, 'rb') as source:
        require(identity(os.fstat(source.fileno())) == ident, 'replaced-witness')
        raw = source.read(limit + 1)
    require(len(raw) <= limit and identity(checked_path(path).stat()) == ident, 'replaced-or-oversize-witness')
    return raw, ident


@dataclass(frozen=True)
class Config:
    artifact_root: str
    journal_path: str
    task_id: str
    schema: str = CONFIG_SCHEMA

    @property
    def path(self):
        return checked_path(self.journal_path)

    def validate(self):
        root, path = checked_path(self.artifact_root), self.path
        require(self.schema == CONFIG_SCHEMA and identifier(self.task_id), 'invalid-witness-config')
        require(root.is_dir() and path != root and path.is_relative_to(root) and path.parent.is_dir(),
                'witness-artifact-root-escape')
        return self

    @classmethod
    def from_file(cls, path, expected_sha=None):
        raw, _ = read_file(path, 4096)
        require(expected_sha is None or hashlib.sha256(raw).hexdigest() == expected_sha, 'witness-config-pin-mismatch')
        obj = parse(raw)
        require(type(obj) is dict and set(obj) == {'schema','artifact_root','journal_path','task_id'}, 'invalid-witness-config')
        return cls(**obj).validate()


FIELDS = {
    'header': set(),
    'response_open': {'response_id','sources','input_horizon'},
    'native_done': {'response_id','native_status'},
    'local_drained': {'response_id'},
    'public_text': {'response_id','event_id','text_chars'},
    'public_ack': {'event_id','client_event_id'},
    'cancel': set(),
}
BASE = {'schema','producer','producer_version','task_id','seq','kind','session_id'}


def validate_row(row, config, seq):
    require(type(row) is dict and row.get('kind') in FIELDS)
    kind = row['kind']
    require(set(row) == BASE | FIELDS[kind] and row['schema'] == SCHEMA
            and row['producer'] == PRODUCER and type(row['producer_version']) is int
            and row['producer_version'] == VERSION and row['task_id'] == config.task_id
            and type(row['seq']) is int and row['seq'] == seq)
    require((kind == 'header' and seq == 0 and row['session_id'] is None)
            or (kind != 'header' and seq > 0 and identifier(row['session_id'])))
    for key in ('response_id','event_id'):
        if key in row: require(identifier(row[key]))
    if kind == 'native_done':
        require(row['native_status'] in ('completed','cancelled','failed','incomplete','unknown'))
    if kind == 'public_ack':
        require(row['client_event_id'] is None or identifier(row['client_event_id']))
    if kind == 'public_text':
        require(type(row['text_chars']) is int and 0 < row['text_chars'] <= 16384)
    if kind == 'response_open':
        require(type(row['sources']) is list and len(row['sources']) <= 8
                and all(type(s) is dict for s in row['sources']))
        source_keys = {'source_id','input_epoch','revision','input_range','frame_range','asr_range',
                       'idle_samples','rounding_error_num','accepted_ns','recognized_range','voiced_range'}
        for source in row['sources']:
            require(set(source) == source_keys and identifier(source['source_id']))
            for key in source_keys - {'source_id','input_range','frame_range','asr_range','recognized_range','voiced_range'}:
                require(type(source[key]) is int and abs(source[key]) <= 2**63-1)
            for key in ('input_range','frame_range','asr_range','recognized_range','voiced_range'):
                require(type(source[key]) is list and len(source[key]) == 2
                        and all(type(v) is int and 0 <= v <= 2**63-1 for v in source[key]))
        h = row['input_horizon']
        require(type(h) is dict and set(h) == {'input_samples','input_frames','asr_samples'}
                and all(type(v) is int and 0 <= v <= 2**63-1 for v in h.values()))
    return row


async def owned_io(function, *args):
    worker = asyncio.create_task(asyncio.to_thread(function, *args))
    interrupted = False
    while not worker.done():
        try:
            await asyncio.shield(worker)
        except asyncio.CancelledError:
            interrupted = True
    result = worker.result()
    if interrupted:
        raise asyncio.CancelledError
    return result


class Journal:
    def __init__(self, config):
        self.config = config.validate()
        self.seq, self.size, self.session_id = 0, 0, None
        self.lock = asyncio.Lock()
        self.fd = os.open(config.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
                          | getattr(os, 'O_BINARY', 0), 0o600)
        try:
            self.ident = identity(os.fstat(self.fd))
            self._write(self._row('header', None, {}))
        except BaseException:
            self.close()
            raise

    def _row(self, kind, session_id, fields):
        row = dict(schema=SCHEMA, producer=PRODUCER, producer_version=VERSION, task_id=self.config.task_id,
                   seq=self.seq, kind=kind, session_id=session_id, **fields)
        return validate_row(row, self.config, self.seq)

    def _write(self, row):
        require(self.fd is not None and identity(self.config.path.stat()) == self.ident
                and identity(os.fstat(self.fd)) == self.ident, 'replaced-witness')
        raw = (json.dumps(row, separators=(',', ':'), ensure_ascii=True, allow_nan=False)+'\n').encode('ascii')
        require(len(raw) <= MAX_LINE and self.seq < MAX_ROWS and self.size+len(raw) <= MAX_BYTES,
                'witness-capacity-exhausted')
        view = memoryview(raw)
        while view:
            count = os.write(self.fd, view)
            require(count > 0, 'witness-write-failed')
            view = view[count:]
        self.size += len(raw)
        self.seq += 1

    async def record(self, kind, session_id, **fields):
        async with self.lock:
            require(identifier(session_id) and self.session_id in (None, session_id), 'witness-session-conflict')
            self.session_id = session_id
            row = parse(json.dumps(self._row(kind, session_id, fields)))
            await owned_io(self._write, row)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self): return self
    def __exit__(self, *exc): self.close()


class Reader:
    """Partial final lines are pending, never evidence. Use to_thread in async.

    Bounded whole-file reads reject rotation and require a byte-identical prefix.
    """
    def __init__(self, config):
        self.config = config.validate()
        self.prefix, self.observed, self.seq, self.ident, self.partial = b'', b'', 0, None, False
        self.read()
        require(self.seq == 1 and not self.partial, 'fresh-ready-witness-required')

    async def poll(self):
        return await owned_io(self.read)

    def read(self):
        raw, ident = read_file(self.config.path, MAX_BYTES)
        require(self.ident in (None, ident) and raw.startswith(self.observed), 'replaced-or-rewritten-witness')
        self.observed = raw
        self.ident = ident
        tail = raw[len(self.prefix):]
        lines = tail.split(b'\n')
        self.partial = bool(lines[-1])
        require(len(lines[-1]) < MAX_LINE, 'oversize-witness-line')
        rows = []
        for line in lines[:-1]:
            require(len(line)+1 <= MAX_LINE and self.seq < MAX_ROWS, 'witness-capacity-exhausted')
            row = validate_row(parse(line), self.config, self.seq)
            if self.seq: rows.append(row)
            self.seq += 1
            self.prefix += line+b'\n'
        return rows
