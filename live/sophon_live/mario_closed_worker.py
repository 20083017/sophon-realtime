"""Private bounded IPC worker. Import is inert; reference execution needs --worker.

Not a security sandbox for arbitrary Python. Only reviewed, hash-pinned source is
executed. Reference globals belong exclusively to this fresh process. No manager,
observer, app, persistence, skill, TTS or compression API is used.
"""
from contextlib import redirect_stdout, redirect_stderr
import ast
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import stat
import sys
import time

IPC_SCHEMA = 'sophon.mario-closed.ipc.v1'
IPC_BYTES = 1024 * 1024
ACTUAL_PINS = {
    'state/__init__.py': '32d21bf1d0b69719e060e04b34de8b01157ecb9b02b1b61302d55866f61df6e5',
    'scripts/__init__.py': 'd7b4302c04a55177e569caf634cad6aa86efef2e9220e13b8295a20569d38160',
    'state/session_state.py': 'b52fb563e95b6ef400c62210aa105ebe8314b3704c66286543c87b3145bfcf83',
    'scripts/loader.py': '6591e672e10d59e48ffca433a08a0da733d475803f4950be4e11cc371b3d1d0b',
    'prompts.py': '9631aafa1806a6298ddcf2396dce04365d2ba65c538d9ae3a97941eb914b372c',
}


class ClosedError(ValueError):
    """Payload-free public boundary error; never include caught exception text."""


def strict_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError()
            result[key] = value
        return result

    def constant(_):
        raise ValueError()

    failed = False
    try:
        value = json.loads(data, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        failed = True
    if failed:
        raise ClosedError('Invalid JSON document.')
    return value


def text(value, limit=16384, *, blank=False):
    if not isinstance(value, str) or (not blank and not value.strip()):
        raise ClosedError('Invalid text field.')
    failed = False
    try:
        size = len(value.encode('utf-8'))
    except UnicodeError:
        failed = True
        size = 0
    if failed or size > limit or '\x00' in value:
        raise ClosedError('Invalid text field.')
    return value


def identifier(value):
    text(value, 128)
    if not value.isascii() or not all(c.isalnum() or c in '_-.' for c in value):
        raise ClosedError('Invalid scoped identity.')
    return value


def number(value, minimum, maximum, *, integer=False):
    if type(value) not in ((int,) if integer else (int, float)):
        raise ClosedError('Invalid numeric field.')
    if not minimum <= value <= maximum or not math.isfinite(value):
        raise ClosedError('Numeric field outside bound.')
    return value


def safe_path(value, kind):
    text(value, 4096)
    p = Path(value)
    if any(ord(c) < 32 for c in value):
        raise ClosedError('Invalid path characters.')
    if not p.is_absolute() or '..' in p.parts:
        raise ClosedError('Absolute regular path required.')
    for part in (p, *p.parents):
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ClosedError('Linked paths are not allowed.')
    p = p.resolve(strict=True)
    mode = p.stat().st_mode
    if not (stat.S_ISDIR(mode) if kind == 'dir' else stat.S_ISREG(mode)):
        raise ClosedError('Wrong path kind.')
    return p


def read_pinned_document(path):
    p = safe_path(str(path), 'file')
    with p.open('rb') as source:
        data = source.read(IPC_BYTES + 1)
    if len(data) > IPC_BYTES:
        raise ClosedError('Document exceeds IPC bound.')
    value = strict_json(data)
    if not isinstance(value, dict):
        raise ClosedError('Object document required.')
    return value, hashlib.sha256(data).hexdigest()


def read_document(path):
    return read_pinned_document(path)[0]


def pinned_sources(root, pins):
    if set(pins) != set(ACTUAL_PINS):
        raise ClosedError('Exact source pin set required.')
    root = safe_path(root, 'dir')
    data = {}
    for relative, digest in pins.items():
        p = safe_path(str(root / 'src' / relative), 'file')
        if not p.is_relative_to(root):
            raise ClosedError('Reference path escape.')
        with p.open('rb') as source:
            content = source.read(131073)
        if len(content) > 131072 or hashlib.sha256(content).hexdigest() != digest:
            raise ClosedError('Reference source pin mismatch.')
        data[relative] = (str(p), content)
    for package in ('state', 'scripts'):
        filename, content = data[f'{package}/__init__.py']
        invalid = False
        try:
            invalid = bool(ast.parse(content, filename=filename).body)
        except (SyntaxError, ValueError):
            invalid = True
        # The retained packages contain comments, but no executable statements.
        # Keep exact hash verification and reject effects before loading any module.
        if invalid:
            raise ClosedError('Expected inert reference package.')
    return data


def load_reference(sources):
    # Execute the exact verified bytes, not a second path read or sys.path search.
    # Empty package paths prevent unpinned reference siblings being discovered.
    modules = {}
    for name, relative, package in [
        ('state', 'state/__init__.py', True),
        ('scripts', 'scripts/__init__.py', True),
        ('state.session_state', 'state/session_state.py', False),
        ('scripts.loader', 'scripts/loader.py', False),
        ('prompts', 'prompts.py', False),
    ]:
        filename, content = sources[relative]
        spec = importlib.util.spec_from_loader(name, loader=None, is_package=package)
        module = importlib.util.module_from_spec(spec)
        module.__file__ = filename
        if package:
            module.__path__ = []
        sys.modules[name] = module
        exec(compile(content, filename, 'exec'), module.__dict__)
        modules[name] = module
    return modules


class Worker:
    def __init__(self):
        self.state = None
        self.revision = 0
        self.prepared = None
        self.receipts = {}

    def handle(self, request):
        if request.get('schema') != IPC_SCHEMA:
            raise ClosedError('Invalid worker schema.')
        command = request.get('command')
        fields = {'schema', 'command'}
        if command == 'open':
            fields |= {'reference_root', 'pins', 'scripts', 'template', 'session_id',
                       'initial_script', 'transitions'}
        elif command in ('prepare', 'apply'):
            fields |= {'operation', 'fingerprint'}
            if command == 'apply':
                fields.add('target')
            fingerprint = hashlib.sha256(json.dumps(request['operation'], sort_keys=True,
                ensure_ascii=True, allow_nan=False).encode()).hexdigest()
            if request['fingerprint'] != fingerprint:
                raise ClosedError('Worker operation fingerprint mismatch.')
        if set(request) != fields:
            raise ClosedError('Invalid worker command fields.')
        if command == 'open' and self.state is None:
            sources = pinned_sources(request['reference_root'], request['pins'])
            fixture_dir = Path.cwd() / 'fixtures'
            fixture_dir.mkdir()  # fresh task-owned cwd only
            for name, content in request['scripts'].items():
                identifier(name)
                if not name.startswith('Script'):
                    raise ClosedError('Fixture name unsupported by reference loader.')
                (fixture_dir / (name + '.md')).write_text(content, encoding='utf-8')
            modules = load_reference(sources)
            loader = modules['scripts.loader'].ScriptLoader(script_dir=str(fixture_dir))
            loader.load_all()
            if set(loader.get_all_scripts()) != set(request['scripts']):
                raise ClosedError('Reference fixture load mismatch.')
            self.prompts = modules['prompts']
            self.prompts.script_loader = loader
            self.prompts._mario_template_cache = request['template']
            self.state = modules['state.session_state'].SessionState(
                session_id=request['session_id'], uid=request['session_id'],
                current_script=request['initial_script'])
            self.session_id = request['session_id']
            self.transitions = request['transitions']
            return dict(current_script=self.state.current_script, revision=0)
        if self.state is None:
            raise ClosedError('Worker not open.')
        if command == 'prepare':
            job = request['operation']
            self.check(job)
            prompt = self.prompts.build_mario_prompt(self.state, job['original_input'])
            text(prompt, IPC_BYTES // 2)
            self.prepared = request['fingerprint']
            return dict(prompt=prompt, current_script=self.state.current_script, revision=self.revision)
        if command == 'apply':
            fingerprint = request['fingerprint']
            if fingerprint in self.receipts:
                return self.receipts[fingerprint]
            job = request['operation']
            self.check(job)
            if self.prepared != fingerprint:
                raise ClosedError('Unprepared operation.')
            target = request['target']
            # This is closed authorization, not business intent/planning.
            if target is not None:
                if target not in self.transitions[self.state.current_script]:
                    raise ClosedError('Closed transition denied.')
                self.state.jump_to_script(target)
                if self.state.current_script != target:
                    raise ClosedError('Reference jump mismatch.')
                self.revision += 1
            result = dict(current_script=self.state.current_script, revision=self.revision)
            self.receipts[fingerprint] = result
            self.prepared = None
            return result
        raise ClosedError('Unsupported worker command.')

    def check(self, job):
        if (job['session_id'] != self.session_id or job['expected_revision'] != self.revision
                or time.monotonic() >= job['deadline']):
            raise ClosedError('Worker fence rejected operation.')


def main():
    if sys.argv[1:] != ['--worker']:
        return 2
    worker = Worker()
    output = sys.stdout
    # stdout is exclusively bounded IPC. Reference diagnostics are discarded,
    # never copied to an error packet or to the caller's metadata logs.
    with open(__import__('os').devnull, 'w') as sink:
        while True:
            raw = sys.stdin.buffer.readline(IPC_BYTES + 1)
            if not raw:
                return 0
            if len(raw) > IPC_BYTES or not raw.endswith(b'\n'):
                return 2
            ok = True
            try:
                with redirect_stdout(sink), redirect_stderr(sink):
                    result = worker.handle(strict_json(raw))
            except Exception:
                ok = False
            packet = dict(schema=IPC_SCHEMA, ok=ok)
            if ok:
                packet['result'] = result
            else:
                packet['error'] = 'worker_rejected'
            encoded = json.dumps(packet, ensure_ascii=True, allow_nan=False)
            if len(encoded.encode()) + 1 > IPC_BYTES:
                return 2
            output.write(encoded + '\n')
            output.flush()
            if not ok:
                return 2  # never reuse a potentially partially changed worker


if __name__ == '__main__':
    raise SystemExit(main())
