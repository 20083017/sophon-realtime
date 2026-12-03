#!/usr/bin/env python3
"""Prepare exactly selected private M4As; offline unless --prepare is explicit.

No model, network, recording, package installation or source-media writes.
PyAV is imported only for explicit decoding. Partial artifacts are retained in
an exclusively created output directory; only a complete pair gets a manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    '_multiturn_audio_replay', Path(__file__).with_name('replay.py'))
replay = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = replay
_spec.loader.exec_module(replay)

SCHEMA = 'sophon-multiturn-audio-v1'
SELECTION_SCHEMA = 'sophon-multiturn-selection-v1'
ORIGIN = 'user-provided-private'
TURNS = (('hello', 'greeting'), ('get_car', 'vehicle-query'))
MAX_SOURCE_BYTES = 64 * 1024 * 1024
MAX_PCM_BYTES = 24000 * 15 * 2


class PreparationError(ValueError):
    """Fixed diagnostic code; no original media content or private paths."""


def checked_path(value, *, exists=True):
    if not isinstance(value, (str, Path)):
        raise PreparationError('invalid-path')
    path = Path(value)
    try:
        if (not path.is_absolute() or path.resolve(strict=exists) != path
                or any(part.is_symlink() or getattr(part, 'is_junction', lambda: False)()
                       for part in (path, *path.parents))):
            raise PreparationError('linked-or-noncanonical-path')
    except (OSError, RuntimeError):
        raise PreparationError('unavailable-path') from None
    return path


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise PreparationError('duplicate-json-field')
        obj[key] = value
    return obj


def _invalid_constant(value):
    raise PreparationError('invalid-json-number')


def read_selection(path):
    path = checked_path(path)
    try:
        with path.open('rb') as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            raise PreparationError('selection-too-large')
        obj = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise PreparationError('invalid-selection-json') from None
    if (type(obj) is not dict or set(obj) != {'schema', 'origin', 'turns'}
            or obj['schema'] != SELECTION_SCHEMA or obj['origin'] != ORIGIN
            or type(obj['turns']) is not list or len(obj['turns']) != 2):
        raise PreparationError('invalid-selection-contract')
    selected = []
    for turn, (turn_id, role) in zip(obj['turns'], TURNS):
        if (type(turn) is not dict
                or set(turn) != {'turn_id', 'role', 'source_path', 'source_sha256'}
                or turn['turn_id'] != turn_id or turn['role'] != role):
            raise PreparationError('invalid-turn-selection')
        sha = turn['source_sha256']
        if type(sha) is not str or len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha):
            raise PreparationError('invalid-source-hash')
        source = checked_path(turn['source_path'])
        if source.name != turn_id + '.m4a' or not source.is_file():
            raise PreparationError('invalid-source-selection')
        size, actual = source_identity(source)
        if actual != sha:
            raise PreparationError('selected-source-hash-mismatch')
        selected.append(dict(turn_id=turn_id, role=role, path=source, sha256=sha, file_bytes=size))
    return selected, hashlib.sha256(raw).hexdigest()


def source_identity(path):
    try:
        path = checked_path(path)
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if not 0 < before.st_size <= MAX_SOURCE_BYTES:
                raise PreparationError('source-size-bound')
            digest = hashlib.sha256()
            size = 0
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_SOURCE_BYTES:
                    raise PreparationError('source-size-bound')
                digest.update(chunk)
            after = os.fstat(stream.fileno())
            if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                    != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                    or size != after.st_size):
                raise PreparationError('source-changed-during-read')
            return size, digest.hexdigest()
    except OSError:
        raise PreparationError('source-read-failed') from None


def decode_aac(path):
    """Yield packed mono signed little-endian PCM16, using installed PyAV only."""
    try:
        import av
    except ImportError:
        raise PreparationError('installed-pyav-required') from None
    started = time.monotonic()
    try:
        with path.open('rb') as source:
            with av.open(source, mode='r', options={'protocol_whitelist': 'file,pipe'}) as container:
                if (not any(name in container.format.name.split(',') for name in ('mov', 'mp4', 'm4a'))
                        or len(container.streams.audio) != 1):
                    raise PreparationError('one-m4a-audio-stream-required')
                stream = container.streams.audio[0]
                ctx = stream.codec_context
                if (ctx.name != 'aac' or not 8000 <= ctx.sample_rate <= 192000
                        or not 1 <= len(ctx.layout.channels) <= 8):
                    raise PreparationError('unsupported-aac-format')
                resampler = av.AudioResampler(format='s16', layout='mono', rate=24000)
                count = 0
                for frame in container.decode(stream):
                    count += 1
                    if count > 10000 or time.monotonic() - started > 30:
                        raise PreparationError('decode-work-bound')
                    for output in resampler.resample(frame):
                        yield output.to_ndarray().astype('<i2', copy=False).tobytes()
                for output in resampler.resample(None):
                    yield output.to_ndarray().astype('<i2', copy=False).tobytes()
    except PreparationError:
        raise
    except Exception:
        # Codec exceptions can contain private filenames and container tags.
        raise PreparationError('aac-decode-failed') from None


def _write_json(path, obj):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(obj, stream, ensure_ascii=True, allow_nan=False, indent=2)
        stream.write('\n')


def prepare(selection, artifact_root, out, *, decoder=None):
    selected, selection_sha = read_selection(selection)
    artifact_root = checked_path(artifact_root)
    if not artifact_root.is_dir():
        raise PreparationError('artifact-directory-required')
    out = checked_path(out, exists=False)
    if (out == artifact_root or not out.is_relative_to(artifact_root)
            or out.is_relative_to(ROOT)):
        raise PreparationError('output-outside-private-artifact-scope')
    parent = checked_path(out.parent)
    if not parent.is_dir() or not parent.is_relative_to(artifact_root):
        raise PreparationError('contained-output-parent-required')
    if out.exists():
        raise PreparationError('output-already-exists')
    out.mkdir(mode=0o700)
    decoder = decode_aac if decoder is None else decoder
    manifest = dict(schema=SCHEMA, origin=ORIGIN, artifact_root=str(artifact_root), turns=[])
    try:
        for turn in selected:
            partial = out / (turn['turn_id'] + '.partial.wav')
            with partial.open('xb') as raw:
                with wave.open(raw, 'wb') as output:
                    output.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
                    count = 0
                    for chunk in decoder(turn['path']):
                        if type(chunk) is not bytes or len(chunk) % 2:
                            raise PreparationError('invalid-decoded-pcm')
                        count += len(chunk)
                        if count > MAX_PCM_BYTES:
                            raise PreparationError('decoded-audio-over-15s')
                        output.writeframesraw(chunk)
                    if not count:
                        raise PreparationError('decoded-audio-empty')
            size, sha = source_identity(turn['path'])
            if sha != turn['sha256'] or size != turn['file_bytes']:
                raise PreparationError('selected-source-changed')
            audio = replay.load_wav(partial)
            if audio.info['samples'] * 2 != count:
                raise PreparationError('decoded-byte-count-mismatch')
            destination = out / (turn['turn_id'] + '.wav')
            partial.rename(destination)
            manifest['turns'].append(dict(turn_id=turn['turn_id'], role=turn['role'],
                source=dict(name=turn['path'].name, sha256=sha, file_bytes=size),
                wav=str(destination), audio=audio.info))
        for turn in selected:
            size, sha = source_identity(turn['path'])
            if sha != turn['sha256'] or size != turn['file_bytes']:
                raise PreparationError('selected-source-changed')
        _write_json(out / 'preparation-receipt.json', dict(
            schema='sophon-multiturn-preparation-v1', status='prepared',
            selection_sha256=selection_sha, origin=ORIGIN,
            source_writes=0, normalization=False, explicit_trimming=False,
            model_loads=0, model_requests=0, prepared_turns=2))
        _write_json(out / 'audio-manifest.json', manifest)
        return manifest
    except Exception as exc:
        code = str(exc) if isinstance(exc, PreparationError) else 'audio-preparation-failed'
        _write_json(out / 'failure.json', dict(
            schema='sophon-multiturn-preparation-failure-v1', error=code,
            origin=ORIGIN, partial_artifacts_retained=True))
        if isinstance(exc, PreparationError):
            raise
        raise PreparationError(code) from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--selection', help='private exact-source selection JSON')
    parser.add_argument('--artifact-root', help='existing configured private artifact directory')
    parser.add_argument('--out', help='new contained output directory; must not exist')
    args = parser.parse_args(argv)
    if not args.prepare:
        if any((args.selection, args.artifact_root, args.out)):
            parser.error('paths require --prepare; no conversion performed')
        print(json.dumps(dict(schema=SCHEMA, status='offline', conversions=0, model_requests=0)))
        return 0
    if not all((args.selection, args.artifact_root, args.out)):
        parser.error('--prepare requires --selection, --artifact-root and --out')
    try:
        manifest = prepare(args.selection, args.artifact_root, args.out)
        print(json.dumps(dict(schema=SCHEMA, status='prepared', turns=len(manifest['turns']),
                              model_requests=0, origin=ORIGIN)))
        return 0
    except (PreparationError, OSError):
        print('audio-prepare: selected media or artifact contract failed; no model request', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
