# Python Tooling Rules

Use this rule for diagnostic tools, benchmark and report parsers, metrics collectors, maintenance scripts and repository helpers. A parser that also defines product behavior follows the [Python product rules](python-development.md) for that contract.

## Defaults

- Use Python 3 and `#!/usr/bin/env python3` for executable scripts.
- Select the tool's actual interpreter from the [serving profiles](../workflows/sophon-serving-profiles.md). Reuse the registered `py -3.14` (`windows-control`) for Windows control tools. For local Tag/Live product checks use the configured `windows-test` venv. Required Tag/Live server regressions use the bound `linux-test` executable. The profile records historical `ubuntu-test` results separately.
- Verify the executable and its required imports separately. Report the actual role, OS and Python version. A missing package alone is insufficient reason to install another interpreter.
- Runtime-facing helpers resolve the selected `sophon-deployment` URLs from
  the private deployment-session record in the profile map, not old commands or
  test-host assumptions. Keep protocol choice, selected-development connection-local TLS policy
  and historical session allowances separate. No repeated CA confirmation for
  approved nonsensitive/credential-free development requests; no global/SSH/
  production/other-endpoint bypass or automatic model-attempt renewal.
- Prefer the standard library for small repository tools.
- Use `argparse` for command-line options. Preserve existing flag names, defaults and exit codes. Make input and output paths, timeouts and device selection explicit.
- Keep parsing and calculation callable without starting the CLI or its external processes. Let the CLI translate expected errors into concise diagnostics and the documented exit status. If another process consumes stdout, reserve it for the promised data and write diagnostics to stderr.
- Avoid hardcoded local machine paths and device identifiers.

## Safety

- Use `subprocess.run([...], check=...)` with argument lists, not shell strings, unless shell behavior is explicitly required.
- Add timeouts for subprocesses, SSH-driven commands, and long-running collectors.
- Keep generated logs and reports in predictable output directories.
- Do not let Python tooling silently change product runtime behavior.

## Validation

- Run `-m py_compile` for each changed Python file with the selected executable. For a Windows-only control helper, use `py -3.14 -m py_compile <script>`. Use the same interpreter for its focused tests.
- Exercise the real parser or calculation with representative input and the failure case the change affects. For machine-readable CLI output, parse stdout as a consumer would. For rejected input, assert the documented exit status and what the CLI writes to each stream.
- Use sample input, a dry run or `--help` as a smoke check after confirming its imports and startup are safe.
- Device-facing Python tools require the same validation and log-compaction discipline as shell device scripts.

## Wire-Protocol Delimiters and Unicode

Apply these checks to tooling that reads or writes a wire format with specified delimiter bytes.

- Define structural punctuation by role, codepoint, and encoded bytes instead of
  glyph appearance. For an ASCII/UTF-8 contract, `;` is U+003B/`3B`, `:` is
  U+003A/`3A`, and `=` is U+003D/`3D`; fullwidth `；` is U+FF1B/`EF BC 9B`
  and fullwidth `：` is U+FF1A/`EF BC 9A`.
- Keep protocol-specific constants separate. Do not reuse legacy fullwidth
  delimiters for an ASCII protocol or infer a protocol from punctuation found
  in payload content.
- Do not use `unicodedata.normalize(..., "NFKC")`, transliteration, or implicit
  punctuation substitution at a wire boundary unless a versioned protocol
  explicitly requires it. Such normalization changes fullwidth punctuation
  into different structural bytes.
- Distinguish structural fields from natural-language payload text and validate
  delimiters only at the documented boundary.
- Parser and serializer tests must assert both codepoints and encoded bytes,
  include visually similar negative cases, and verify that mixed assignment
  styles are rejected rather than normalized.
