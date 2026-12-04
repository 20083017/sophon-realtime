---
name: python-tooling
description: Use when changing or reviewing standalone Python diagnostics, benchmark or report parsers, metrics collectors, maintenance CLIs and repository automation.
---

# Python Tooling Skill

Use `sophon-python-tooling` for standalone diagnostic, benchmark and maintenance tools. For a parser shared with a product caller, check the product contract with `python-development` too. Follow the [tooling rules](../../rules/python-tooling.md) and select the executable from the [serving profiles](../../workflows/sophon-serving-profiles.md).

## Checklist

1. Identify who consumes the result. Preserve the existing arguments, exit codes and output format. When stdout carries data, send concise, redacted diagnostics to stderr.
2. Keep parsing or calculation callable with fixture inputs. Keep file writes, subprocesses and network calls at their existing I/O boundary. Give subprocesses argument lists and bounded timeouts.
3. Compile with the selected executable. For a Windows-only control helper, use `py -3.14 -m py_compile <script>`. Exercise the changed output or failure through its real entry point.

Report the changed behavior, a sample invocation, the validation command and result, and any device behavior still unverified.

## Benchmark manifest example

`BenchmarkTests.test_manifest` exercises `load_inputs` with temporary WAV and JSON files. It checks input order, duration and rejection when a language has no prompt. The test fixture starts a loopback HTTP listener. Run the command from the repository root with `aiohttp`, `numpy` and `soundfile` available in the Flash venv. [Benchmark](../../../flash/benchmark_http.py) · [Test](../../../flash/tests/test_benchmark_http.py)

```bash
flash/.venv/bin/python -m unittest discover -s flash/tests -p test_benchmark_http.py -k test_manifest
```

