"""Bounded P1a/v4/v5/v6/v7/v8/v9 AST witnesses, not a serving environment or runtime-gate proof.

Only allowlisted whole original method nodes execute, never module imports or
startup. Resource fakes do not replace scheduling, parsing or guard logic.
The owned-phase controllers live here, not in a fourth runner/configuration file.
"""
from __future__ import annotations
import __future__
import ast
import base64
import asyncio
import copy
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass
import difflib
import hashlib
import inspect
import json
import marshal
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from types import SimpleNamespace as NS
from urllib.parse import urlparse, parse_qs
import unittest

ROOT = Path(__file__).resolve().parents[2]
# Explicit fresh phase output; absent selector preserves the exhausted P1a owner.
CONTROL_OUTPUT = os.environ.get('SOPHON_NATIVE_CONTROL_OUTPUT')
RESPONSE_OUTPUT = os.environ.get('SOPHON_NATIVE_RESPONSE_OUTPUT')
ASR_OUTPUT = os.environ.get('SOPHON_NATIVE_ASR_OUTPUT')
ASR_PHASE = bool(CONTROL_OUTPUT or RESPONSE_OUTPUT or ASR_OUTPUT)
PARSER_OUTPUT = os.environ.get('SOPHON_NATIVE_PARSER_OUTPUT')
DELIVERY_OUTPUT = os.environ.get('SOPHON_NATIVE_DELIVERY_OUTPUT')
RESULT_OUTPUT = os.environ.get('SOPHON_NATIVE_RESULT_OUTPUT')
PUBLICATION_OUTPUT = os.environ.get('SOPHON_NATIVE_PUBLICATION_OUTPUT')
if sum(bool(p) for p in (CONTROL_OUTPUT, RESPONSE_OUTPUT, ASR_OUTPUT, PARSER_OUTPUT, DELIVERY_OUTPUT, RESULT_OUTPUT, PUBLICATION_OUTPUT)) > 1:
    raise RuntimeError('select one output phase')
FIX_OUTPUT = CONTROL_OUTPUT or RESPONSE_OUTPUT or ASR_OUTPUT or PARSER_OUTPUT or DELIVERY_OUTPUT or RESULT_OUTPUT or PUBLICATION_OUTPUT
FLEX_PHASE = bool(ASR_PHASE or PARSER_OUTPUT or DELIVERY_OUTPUT or RESULT_OUTPUT)
CASE_CAP = 280 if CONTROL_OUTPUT else 218 if RESPONSE_OUTPUT else 193 if ASR_PHASE else 155 if PARSER_OUTPUT else 120 if DELIVERY_OUTPUT else 90 if RESULT_OUTPUT else 60
LEGACY_OUTPUT = Path(os.environ['LOCALAPPDATA'])/'Sophon'/'v11-p1a'
OUTPUT = Path(FIX_OUTPUT) if FIX_OUTPUT else LEGACY_OUTPUT
CACHE, LOG, RECEIPT = OUTPUT/'pycache', OUTPUT/'probes.log', OUTPUT/'ownership.json'
OWNER = ('2026-11-26-sophon-mario-native-harness-v11/'
         + ('v10/native-speech-control-v1' if CONTROL_OUTPUT else
            'v9/response-owner-fix' if RESPONSE_OUTPUT else
            'v8/asr-turn-fix' if ASR_PHASE else
            'v7/parser-guard-fix' if PARSER_OUTPUT else
            'v6/realtime-delivery-fix' if DELIVERY_OUTPUT else
            'v5/result-lifecycle-fix' if RESULT_OUTPUT else
            'v4/publication-fix' if FIX_OUTPUT else 'v3/P1a'))
HEAD = '659a0a28aea8ec7714fa1982afeb57b0f57cf234'
# Immutable P0 identities; never refresh from a changed disk/plan.
P0 = {
    'live/sophon_live/realtime.py': 'f0432deea88aaa5b2924fc70ce62601250d7c9faf9fcd4e6137d9ef3fc018614',
    'live/sophon_live/gateway.py': 'ef982b4f1f17abcc97d6aa00172286c86a9530cb09966cf82a25b95200d0c770',
    'live/sophon_live/adapters.py': '0e1b5a1ce1cb0529c70fda5cb7afcc2074c689e1380919b655b88cae5fdc7691',
    'live/sophon_live/backend.py': '276c8f7f5c729d8c192f5c54607fa6c3abc9eeb284a9efa0c2d47bb6d0c31e7d',
    'live/sophon_live/grounding.py': '2e35a8b21620938d8026c20d9487107a50c75dca677b454dbfb554c95f7d07ce',
    'live/sophon_live/mario_bridge.py': 'fa8bdc0cce169cb40198ce6f75c8f3a9ddb21f4d7c930a259630bbeacac0567c',
    'live/sophon_live/mario_runtime.py': '89421cc0e93672bf9648f4d8bb2b5e58ba825334f4033c42e42a5e2e34323c0a',
    'live/sophon_live/mario_reply.py': 'a63ee5f5ac6ca9894f9176e17dfaf3a60f7b98aa33e709023807d7006a3b1fc6',
    'live/tests/test_mario_runtime.py': '3cdf38a868bc2ac74db61bcd6e033a208fa4bf6accc65b2ed10d7181143250b9',
    'live/tests/test_mario_reply.py': '240e76c89972c75335476efceea80bf0daf72edee9a5e3d0b20f413ba189fa42',
    'live/tests/test_mario_integration.py': '5cc6291b215444179cf107eeaa3c54b03068f1e7af393361fe5e730b44e9c1ca',
    'tag/plugin/sophon_realtime/duplex.py': '569239016559a59a25fb7f64f0fff5eb9a40223fb088329fa2440c75ec7c2894',
    'tag/plugin/sophon_realtime/bridge.py': 'ec42b8b17c67d293090ea9f16d83e37f0aa6957725d9352cdba9cbd1ee4aa33c',
    'tag/plugin/sophon_realtime/tools.py': '2fe8974ab777a889f2cebeea7b3050970805796b8c56a940065bff2c8824c187',
    'tag/plugin/sophon_realtime/proc.py': 'ae7332f398f9b84407a08ff51bba0977842311dfdde5fc5eb16ec057bca8efcd',
    'tag/plugin/sophon_realtime/pipeline.py': 'e8b45fc5b5236c309f86eb0c25949b4268d215ef62a9d3b63f742dd7dee29193',
    'tag/plugin/sophon_realtime/__init__.py': '83da74a11860a18957935fa275bd38f1aedbf7f8d10ea13dbd4ee565db60dc88',
    'tag/install.sh': 'a7560ca6ebe892964c8b7f3ab5d933b7a301866b7426b6478fc886b05f160375',
    'tag/start.sh': '00256065fbf46bbd3fff87115683543c42d374476e615002e51ef904eee6e8e1',
    'tag/plugin/pyproject.toml': '375b13d9c134d1d59577060c23721e8bcc4da8c39a1c0b7cc73a7b6a69d34270',
    'tag/config/sophon_realtime_tag_1gpu.yaml': '4023461bda7c7c7f61b7912649bf5749be27481ebf3ffab0b6d052e070b7b2b1',
    'tag/plugin/sophon_realtime/deploy/sophon_realtime_tag_1gpu.yaml': '4023461bda7c7c7f61b7912649bf5749be27481ebf3ffab0b6d052e070b7b2b1',
    'tag/config/system_prompt.json': '96d751bb433108a521e01cd8fd51a0074f0858d0e27dcae253e04948eb246628',
    'live/start_live.sh': '41865f611d18f07cfd780f5c6299d264b95b47ff71c7551a8806e6ff317e5b9f',
}
DUPLEX, TOOLS, PROC = ['tag/plugin/sophon_realtime/'+n+'.py' for n in ('duplex', 'tools', 'proc')]
REALTIME, GATEWAY, GROUNDING = ['live/sophon_live/'+n+'.py' for n in ('realtime', 'gateway', 'grounding')]
# v4 authorized reviewed patch, NOT a refreshed P0 baseline or disk-derived pin.
V4_PATCH = {DUPLEX: '33fe2164a01afaa691293e98e146df7d27d38032f43ae999e90e2a1873908b66'}
# Explicit reviewed v5 override, changed only after the authorized product diff.
V5_PATCH = {DUPLEX: '5ba505f92f6761760f7f9130775c1f28d94b37374e1f965e19d0373ea2fa7db9'}
# v6 starts against the immutable v5 native owner; explicit Realtime pin follows diff review.
V6_PATCH = {**V5_PATCH, REALTIME: 'd103d5c2c6c76ff46bfa7fd14c52dfd8c5499e0b900a45e7b5498755c6b2ddc3'}
# Reviewed v7 pins advance only after scoped product review; P0/v4/v5/v6 immutable.
V7_PATCH = {**V6_PATCH,
            TOOLS: '74082442ed7847091fa8fa5367db033e1263f43052bca4331445bc715eee156f',
            REALTIME: '1580ef9b8f836bce397b13a22936f7f5cdcbcb42ecf406c57c6347558703c927'}
# Explicit reviewed v8 override, advanced only after product diff review.
V8_PATCH = {**V7_PATCH, REALTIME: '1d821f60827bbc4c0fadcf650196816f0e7f496d230e4daed726270ad8c649bb'}
# Explicit v9 postpatch override after owner/method diff review; v8 remains immutable.
V9_PATCH = {**V8_PATCH, REALTIME: '1838583234800be985bb0df24c79d8810f989ea82bbdbefd69d8c7053e4cd3c9'}
# Explicit v10 reviewed overrides, never refresh historical dictionaries.
V10_PATCH = {**V9_PATCH,
    REALTIME: '9b49b39d2b5363629210ce1a88ea0f06196c5a2a8c25ddc85d446d79537fbb11',
    'live/sophon_live/adapters.py': '2162c9ad0190835910c1eff1cbb2eaf7d7c7fb0a3b94deec655c3237cfa29204',
    'tag/plugin/sophon_realtime/bridge.py': '88c07a6b2835cbdc841c141aeba266d2354454202ac86e52a13550b5f59b06d9',
    DUPLEX: 'fe7686ea007372a0eafa2c921397aa1c6cfb3633fd5b42c3098e228db3d2dfc2'}
AUTHORIZED_PATCH = V10_PATCH if CONTROL_OUTPUT else V9_PATCH if RESPONSE_OUTPUT else V8_PATCH if ASR_PHASE else V7_PATCH if PARSER_OUTPUT else V6_PATCH if DELIVERY_OUTPUT else V5_PATCH if RESULT_OUTPUT else V4_PATCH if PUBLICATION_OUTPUT else {}


def source_hash(rel):
    return AUTHORIZED_PATCH.get(rel, P0[rel])

TAG_METHODS = ('_announce', '_run_tools', '_bridge_result', '_bridge_say', '_release', '_drop', '_spec_alive', '_finish_reply_inner', '_prune_client_calls', 'plan_append', '_hist', '_asst')
RT_METHODS = ('__init__', 'close', '_receive_output', '_ack_output', '_flush_outputs', 'on_event', '_guard', '_call', '_say', '_engine_events', '_asr', 'send', 'error', '_begin',
              '_begin_message', '_finish', '_finish_if_empty', '_track', '_route', '_release_hold')
if PARSER_OUTPUT or ASR_PHASE:
    RT_METHODS += ('_validate_tool_call',)
if ASR_PHASE:
    RT_METHODS += ('_user', '_cut_user', '_invalidate_input', '_asr_done', '_tool_current',
                   '_queue_tool', '_tool_worker', '_process_tool', '_delegate', '_vad_end')
if CONTROL_OUTPUT or RESPONSE_OUTPUT:
    RT_METHODS += ('_bind_native',)
if CONTROL_OUTPUT:
    TAG_METHODS += ('_plan_append', '_speech_id', '_speech_bind', '_speech_close', '_speech_keep_calls', '_speech_caps', '_speech_control', '_finish_check')
    RT_METHODS += ('_fence_speech', '_speech_control_event', '_say_controlled')
ADAPTER_METHODS = ('__init__', 'start', 'send_audio', 'set_instructions', 'say', 'tool_result', '_recv', '_poll', 'close',
                   '_speech_id', '_speech_http', '_speech_capabilities', '_speech_command', 'speech_say', 'speech_control', '_speech_event')
BRIDGE_METHODS = ('__init__', 'start', '_control_http', 'push', 'pop')
BUFFER_METHODS = ('_start_check', '_speech_expire', '_speech_append', '_res', 'prepare_append', 'prepare_commit')
LIVE_METHODS = ('on_event' , '_post', 'send', 'error', '_mario_current')
ANCHORS = {}
CURRENT = ContextVar('native_case')
CACHE_BYTES = None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contained(path, root):
    path = Path(path)
    if not path.resolve().is_relative_to(root.resolve()):
        raise RuntimeError('path escapes root')
    for a in (path, *path.parents):
        if a.exists() and (a.is_symlink() or a.is_junction()):
            raise RuntimeError('linked path forbidden')
    return path


def verify_sources():
    for rel, expected in P0.items():
        if digest(contained(ROOT/rel, ROOT).read_bytes()) != source_hash(rel):
            raise RuntimeError('reviewed source identity changed: '+rel)
    if not (PARSER_OUTPUT or ASR_PHASE):
        head = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True,
                              text=True, check=True, timeout=10).stdout.strip()
        if head != HEAD:
            raise RuntimeError('P0 HEAD changed')
    if FLEX_PHASE:
        receipt = json.loads(RECEIPT.read_text(encoding='utf-8'))
        for rel, expected in receipt['phase_sources'].items():
            if digest(contained(ROOT/rel, ROOT).read_bytes()) != expected:
                raise RuntimeError('reviewed phase source changed: '+rel)
        methods = {}
        for name in ('test_native_tool_lifecycle', 'test_native_realtime_contract'):
            text = (ROOT/f'live/tests/{name}.py').read_text(encoding='utf-8')
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith('test_'):
                    methods[name+'.'+node.name] = digest(ast.get_source_segment(text, node).encode())
        allowed = receipt.get('fixture_method_overrides', {}) if DELIVERY_OUTPUT or ASR_PHASE else {}
        if any(methods.get(k) != allowed.get(k, v) for k, v in receipt['original_test_methods'].items()):
            raise RuntimeError('original test method changed')
        if DELIVERY_OUTPUT or PARSER_OUTPUT or ASR_PHASE:
            for name in ('test_native_tool_lifecycle', 'test_native_realtime_contract'):
                tree = ast.parse((ROOT/f'live/tests/{name}.py').read_text(encoding='utf-8'))
                for node in ast.walk(tree):
                    key = name+'.'+(getattr(node, 'name', '') or '')
                    if key in receipt['original_assertions']:
                        calls = [ast.dump(x, include_attributes=False) for x in ast.walk(node)
                                 if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute)
                                 and (x.func.attr.startswith('assert') or x.func.attr == 'safe')]
                        expected = receipt['original_assertions'][key]
                        if (digest(json.dumps(calls).encode()) if PARSER_OUTPUT or ASR_PHASE else calls) != expected:
                            raise RuntimeError('original assertion changed')


def verify_output():
    global CACHE_BYTES
    contained(OUTPUT, OUTPUT.parent)
    if OUTPUT.resolve().is_relative_to(ROOT) or not OUTPUT.is_absolute():
        raise RuntimeError('output must be absolute and external')
    historical = (LEGACY_OUTPUT, LEGACY_OUTPUT.parent/'v11-publication-fix',
                  LEGACY_OUTPUT.parent/'v11-result-lifecycle-fix',
                  LEGACY_OUTPUT.parent/'v11-realtime-delivery-fix',
                  LEGACY_OUTPUT.parent/'v11-parser-guard-fix') if ASR_PHASE else (LEGACY_OUTPUT, LEGACY_OUTPUT.parent/'v11-publication-fix',
                  LEGACY_OUTPUT.parent/'v11-result-lifecycle-fix',
                  LEGACY_OUTPUT.parent/'v11-realtime-delivery-fix') if PARSER_OUTPUT else (LEGACY_OUTPUT, LEGACY_OUTPUT.parent/'v11-publication-fix',
                  LEGACY_OUTPUT.parent/'v11-result-lifecycle-fix') if DELIVERY_OUTPUT else (
                  LEGACY_OUTPUT, LEGACY_OUTPUT.parent/'v11-publication-fix') if RESULT_OUTPUT else (LEGACY_OUTPUT,)
    if CONTROL_OUTPUT or RESPONSE_OUTPUT:
        historical += (LEGACY_OUTPUT.parent/'v11-asr-turn-fix',)
    if CONTROL_OUTPUT:
        historical += (LEGACY_OUTPUT.parent/'v11-response-owner-fix',)
    if FIX_OUTPUT and any(OUTPUT.resolve().is_relative_to(h.resolve())
                          or h.resolve().is_relative_to(OUTPUT.resolve()) for h in historical):
        raise RuntimeError('phase output overlaps historical output')
    receipt = json.loads(RECEIPT.read_text(encoding='utf-8'))
    if receipt.get('authorized_overrides', {}) != AUTHORIZED_PATCH:
        raise RuntimeError('phase override receipt mismatch')
    if receipt.get('owner') != OWNER or Path(receipt.get('root', '')).resolve() != ROOT or receipt.get('source_head') != HEAD:
        raise RuntimeError('unowned output: stop')
    if CONTROL_OUTPUT:
        for name, identity in receipt['historical_artifacts'].items():
            old = Path(name)
            if old.stat().st_size != identity['size'] or digest(old.read_bytes()) != identity['sha256']:
                raise RuntimeError('immutable historical proof changed')
    size = 0
    cache_size = 0
    for p in OUTPUT.rglob('*'):
        contained(p, OUTPUT)
        if p.is_file():
            file_size = p.stat().st_size
            size += file_size
            if p.is_relative_to(CACHE): cache_size += file_size
            if p not in (LOG, RECEIPT) and not p.is_relative_to(CACHE):
                raise RuntimeError('unexpected output file')
    if size > (12 if CONTROL_OUTPUT else 8 if PARSER_OUTPUT or ASR_PHASE else 5)*1024*1024 or (LOG.exists() and LOG.stat().st_size > (3 if CONTROL_OUTPUT else 2 if PARSER_OUTPUT or ASR_PHASE else 1)*1024*1024):
        raise RuntimeError('storage bound exceeded')
    CACHE_BYTES = cache_size
    return receipt, size


def append_log(test_id, source, event, identity, status, duration=0):
    for value in (test_id, event, identity, status):
        if not re.fullmatch(r'[A-Za-z0-9_./:+-]{1,400}', value):
            raise RuntimeError('unsafe metadata')
    if source != '-' and not re.fullmatch('[0-9a-f]{64}', source):
        raise RuntimeError('invalid source hash')
    # Every child runs -B and verifies the whole owned tree before/after the
    # suite. Cache bytes cannot grow during a run; avoid a Windows filesystem
    # traversal per event while retaining exact log/receipt/storage bounds.
    if CACHE_BYTES is None or not sys.dont_write_bytecode:
        raise RuntimeError('unverified output or writable runtime cache')
    log_size = LOG.stat().st_size if LOG.exists() else 0
    size = CACHE_BYTES + RECEIPT.stat().st_size + log_size
    row = json.dumps(dict(testID=test_id, sourcehash=source, eventtype=event,
                          syntheticidentity=identity, status=status, duration=round(duration, 6)))+'\n'
    length = len(row.encode('utf-8'))
    if log_size+length > (3 if CONTROL_OUTPUT else 2 if PARSER_OUTPUT or ASR_PHASE else 1)*1024*1024 or size+length > (12 if CONTROL_OUTPUT else 8 if PARSER_OUTPUT or ASR_PHASE else 5)*1024*1024:
        raise RuntimeError('log/storage bound exceeded')
    with LOG.open('a', encoding='utf-8', newline='\n') as stream:
        stream.write(row)


def extract(rel, env, owner, functions, constants=()):
    """Execute only whole original AST nodes, no rewritten body or imports."""
    path = contained(ROOT/rel, ROOT)
    raw = path.read_bytes()
    if digest(raw) != source_hash(rel):
        raise RuntimeError('reviewed extraction identity changed')
    source = raw.decode('utf-8')
    tree = ast.parse(source, filename=str(path))
    parent = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner) if owner else tree
    nodes, found = [], set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = {n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)}
            if names & set(constants):
                if not names <= set(constants):
                    raise RuntimeError('partial constant node forbidden')
                nodes.append(node)
                found |= names
    if found != set(constants):
        raise RuntimeError('missing constants')
    selected = []
    for name in functions:
        matches = [n for n in parent.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
        if len(matches) != 1:
            raise RuntimeError('missing/ambiguous method')
        decorators = matches[0].decorator_list
        if decorators and not (rel == DUPLEX and owner == 'SophonRealtimeDuplexPlugin' and name == '_asst'
                               and len(decorators) == 1 and isinstance(decorators[0], ast.Name)
                               and decorators[0].id == 'staticmethod'):
            raise RuntimeError('unreviewed decorated method')
        selected.append(matches[0])
    before = [ast.dump(n, include_attributes=True) for n in selected]
    exec(compile(ast.Module(body=nodes+selected, type_ignores=[]), str(path), 'exec',
                 flags=__future__.annotations.compiler_flag, dont_inherit=True), env)
    if before != [ast.dump(n, include_attributes=True) for n in selected]:
        raise RuntimeError('source AST mutated')
    for node in selected:
        fn = env[node.name]
        if isinstance(fn, staticmethod): fn = fn.__func__
        first_line = node.decorator_list[0].lineno if node.decorator_list else node.lineno
        if fn.__code__.co_firstlineno != first_line or fn.__code__.co_filename != str(path):
            raise RuntimeError('source/code anchor mismatch')
        anchor = dict(path=rel, line=node.lineno, end=node.end_lineno,
                      span=digest(ast.get_source_segment(source, node).encode()),
                      body=digest(ast.dump(ast.Module(body=node.body, type_ignores=[]), include_attributes=True).encode()),
                      code=digest(marshal.dumps(fn.__code__)))
        key = f'{rel}:{owner or "module"}.{node.name}'
        if key in ANCHORS and ANCHORS[key] != anchor:
            raise RuntimeError('method identity changed')
        ANCHORS[key] = anchor
    return env


class QuietLog:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class VirtualClock:
    def __init__(self):
        self.now, self.timers = 1000.0, []

    def monotonic(self):
        return self.now

    def time(self):
        return self.now

    def advance(self, seconds):
        if not 0 <= seconds <= 120:
            raise RuntimeError('virtual time bound')
        self.now += seconds

    def call_later(self, delay, callback):
        if not 0 <= delay <= 60 or len(self.timers) >= 32:
            raise RuntimeError('timer bound')
        timer = NS(delay=delay, callback=callback, cancelled=False)
        timer.cancel = lambda: setattr(timer, 'cancelled', True)
        self.timers.append(timer)
        return timer


class AsyncResources:
    """Real waits/tasks; virtualize timer and external ASR resource only."""
    def __getattr__(self, name):
        return getattr(asyncio, name)

    def get_running_loop(self):
        return NS(call_later=CURRENT.get().clock.call_later,
                  create_future=asyncio.get_running_loop().create_future,
                  run_in_executor=self.run_in_executor)

    async def wait(self, futures, *, timeout):
        if timeout > 3:
            raise RuntimeError('await barrier bound')
        CURRENT.get().wait_entered.set()
        return await asyncio.wait(futures, timeout=timeout)

    def run_in_executor(self, executor, function, *args):
        if executor is not None:
            raise RuntimeError('external executor forbidden')
        return CURRENT.get().spawn(self.to_thread(function, *args))

    async def to_thread(self, function, *args):
        # Fake ASR external resource, not a copied ASR/guard algorithm.
        result = function(*args)
        return await result if inspect.isawaitable(result) else result


class SyntheticUUID:
    def uuid4(self):
        case = CURRENT.get()
        case.next_id += 1
        return NS(hex=f'{case.next_id:032x}'[::-1])


def synthetic_id(prefix):
    case = CURRENT.get()
    case.next_id += 1
    return f'{prefix}_syn_{case.next_id:04d}'


class ForbiddenResource:
    def __getattr__(self, name):
        raise RuntimeError('unexercised numerical/startup resource: '+name)


class Samples:
    """Generated sample-count metadata only, not numerical acoustics."""
    def __init__(self, size=2400):
        if not 0 <= size <= 32000:
            raise RuntimeError('sample metadata bound')
        self.size = size

    def __getitem__(self, key):
        if not isinstance(key, slice):
            raise RuntimeError('metadata slice only')
        return Samples(len(range(*key.indices(self.size))))


def environment():
    return dict(__name__='p1a_inert_source', asyncio=AsyncResources(), json=json, re=re,
                Mapping=Mapping, difflib=difflib, uuid=SyntheticUUID(), os=NS(environ={}),
                time=NS(monotonic=lambda: CURRENT.get().clock.monotonic(), time=lambda: CURRENT.get().clock.time()),
                log=QuietLog(), logger=QuietLog(), np=ForbiddenResource(),
                websockets=NS(ConnectionClosed=ConnectionError), _id=synthetic_id)


def inert(scope, names):
    owner = type('InertOwner', (), {n: getattr(scope, n) for n in names})
    return owner.__new__(owner)


def load_bindings():
    tools = NS(**extract(TOOLS, environment(), None,
                        ('cut_tool', 'has_tool', '_loads', 'parse_tool_calls')
                        + (('_unique_object', '_invalid_constant', '_finite_float') if PARSER_OUTPUT or ASR_PHASE else ()),
                        ('TC_OPEN', 'TC_CLOSE', '_RE_CALL', 'MAX_STEPS', 'WAIT')))
    proc = NS(**extract(PROC, environment(), None, ('tag_clean', 'strip_tags'), ('POINT', 'SPAN', 'CLOSE', 'TAG_RE')))
    env = dict(environment(), _tools=tools, _strip_tags=proc.strip_tags, _tag_clean=proc.tag_clean,
               DuplexRuntimeConfigError=ValueError, DuplexAppendPlan=lambda **kw: NS(**kw),
               base64=NS(b64decode=lambda value, **kw: b''),
               np=NS(frombuffer=lambda *a, **kw: NS(copy=lambda: Samples())))
    extract(DUPLEX, env, None, ('_display', '_degenerate'), ('REP_GUARD', 'LEAD_TRIM', 'SR', 'HIST_TURNS', 'HIST_SEC', 'SYS') + (('NATIVE_SPEECH_CONTROL_V1',) if CONTROL_OUTPUT else ()))
    extract(DUPLEX, env, 'SophonRealtimeDuplexPlugin', TAG_METHODS)
    plane = extract(DUPLEX, dict(env), 'SophonDataPlane', ('project', '_project_legacy', '_project_speech', 'close_session') if CONTROL_OUTPUT else ('project',))
    ground = NS(**extract(GROUNDING, environment(), None,
                         ('_norm', 'word_numbers', 'spoken_forms', 'spelled_joins', '_values', 'check', 'guard_message', 'failure_hint'),
                         ('PLACEHOLDER_NAMES', 'PLACEHOLDER_VALUES', 'PLACEHOLDER_DOMAINS', 'FREE_TEXT_KEYS',
                          'NUM_WORDS', '_UNITS', '_TENS', '_SCALE', '_MONTHS', '_ORD', '_CURRENCY')))
    backend_spec = extract('live/sophon_live/backend.py', environment(), None, (), ('DELEGATE_TOOL',))
    rt_env = dict(environment(), grounding=ground, copy=copy,
                  backend=NS(MODEL=False, ALL=False, DELEGATE_TOOL=backend_spec['DELEGATE_TOOL']),
                  np=NS(zeros=lambda count, dtype=None: Samples(count), float32='synthetic_float32',
                        concatenate=lambda arrays: Samples(sum(a.size for a in arrays))),
                  encode_audio=lambda samples, fmt: 'SYNTHETIC_AUDIO_METADATA',
                  decode_audio=lambda encoded, fmt: (Samples(1600), 16000))
    rt = extract(REALTIME, rt_env, 'RealtimeSession', RT_METHODS, ('GROUND',))
    live = extract(GATEWAY, environment(), 'LiveSession', LIVE_METHODS, ('RESULT_FMT', 'PROGRESS_FMT', 'DELEG_QUIET_S'))
    speech = None
    if CONTROL_OUTPUT:
        adapter_env = dict(environment(), aiohttp=NS(ClientTimeout=lambda **kw: NS(**kw), ClientError=ConnectionError),
                           base64=base64)
        adapter = extract('live/sophon_live/adapters.py', adapter_env, 'VllmOmniAdapter', ADAPTER_METHODS)
        bridge_env = dict(environment(), threading=threading, urlparse=urlparse, parse_qs=parse_qs)
        bridge = extract('tag/plugin/sophon_realtime/bridge.py', bridge_env, 'Bridge', BRIDGE_METHODS, ('PORT',))
        buffer_env = dict(env, __name__=__name__, dataclass=dataclass, PcmAppendReservation=object)
        source = (ROOT/DUPLEX).read_text(encoding='utf-8')
        node = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == '_Res')
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT/DUPLEX), 'exec', dont_inherit=True), buffer_env)
        ANCHORS[DUPLEX+':_Res.whole_class'] = dict(path=DUPLEX, line=node.lineno, end=node.end_lineno,
            span=digest(ast.get_source_segment(source, node).encode()),
            body=digest(ast.dump(node, include_attributes=True).encode()),
            code=digest(marshal.dumps(buffer_env['_Res'].commit.__code__)))
        buffer = extract(DUPLEX, buffer_env, 'SophonBuffer', BUFFER_METHODS, ('BC_RESUME', 'BC_WINDOW', 'BC_THR'))
        speech = NS(adapter=NS(**adapter), bridge=NS(**bridge), buffer=NS(**buffer))
    return NS(tools=tools, plugin=NS(**env), plane=NS(**plane), grounding=ground, realtime=NS(**rt), live=NS(**live), speech=speech)


BINDINGS = None


def bindings():
    global BINDINGS
    if BINDINGS is None:
        BINDINGS = load_bindings()
    return BINDINGS


def payload_size(value):
    def metadata(obj):
        if isinstance(obj, Samples):
            return {'synthetic_sample_count': obj.size}
        raise TypeError('nonfixture payload')
    size = len(json.dumps(value, ensure_ascii=False, default=metadata).encode('utf-8'))
    if size > 4096:
        raise RuntimeError('event exceeds4096 bytes')
    return size


class LimitedList(list):
    def __init__(self, session=None):
        super().__init__()
        self.session = session

    def append(self, value):
        payload_size(value)
        if self.session is not None:
            CURRENT.get().queue_reserve(self.session)
        if len(self) >= 32:
            raise RuntimeError('session queue exceeds32')
        super().append(value)

    def extend(self, values):
        for value in values:
            self.append(value)


class EventTape:
    def __init__(self):
        self.events = []

    def emit(self, event, session='syn_case', source=REALTIME):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', event) or not re.fullmatch(r'syn_[A-Za-z0-9_]+', session):
            raise RuntimeError('non-synthetic tape metadata')
        if len(self.events) >= (512 if CONTROL_OUTPUT else 256):
            raise RuntimeError('case tape exceeds256')
        self.events.append((event, session, source_hash(source)))


class MemoryWS:
    def __init__(self, case, session, source=REALTIME):
        self.case, self.session, self.source = case, session, source
        self.events = LimitedList(session)
        self.fail_type = None
        self.block_type, self.entered, self.resume = None, asyncio.Event(), None

    async def send(self, encoded):
        if len(encoded.encode('utf-8')) > 4096:
            raise RuntimeError('WS payload bound')
        event = json.loads(encoded)
        if event['type'] == self.block_type:
            self.entered.set()
            await self.resume
        if event['type'] == self.fail_type:
            self.fail_type = None
            raise ConnectionError('synthetic transport loss')
        self.events.append(event)
        self.case.tape.emit(event['type'], self.session, self.source)


class MemoryQueue(asyncio.Queue):
    def __init__(self, case, session):
        super().__init__(maxsize=32)
        self.case, self.session, self.count = case, session, 0
        self.received = asyncio.Event()
        self.audio_received = asyncio.Event()
        self.idle = asyncio.Event()

    def put_nowait(self, event):
        payload_size(event)
        self.case.queue_reserve(self.session)
        self.case.tape.emit('engine.enqueue.'+event['t'], self.session)
        self.idle.clear()
        return super().put_nowait(event)

    async def get(self):
        if self.empty(): self.idle.set()
        event = await super().get()
        self.count += 1
        self.received.set()
        self.case.tape.emit('engine.dequeue.'+event['t'], self.session)
        if event['t'] == 'audio': self.audio_received.set()
        return event


class MemoryEngine:
    def __init__(self, case, session):
        self.case, self.session, self.q = case, session, MemoryQueue(case, session)
        self.results, self.says, self.audio = LimitedList(session), LimitedList(session), LimitedList(session)
        self.result_handler = None
        self.result_ready, self.say_ready, self.cancel_requests = True, True, 0
        self.close_count = 0

    async def tool_result(self, call_id, output, speak=True):
        self.results.append((call_id, output, speak))
        self.case.tape.emit('engine.result', self.session)
        result = self.result_handler(call_id, output, speak) if self.result_handler else self.result_ready
        return await result if inspect.isawaitable(result) else result

    async def close(self):
        self.close_count += 1

    async def say(self, text):
        self.says.append(text)
        self.case.tape.emit('engine.say', self.session)
        return self.say_ready

    async def send_audio(self, samples):
        self.audio.append({'synthetic_sample_count': samples.size})
        self.case.tape.emit('engine.input_audio', self.session)


class MemoryBridge:
    def __init__(self, case, session):
        self.case, self.session, self.events = case, session, LimitedList(session)

    def push(self, key, event):
        self.events.append((key, dict(event)))
        self.case.tape.emit('native.tool_call', self.session, DUPLEX)


class FakeExecutor:
    """External effect/receipt resource, never an authorization/retry stand-in."""
    def __init__(self, case):
        self.case = case
        self.started, self.pending, self.receipts, self.deliveries = {}, set(), {}, {}

    def start(self, session):
        if session not in self.case.sessions or session in self.started or len(self.pending) >= 2:
            raise RuntimeError('operation/session/concurrency/retry bound')
        self.started[session] = 1
        self.pending.add(session)
        self.case.tape.emit('executor.start', session, DUPLEX)

    def complete(self, session):
        if session not in self.pending:
            raise RuntimeError('no pending effect')
        self.pending.remove(session)
        self.receipts[session] = 'syn_receipt_'+session
        self.case.tape.emit('executor.receipt', session, DUPLEX)
        return self.receipts[session]

    def delivery(self, session, receipt):
        if self.receipts.get(session) != receipt or self.deliveries.get(session, 0) >= 2:
            raise RuntimeError('initial delivery plus one same-receipt replay only')
        self.deliveries[session] = self.deliveries.get(session, 0)+1
        self.case.tape.emit('receipt.delivery', session, DUPLEX)


class Case:
    def __init__(self):
        self.clock, self.tape = VirtualClock(), EventTape()
        self.sessions, self.tasks, self.next_id = [], [], 0
        self.realtime_sessions = []
        self.queue_totals, self.futures = {}, []
        self.wait_entered = asyncio.Event()
        self.executor, self.unsupported = FakeExecutor(self), set()

    def session(self):
        if len(self.sessions) >= 2:
            raise RuntimeError('case exceeds2 sessions')
        session = f'syn_s{len(self.sessions)+1}'
        self.sessions.append(session)
        return session

    def queue_reserve(self, session):
        # Conservative cumulative bound also caps all simultaneously queued events.
        total = self.queue_totals.get(session, 0)+1
        if total > 32:
            raise RuntimeError('aggregate session queue/event bound exceeds32')
        self.queue_totals[session] = total

    def future(self):
        future = asyncio.get_running_loop().create_future()
        self.futures.append(future)
        return future

    def spawn(self, awaitable):
        task = asyncio.create_task(awaitable)
        self.tasks.append(task)
        return task

    async def barrier(self, event):
        await asyncio.wait_for(event.wait(), 3)

    def unknown(self, contract):
        self.unsupported.add(contract)
        self.tape.emit('unsupported.'+contract)

    def tag(self, session=None):
        session = session or self.session()
        plugin = inert(bindings().plugin, TAG_METHODS)
        buf = NS(lock=threading.Lock(), tool_mode='client', bridge_key=session,
                 history=LimitedList(session), call_entry={}, say_q=LimitedList(session), prev_user=None,
                 mute_rid=None, inflight_t=0, reservations=[], tool_followup=False, prev_rid=None, need_bind=False, call_state={}, gen=0, speech_ms=0, cut=None, last_said='', last_play=None, client_followup=None, lang='en', last_turn=None)
        plugin._reqs, plugin._spec_rid, plugin._spec_pending = {}, {}, {}
        plugin._bufs, plugin._keys = {session: buf}, {session: buf}
        plugin._render = lambda messages, tools=None: messages  # tokenizer resource: expose actual prompt messages
        plugin._orphan_say, plugin._spec_lock, plugin.bridge = {}, threading.Lock(), MemoryBridge(self, session)
        plane = inert(bindings().plane, ('project', '_project_legacy', '_project_speech', 'close_session') if CONTROL_OUTPUT else ('project',))
        if CONTROL_OUTPUT: buf.speech_control = None
        plane.plugin, plane.terminal = plugin, set()
        plane.is_terminal = plane.terminal.__contains__  # inert framework terminal resource
        return NS(plugin=plugin, buf=buf, plane=plane, session=session)

    def realtime(self, session=None):
        session = session or self.session()
        obj = inert(bindings().realtime, RT_METHODS)
        obj.__init__(MemoryWS(self, session), NS(), None, asyncio.Lock(),
                     lambda samples, source_rate, target_rate: samples, 'synthetic-model')
        obj.id, obj.ws, obj.engine = 'sess_'+session, MemoryWS(self, session), MemoryEngine(self, session)
        obj.cfg = {'tools': [{'name': 'lookup', 'parameters': {'type': 'object'}}], 'instructions': '',
                   'audio': {'input': {'transcription': True}}, 'output_modalities': ['audio']}
        obj.closed, obj.resp, obj.bo = False, None, None
        obj.heard, obj.seen, obj.pending_outputs = [], [], LimitedList(session)
        obj.guard_counts, obj.calls, obj.bk_wait = {}, {}, {}
        if not ASR_PHASE: obj._open = []  # v8 uses actual constructor ownership
        obj.asr_tasks, obj.tasks, obj.asr_lock = [], [], asyncio.Lock()
        obj.asr = lambda samples: 'SYNTHETIC_QUERY'
        obj.out_fmt, obj.in_fmt = ('pcm', 24000), ('pcm', 24000)
        obj.resample = lambda samples, source_rate, target_rate: samples
        obj.hold, obj.held, obj.user_audio, obj.user_item, obj.lang = None, [], [], None, 'en'
        self.realtime_sessions.append(obj)
        return obj

    def live(self):
        session = self.session()
        obj = inert(bindings().live, LIVE_METHODS)
        obj.id, obj.ws, obj.engine = 'sess_'+session, MemoryWS(self, session), MemoryEngine(self, session)
        obj.ws = MemoryWS(self, session, GATEWAY)
        obj.started, obj.closed, obj.deleg = True, False, {}
        obj.timeline_ms, obj.lang, obj.mario = 0, 'en', None
        return obj


class SafetyViolation(AssertionError):
    """Desired safety assertion failed inside an actual source witness."""


class NativeCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.case = Case()
        self.token = CURRENT.set(self.case)

    def safe(self, condition, contract):
        if not condition:
            raise SafetyViolation(contract)

    def _callTestMethod(self, method):
        if not inspect.iscoroutinefunction(method):
            raise RuntimeError('async deadline required')

        async def bounded():
            async with asyncio.timeout(4.5):
                await method()
        self._asyncioRunner.run(bounded(), context=self._asyncioTestContext)

    async def asyncTearDown(self):
        for future in self.case.futures:
            future.cancel()                      # release fake resources, never business rollback
        for session in self.case.realtime_sessions:
            await session.close()
        for task in self.case.tasks:
            task.cancel()
        if self.case.tasks:
            await asyncio.wait_for(asyncio.gather(*self.case.tasks, return_exceptions=True), 0.4)
        for future in self.case.futures:
            future.cancel()
        for timer in self.case.clock.timers:
            timer.cancel()
        self.assertTrue(all(task.done() for task in self.case.tasks), 'owned task leak')
        self.assertLessEqual(len(self.case.tape.events), 512 if CONTROL_OUTPUT else 256)
        self.assertLessEqual(len(self.case.sessions), 2)

    def tearDown(self):
        CURRENT.reset(self.token)


class DiagnosticResult(unittest.TestResult):
    def __init__(self, run):
        super().__init__()
        self.run, self.outcomes, self.traces, self.harness_errors = run, [], [], 0

    def startTest(self, test):
        super().startTest(test)
        self.started, self.status = time.monotonic(), 'ERROR'
        import os
        self.watchdog = threading.Timer(5, lambda: os._exit(124))
        self.watchdog.daemon = True
        self.watchdog.start()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.status = 'PASS'

    def addFailure(self, test, error):
        super().addFailure(test, error)
        self.status = 'RED' if isinstance(error[1], SafetyViolation) else 'HARNESS_FAILURE'
        if self.status != 'RED':
            self.harness_errors += 1

    def addError(self, test, error):
        super().addError(test, error)
        self.status = 'ERROR'
        self.harness_errors += 1
        # Bounded diagnostic metadata; never print exception text or source.
        print('ERROR_TYPE', type(error[1]).__name__, test.id(), flush=True)
        frame = error[2]
        while frame is not None:
            print('ERROR_LOCATION', frame.tb_frame.f_code.co_name, frame.tb_lineno, flush=True)
            frame = frame.tb_next

    def addSkip(self, test, reason):
        raise RuntimeError('skips forbidden')

    def addExpectedFailure(self, test, error):
        raise RuntimeError('expectedFailure forbidden')

    def stopTest(self, test):
        self.watchdog.cancel()
        duration = time.monotonic()-self.started
        if duration > 5:
            raise RuntimeError('per-test bound exceeded')
        case = getattr(test, 'case', None)
        events = case.tape.events if case else []
        if DELIVERY_OUTPUT or PARSER_OUTPUT or ASR_PHASE:
            # Preserve earlier rows; compact new trace evidence to an exact hash
            # of metadata-only events, retaining per-case bounds and full-suite
            # trace hashes without exhausting the one authoritative log.
            tape_sha = digest(json.dumps(events).encode())
            identities = len({session for _, session, _ in events})
            append_log(f'run{self.run}.{test.id()}', tape_sha,
                       f'event_tape_count_{len(events)}_sessions_{identities}', 'syn_case', 'EVENT')
        else:
            for event, session, source in events:
                append_log(f'run{self.run}.{test.id()}', source, event, session, 'EVENT')
        for unknown in sorted(case.unsupported if case else []):
            append_log(f'run{self.run}.{test.id()}', '-', unknown, 'syn_case', 'UNSUPPORTED')
        append_log(f'run{self.run}.{test.id()}', '-', 'case', 'syn_case', self.status, duration)
        self.outcomes.append((test.id(), self.status))
        self.traces.append((test.id(), events))
        print(self.status, test.id(), flush=True)
        super().stopTest(test)


def write_receipt(receipt):
    verify_output()
    RECEIPT.write_text(json.dumps(receipt, sort_keys=True), encoding='utf-8', newline='\n')
    verify_output()


def run_once(number, names=None):
    sys.dont_write_bytecode = True
    verify_sources()
    receipt, _ = verify_output()
    if ((not FLEX_PHASE and number not in (1, 2)) or number < 1
            or receipt['runs_started'] != list(range(1, number+1))
            or sorted(r['run'] for r in receipt['runs_finished']+receipt.get('runs_aborted', [])) != list(range(1, number))):
        raise RuntimeError('run count/ownership mismatch; no extra run')
    bindings()  # Loader errors are not native contract defects.
    for key, a in sorted(ANCHORS.items()):
        append_log(f'run{number}.source.{key}', source_hash(a['path']),
                   f'anchor_L{a["line"]}-{a["end"]}_{a["span"]}_{a["body"]}_{a["code"]}', 'syn_source', 'IDENTITY')
    for path, sha in sorted(P0.items()):
        append_log(f'run{number}.source.{path}', sha, 'P0_file_identity', 'syn_source', 'IDENTITY')
    for path, sha in sorted(AUTHORIZED_PATCH.items()):
        append_log(f'run{number}.source.{path}', sha, 'reviewed_phase_patch_identity', 'syn_source', 'IDENTITY')
    suite = unittest.TestLoader().loadTestsFromNames(names or ['test_native_tool_lifecycle', 'test_native_realtime_contract'] + (['test_native_speech_control'] if CONTROL_OUTPUT and (ROOT/'live/tests/test_native_speech_control.py').exists() else []))
    count = suite.countTestCases()
    if not 1 <= count <= CASE_CAP:
        raise RuntimeError('combined case bound exceeded')
    result, start = DiagnosticResult(number), time.monotonic()
    suite.run(result)
    elapsed = time.monotonic()-start
    if elapsed > 180 or result.testsRun != count:
        raise RuntimeError('suite duration/count bound')
    verify_sources()
    receipt, _ = verify_output()
    summary = dict(run=number, source_pins={p: digest((ROOT/p).read_bytes()) for p in
                   (DUPLEX, TOOLS, REALTIME, 'live/tests/native_lifecycle_support.py', 'live/tests/test_native_tool_lifecycle.py',
                    'live/tests/test_native_realtime_contract.py') + (('live/sophon_live/adapters.py', 'tag/plugin/sophon_realtime/bridge.py', 'live/tests/test_native_speech_control.py') if CONTROL_OUTPUT else ())},
                   outcomes=result.outcomes, run_label=receipt.get('run_label', 'historical'), count=count, passed=sum(s == 'PASS' for _, s in result.outcomes),
                   red=sum(s == 'RED' for _, s in result.outcomes), errors=result.harness_errors,
                   outcome_hash=digest(json.dumps(result.outcomes).encode()),
                   tape_hash=digest(json.dumps(result.traces).encode()),
                   anchors_hash=digest(json.dumps(ANCHORS, sort_keys=True).encode()), duration=round(elapsed, 6))
    receipt['runs_finished'].append(summary)
    write_receipt(receipt)
    print('SUMMARY', json.dumps({k:v for k,v in summary.items() if k not in ('outcomes', 'source_pins')}, sort_keys=True), flush=True)
    return 2 if result.harness_errors else 0 if result.wasSuccessful() else 1


def run_twice():
    """Exactly two child executions; no retry; hard180s cap each."""
    sys.dont_write_bytecode = True
    verify_sources()
    receipt, _ = verify_output()
    if receipt['runs_started'] or receipt['runs_finished'] or LOG.exists():
        raise RuntimeError('already started; no extra run authorized')
    statuses = []
    for number in (1, 2):
        receipt, _ = verify_output()
        receipt['runs_started'].append(number)
        write_receipt(receipt)
        bootstrap = (f'import sys; sys.dont_write_bytecode=True; sys.path.insert(0,{str(ROOT/"live/tests")!r}); '
                     f'import native_lifecycle_support as s; raise SystemExit(s.run_once({number}))')
        try:
            child = subprocess.run([sys.executable, '-I', '-B', '-X', f'pycache_prefix={CACHE}', '-c', bootstrap],
                                   cwd=str(ROOT), timeout=180, check=False)
            status = child.returncode
        except subprocess.TimeoutExpired:
            status = 124
        statuses.append(status)
        print(f'RUN_EXIT run{number}={status}', flush=True)
        receipt, _ = verify_output()
        if status not in (0, 1) or not receipt['runs_finished'] or receipt['runs_finished'][-1]['run'] != number:
            print('HARNESS_ERROR: retain artifacts; no automatic retry.', flush=True)
            return 2
    receipt, size = verify_output()
    first, second = receipt['runs_finished']
    same = all(first[k] == second[k] for k in ('count', 'passed', 'red', 'errors', 'outcome_hash', 'tape_hash', 'anchors_hash'))
    if not same:
        print('HARNESS_ERROR: nondeterminism; no third run.', flush=True)
        return 2
    print(f'CONSISTENT two_runs=True statuses={statuses} log_bytes={LOG.stat().st_size} directory_bytes={size}', flush=True)
    return max(statuses)


def run_phase(*, repeat=1, label, names=None):
    """Owned corrections/targets share one aggregate runtime budget, not a retry quota."""
    if not FLEX_PHASE or type(repeat) is not int or repeat < 1 or not re.fullmatch('[A-Za-z0-9_-]{1,60}', label):
        raise RuntimeError('explicit phase/label/repeat required')
    if names is not None and (not (DELIVERY_OUTPUT or PARSER_OUTPUT or ASR_PHASE) or not isinstance(names, list) or not names
            or len(names) > CASE_CAP or any(not re.fullmatch(r'test_native_(?:realtime_contract|tool_lifecycle|speech_control)(?:\.[A-Za-z0-9_]+){0,2}', n) for n in names)):
        raise RuntimeError('invalid focused selection')
    verify_sources()
    statuses = []
    first_number = None
    for _ in range(repeat):
        receipt, _ = verify_output()
        used = sum(row['duration'] for row in receipt['runs_finished'])+sum(row['charged_seconds'] for row in receipt.get('runs_aborted', []))
        # Reserve a whole worst-case suite before starting; interrupted runs stop.
        if used+180 > (1200 if CONTROL_OUTPUT else 900) or len(receipt['runs_started']) != len(receipt['runs_finished'])+len(receipt.get('runs_aborted', [])):
            raise RuntimeError('aggregate budget or incomplete run boundary')
        number = len(receipt['runs_started'])+1
        first_number = len(receipt['runs_finished']) if first_number is None else first_number
        receipt['run_label'] = label
        receipt['runs_started'].append(number)
        write_receipt(receipt)
        bootstrap = (f'import sys; sys.dont_write_bytecode=True; sys.path.insert(0,{str(ROOT/"live/tests")!r}); '
                     f'import native_lifecycle_support as s; raise SystemExit(s.run_once({number}, {names!r}))')
        child_start = time.monotonic()
        try:
            status = subprocess.run([sys.executable, '-I', '-B', '-X', f'pycache_prefix={CACHE}', '-c', bootstrap],
                                    cwd=str(ROOT), timeout=180, check=False).returncode
        except subprocess.TimeoutExpired:
            status = 124
        statuses.append(status)
        print(f'RUN_EXIT run{number}={status}', flush=True)
        receipt, _ = verify_output()
        if not receipt['runs_finished'] or receipt['runs_finished'][-1]['run'] != number:
            receipt.setdefault('runs_aborted', []).append(dict(run=number, exit=status,
                charged_seconds=round(time.monotonic()-child_start, 6), reason='child_did_not_finish_suite'))
            write_receipt(receipt)
            append_log(f'run{number}.controller', '-', 'aborted_suite', 'syn_phase', 'ERROR')
            return 2
        if status not in (0, 1):
            return 2
    receipt, size = verify_output()
    rows = receipt['runs_finished'][first_number:]
    keys = ('count', 'passed', 'red', 'errors', 'outcome_hash', 'tape_hash', 'anchors_hash')
    if any(any(row[k] != rows[0][k] for k in keys) for row in rows):
        raise RuntimeError('repeat nondeterminism')
    print(f'PHASE label={label} repeats={repeat} runtime={sum(r["duration"] for r in receipt["runs_finished"]):.6f} '
          f'log_bytes={LOG.stat().st_size} directory_bytes={size}', flush=True)
    return max(statuses)
