"""Offline UTF-8/LF guards; no remote transport, browser or model is started."""
import ast
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / '.claude/tools/sophon-source-sync.py'
SAMPLE = '中文—→↔'
EXTENSIONS = ('py', 'sh', 'json', 'jsonl', 'yml', 'yaml', 'toml', 'md', 'html')
# This source-identity driver is retained evidence, not editable tooling scope.
EXCLUDED = {'live/tests/native_lifecycle_support.py'}


def tooling_paths():
    paths = set((ROOT / '.claude/tools').rglob('*.py'))
    for directory in ('live/tests', 'flash/tests', 'mac/tests', 'finetune/tools'):
        paths.update((ROOT / directory).glob('*.py'))
    for name in ('flash/benchmark_http.py', 'live/live_test.py',
                 'live/prepare_multiturn_audio.py', 'live/realtime_probe.py',
                 'live/replay.py', 'mac/convert.py'):
        paths.add(ROOT / name)
    paths.update((ROOT / 'live').glob('s1_browser*.py'))
    return sorted(p for p in paths if '__pycache__' not in p.parts
                  and p.relative_to(ROOT).as_posix() not in EXCLUDED)


def implicit_text_calls(source):
    """Bounded syntax guard for pathlib/builtin text I/O and subprocess streams.

    Not a type checker: application open() methods without a file-mode argument
    and tokenize.open() (Python source-cookie decoding) are not file text I/O.
    """
    missing = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
        keywords = {k.arg: k.value for k in node.keywords}
        encoding_position = None
        if name in ('read_text', 'write_text'):
            encoding_position = 0 if name == 'read_text' else 1
        elif name == 'open':
            if isinstance(func, ast.Name) or (isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name) and func.value.id in ('io', 'builtins')):
                mode_position, encoding_position = 1, 3
            elif isinstance(func, ast.Attribute):
                if isinstance(func.value, ast.Name) and func.value.id in ('tokenize', 'wave', 'av', 'Image'):
                    continue
                mode_position, encoding_position = 0, 2
                receiver_is_path = (isinstance(func.value, ast.Call)
                                    and isinstance(func.value.func, ast.Name)
                                    and func.value.func.id == 'Path')
                mode = keywords.get('mode', node.args[0] if node.args else None)
                if not receiver_is_path and not (isinstance(mode, ast.Constant)
                        and isinstance(mode.value, str) and mode.value
                        and set(mode.value) <= set('rwaxbt+') and mode.value[0] in 'rwax'):
                    continue
            else:
                continue
            mode = keywords.get('mode', node.args[mode_position]
                                if len(node.args) > mode_position else ast.Constant('r'))
            if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and 'b' in mode.value:
                continue
        elif (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
              and func.value.id == 'subprocess' and name in ('run', 'Popen', 'check_output', 'call', 'check_call')
              and any(isinstance(keywords.get(k), ast.Constant) and keywords[k].value is True
                      for k in ('text', 'universal_newlines'))):
            encoding_position = len(node.args)
        else:
            continue
        encoding = keywords.get('encoding', node.args[encoding_position]
                                if len(node.args) > encoding_position else None)
        if encoding is None or isinstance(encoding, ast.Constant) and encoding.value is None:
            missing.append(node.lineno)
    return sorted(missing)


class CrossPlatformHygieneTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('hygiene_source_sync', TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.tool
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(self.tool)
        directory = tempfile.TemporaryDirectory(prefix='sophon-hygiene-')
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)

    def legacy_child(self, source, *args):
        environment = dict(os.environ, PYTHONUTF8='0', PYTHONIOENCODING='ascii')
        result = subprocess.run([sys.executable, '-X', 'utf8=0', '-c', source, str(TOOL), *map(str, args)],
                                cwd=ROOT, env=environment, capture_output=True,
                                encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_guard_rejects_implicit_text_io_and_streams(self):
        source = ('path.read_text()\npath.write_text("x")\nopen("x")\n'
                  'path.open("w")\nPath("x").open()\n'
                  'subprocess.run([], text=True)\nsubprocess.Popen([], universal_newlines=True)\n'
                  'open("x", encoding=None)\n')
        self.assertEqual(implicit_text_calls(source), list(range(1, 9)))

    def test_guard_preserves_binary_source_cookie_and_application_apis(self):
        source = ('open("x", "rb")\npath.open("xb")\nwave.open("x")\n'
                  'factory.open(bindings)\nclient.open()\ntokenize.open(path)\n'
                  'open("x", "r", -1, "utf-8")\npath.read_text("utf-8")\n'
                  'path.write_text("x", encoding="utf-8")\n'
                  'path.open("r", encoding="utf-8")\n'
                  'subprocess.run([], text=True, encoding="utf-8")\n')
        self.assertEqual(implicit_text_calls(source), [])

    def test_tooling_has_no_implicit_text_encoding(self):
        failures = [(p.relative_to(ROOT).as_posix(), implicit_text_calls(p.read_text(encoding='utf-8')))
                    for p in tooling_paths()]
        self.assertEqual([(p, lines) for p, lines in failures if lines], [])

    def test_git_root_and_config_under_legacy_windows_defaults(self):
        local = self.base / SAMPLE / 'sophon-realtime'
        local.mkdir(parents=True)
        subprocess.run(['git', 'init', '-q', str(local)], check=True, capture_output=True, timeout=15)
        config = dict(ssh_alias='fixture', expected_host='fixture.invalid', expected_user='fixture',
                      remote_source_root='/fixture/' + SAMPLE + '/sophon-realtime',
                      mario_reference_root='/fixture/reference')
        session = self.base / (SAMPLE + '.json')
        session.write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')
        result = self.legacy_child(r'''
import importlib.util, io, json, locale, sys
from pathlib import Path
assert sys.flags.utf8_mode == 0
native_encoding = io.TextIOWrapper(io.BytesIO()).encoding
spec = importlib.util.spec_from_file_location('sync_fixture', sys.argv[1])
tool = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tool
spec.loader.exec_module(tool)
# Also force subprocess's decoder fallback to a Western Windows code page.
locale.getencoding = lambda: 'cp1252'
root = tool.repository_root(Path(sys.argv[2]))
config = tool.load_config(Path(sys.argv[3]), root)
print(json.dumps(dict(root=str(root), remote=config['remote_source_root'],
                     native_encoding=native_encoding, subprocess_default=locale.getencoding(),
                     utf8_mode=sys.flags.utf8_mode)))
''', local, session)
        self.assertEqual(Path(result['root']), local.resolve())
        self.assertEqual(result['remote'], config['remote_source_root'])
        self.assertEqual(result['utf8_mode'], 0)
        self.assertEqual(result['subprocess_default'], 'cp1252')
        self.assertTrue(result['native_encoding'])

    def test_standalone_tool_file_io_under_legacy_defaults(self):
        # Exercise actual file-open expressions without importing model/session
        # entry points. Replace only their fixture-specific paths.
        result = self.legacy_child(r'''
import ast, io, json, sys
from pathlib import Path
assert sys.flags.utf8_mode == 0
sample = '\u4e2d\u6587\u2014\u2192\u2194'
count = 0
for script in sys.argv[3:]:
    for node in ast.walk(ast.parse(Path(script).read_text(encoding='utf-8'))):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'open'):
            continue
        mode = next((k.value.value for k in node.keywords if k.arg == 'mode'),
                    node.args[1].value if len(node.args) > 1 else 'r')
        if 'b' in mode:
            continue
        path = Path(sys.argv[2]) / ('fixture-' + str(count) + '.json')
        if mode.startswith('r'):
            path.write_bytes(sample.encode('utf-8'))
        node.args[0] = ast.Constant(str(path))
        expression = ast.fix_missing_locations(ast.Expression(body=node))
        with eval(compile(expression, script, 'eval')) as stream:
            if mode.startswith('r'):
                assert stream.read() == sample
            else:
                stream.write(sample)
        assert path.read_bytes() == sample.encode('utf-8')
        count += 1
print(json.dumps(dict(calls=count, native_encoding=io.TextIOWrapper(io.BytesIO()).encoding)))
''', self.base, ROOT / 'live/live_test.py', ROOT / 'mac/convert.py')
        self.assertEqual(result['calls'], 10)

    def test_mocked_transport_decodes_utf8_not_legacy_code_page(self):
        result = self.legacy_child(r'''
import importlib.util, json, locale, subprocess, sys
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('sync_fixture', sys.argv[1])
tool = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tool
spec.loader.exec_module(tool)
assert sys.flags.utf8_mode == 0
locale.getencoding = lambda: 'cp1252'
actual_run = subprocess.run
sample = '\u4e2d\u6587\u2014\u2192\u2194'
config = dict(ssh_alias='fixture', expected_host='fixture.invalid', expected_user='fixture',
              expected_port=22, connect_timeout=10, command_timeout=20,
              remote_source_root='/fixture/' + sample + '/sophon-realtime',
              mario_reference_root='/fixture/reference')
expected = {'files': {sample + '/file.py': None}}
def local_ssh_fixture(argv, **kwargs):
    assert argv[0] == 'ssh'
    if '-G' in argv:
        output = b'hostname fixture.invalid\nuser fixture\nport 22\n'
    else:
        request = json.loads(kwargs['input'])
        assert request['root'] == config['remote_source_root']
        output = json.dumps(expected, ensure_ascii=False).encode('utf-8')
    command = [sys.executable, '-c', 'import os; os.write(1, bytes.fromhex(' + repr(output.hex()) + '))']
    return actual_run(command, **kwargs)
with patch.object(tool.subprocess, 'run', side_effect=local_ssh_fixture):
    response = tool.SSHTransport(config).call('inspect', {'entries': []})
assert response == expected
print(json.dumps(response))
''')
        self.assertEqual(result, {'files': {SAMPLE + '/file.py': None}})

    def test_remote_paths_remain_posix_and_invalid_paths_rejected(self):
        value = '/fixture/' + SAMPLE + '/sophon-realtime'
        remote = self.tool.canonical_posix(value, 'root')
        self.assertIsInstance(remote, PurePosixPath)
        self.assertEqual(str(remote / 'nested' / 'file.py'), value + '/nested/file.py')
        for invalid in ('C:' + chr(92) + 'fixture', '/fixture' + chr(92) + 'nested',
                        '/fixture/../other', '//fixture/share'):
            with self.subTest(path=invalid), self.assertRaises(self.tool.SyncError):
                self.tool.canonical_posix(invalid, 'root')

    def test_structured_transport_decoding_is_strict(self):
        config = dict(ssh_alias='fixture', expected_host='fixture.invalid', expected_user='fixture',
                      expected_port=22, connect_timeout=10, command_timeout=20,
                      remote_source_root='/fixture/sophon-realtime', mario_reference_root='/fixture/reference')
        resolved = subprocess.CompletedProcess([], 0, 'hostname fixture.invalid\nuser fixture\nport 22\n', '')
        with patch.object(self.tool.subprocess, 'run', return_value=resolved):
            transport = self.tool.SSHTransport(config)
        def invalid_bytes(argv, **kwargs):
            # Decode synchronously: Windows Popen otherwise raises in its reader
            # thread and returns stdout=None rather than propagating the error.
            self.assertEqual(kwargs['encoding'], 'utf-8')
            output = bytes([255]).decode(kwargs['encoding'], errors=kwargs.get('errors', 'strict'))
            return subprocess.CompletedProcess(argv, 0, output, '')

        with patch.object(self.tool.subprocess, 'run', side_effect=invalid_bytes):
            with self.assertRaises(UnicodeDecodeError):
                transport.call('inspect', {'entries': []})
        with patch.object(self.tool.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '{', '')):
            with self.assertRaisesRegex(self.tool.SyncError, 'invalid output'):
                transport.call('inspect', {'entries': []})

    def test_invalid_utf8_cli_preserves_outputs_and_source(self):
        local = self.base / 'sophon-realtime'
        local.mkdir()
        subprocess.run(['git', 'init', '-q', str(local)], check=True, capture_output=True, timeout=15)
        source = local / 'app.py'
        original = ('# ' + SAMPLE).encode('utf-8')
        source.write_bytes(original)
        config = self.base / 'session.json'
        config.write_text(json.dumps(dict(ssh_alias='fixture', expected_host='fixture.invalid',
            expected_user='fixture', remote_source_root='/fixture/sophon-realtime',
            mario_reference_root='/fixture/reference')), encoding='utf-8')
        manifest = self.base / 'manifest.json'
        actual_run = subprocess.run

        def local_transport(argv, **kwargs):
            if argv[0] != 'ssh':
                self.assertEqual(argv[0], 'git')
                return actual_run(argv, **kwargs)
            if '-G' in argv:
                return subprocess.CompletedProcess(argv, 0,
                    chr(10).join(('hostname fixture.invalid', 'user fixture', 'port 22', '')), '')
            bytes([255]).decode(kwargs['encoding'], errors=kwargs.get('errors', 'strict'))
            self.fail('invalid UTF-8 was silently accepted')

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(self.tool.subprocess, 'run', side_effect=local_transport):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = self.tool.main(['preview', '--root', str(local), '--config', str(config),
                                       '--manifest', str(manifest), '--include', 'app.py'])
        self.assertEqual(code, 2)
        self.assertEqual(stdout.getvalue(), '')
        self.assertTrue(stderr.getvalue().startswith('source-sync: '))
        self.assertFalse(manifest.exists())
        self.assertEqual(source.read_bytes(), original)

    def test_git_attributes_enforce_lf(self):
        paths = ['hygiene-probe.' + extension for extension in EXTENSIONS]
        output = subprocess.check_output(['git', 'check-attr', '-z', 'text', 'eol', '--', *paths],
                                         cwd=ROOT, encoding='utf-8', timeout=15).split('\0')[:-1]
        observed = {(output[i], output[i + 1]): output[i + 2] for i in range(0, len(output), 3)}
        for path in paths:
            self.assertEqual(observed[(path, 'text')], 'set')
            self.assertEqual(observed[(path, 'eol')], 'lf')


if __name__ == '__main__':
    unittest.main()
