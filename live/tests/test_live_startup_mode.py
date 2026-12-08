"""Offline launcher contract checks using only copied scripts and shell shims."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


LAUNCHER = Path(__file__).resolve().parents[1] / "start_live.sh"
BASH = shutil.which("bash")


@unittest.skipUnless(BASH, "Bash is required for launcher mock checks")
class LiveStartupModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="live-startup-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.live = self.root / "copied checkout" / "live"
        self.live.mkdir(parents=True)
        shutil.copyfile(LAUNCHER, self.live / "start_live.sh")
        self.python = self.live.parent / "tag" / ".venv" / "bin" / "python"
        self.python.parent.mkdir(parents=True)
        self.python.write_text("#!/usr/bin/env bash\nexit 99\n", encoding="utf-8")
        self.python.chmod(0o755)
        self.shims = self.root / "shims"
        self.shims.mkdir()
        self.events = self.root / "effects"
        self.args = self.root / "gateway-args"
        self._script(self.live / "stop_live.sh", 'printf "stop\n" >> "$TEST_EFFECTS"\n')
        self._script(self.shims / "mkdir", 'printf "mkdir\n" >> "$TEST_EFFECTS"\nexec /usr/bin/mkdir "$@"\n')
        self._script(self.shims / "curl", 'printf "curl\n" >> "$TEST_EFFECTS"\nexit "${TEST_CURL_STATUS:-0}"\n')
        # This replaces setsid itself: neither nohup nor the Python stub runs.
        self._script(self.shims / "setsid", '''printf 'spawn\n' >> "$TEST_EFFECTS"
printf '%s\n' "$@" > "$TEST_ARGS"
printf '%s\n' "$CUDA_VISIBLE_DEVICES" > "$TEST_GPU"
printf 'Sophon Live gateway on\n'
''')
        # Wait only for this invocation's short-lived shim, not a real listener.
        self._script(self.shims / "grep", '''for ((attempt=0; attempt<100; attempt++)); do
  if /usr/bin/grep "$@"; then exit 0; fi
  /usr/bin/sleep 0.01
done
exit 1
''')
        self.env = os.environ.copy()
        self.env.pop("SOPHON_LIVE_MODE", None)
        self.env.update({
            "PATH": str(self.shims) + os.pathsep + self.env["PATH"],
            "BUILD": "tag", "PORT": "8000", "LIVE_PORT": "8780", "GPU": "0",
            "TEST_EFFECTS": self.events.as_posix(),
            "TEST_ARGS": self.args.as_posix(),
            "TEST_GPU": (self.root / "gpu").as_posix(),
        })

    @staticmethod
    def _script(path: Path, body: str) -> None:
        path.write_text("#!/usr/bin/env bash\nset -eu\n" + body, encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def _run(self, mode: str | None) -> subprocess.CompletedProcess[str]:
        env = self.env.copy()
        if mode is not None:
            env["SOPHON_LIVE_MODE"] = mode
        return subprocess.run(
            [BASH, (self.live / "start_live.sh").as_posix()],
            cwd=self.root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def test_default_debug_and_release_propagate_twice(self) -> None:
        for mode in (None, "debug", "release"):
            for repeat in range(2):
                with self.subTest(mode=mode, repeat=repeat):
                    previous = self.events.read_text(encoding="utf-8").splitlines() if self.events.exists() else []
                    had_pid = (self.live / "logs" / "live_8780.pid").exists()
                    result = self._run(mode)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(result.stderr, "")
                    self.assertIn("READY  GPT-Live:", result.stdout)
                    args = self.args.read_text(encoding="utf-8").splitlines()
                    self.assertEqual(args[0], "nohup")
                    self.assertTrue(args[1].endswith("/tag/.venv/bin/python"))
                    self.assertEqual(args[2:], [
                        "-m", "sophon_live.gateway", "--mode", mode or "debug",
                        "--port", "8780", "--engine", "ws://127.0.0.1:8000/v1/realtime",
                        "--bridge", "http://127.0.0.1:8700",
                    ])
                    effects = self.events.read_text(encoding="utf-8").splitlines()[len(previous):]
                    self.assertEqual(effects, ["mkdir", "curl"] + (["stop"] if had_pid else []) + ["spawn"])
                    self.assertEqual((self.root / "gpu").read_text(encoding="utf-8"), "0\n")
                    self.assertEqual((self.live / "logs" / "live_8780.log").read_text(encoding="utf-8"), "Sophon Live gateway on\n")
                    self.assertTrue((self.live / "logs" / "live_8780.pid").read_text(encoding="utf-8").strip().isdigit())

    def test_invalid_modes_reject_before_any_effect(self) -> None:
        for existing_logs in (False, True):
            if existing_logs:
                logs = self.live / "logs"
                logs.mkdir()
                (logs / "live_8780.log").write_bytes(b"preserve existing log\n")
                (logs / "live_8780.pid").write_bytes(b"42\n")
            for mode in ("", "DEBUG", "demo", "debug release", "--mode=debug", "debug\nrelease"):
                with self.subTest(mode=mode, existing_logs=existing_logs):
                    before = {p.relative_to(self.live): p.read_bytes() for p in self.live.rglob("*") if p.is_file()}
                    result = self._run(mode)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(result.stderr, "SOPHON_LIVE_MODE must be debug or release\n")
                    self.assertFalse(self.events.exists())
                    self.assertFalse(self.args.exists())
                    self.assertEqual({p.relative_to(self.live): p.read_bytes() for p in self.live.rglob("*") if p.is_file()}, before)
                    self.assertEqual((self.live / "logs").exists(), existing_logs)

    def test_missing_python_keeps_legacy_failure(self) -> None:
        self.python.unlink()
        result = self._run("debug")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no Python environment", result.stdout)
        self.assertEqual(self.events.read_text(encoding="utf-8").splitlines(), ["mkdir"])
        self.assertFalse(self.args.exists())

    def test_unhealthy_engine_keeps_legacy_failure(self) -> None:
        self.env["TEST_CURL_STATUS"] = "22"
        result = self._run("release")
        self.assertEqual(result.returncode, 1)
        self.assertIn("engine not running", result.stdout)
        self.assertEqual(self.events.read_text(encoding="utf-8").splitlines(), ["mkdir", "curl"])
        self.assertFalse(self.args.exists())


if __name__ == "__main__":
    unittest.main()
