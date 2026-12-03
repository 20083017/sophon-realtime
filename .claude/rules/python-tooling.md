# Python Tooling Rules

Applies to Python diagnostic tools, parsers, metrics collectors, report
generators, maintenance scripts, and Claude helper tools.

## Defaults

- Use Python 3 and `#!/usr/bin/env python3` for executable scripts.
- For Windows tooling, reuse the installed control/development Python recorded in
  `.claude/workflows/sophon-serving-profiles.md` after verifying its registration
  and executable. Check required packages separately; do not infer that Python
  itself is absent or install another interpreter because an import is missing.
- Windows Python is suitable for control-plane helpers, source-sync/SSH drivers,
  standard-library diagnostics and compatible preliminary checks. Required
  selected-profile product regressions use the server/interpreter contract in
  the profile map, not whichever Python happens to be on the local PATH.
- Keep `windows-control` (installed3.14) distinct from installed `windows-test`
  (3.12.16), current `linux-test` (venv3.12.16 verified; dependencies unverified),
  and historical `ubuntu-test` evidence, as defined in the profile map.
  Preserve3.14 and existing control tools; labels do not install/select runtimes.
  Use explicit executables and label verification evidence with its actual role,
  OS and Python version rather than relying on plain PATH `python`.
- Runtime-facing helpers resolve the selected `sophon-deployment` URLs from
  the private deployment-session record in the profile map, not old commands or
  test-host assumptions. Keep protocol choice, selected-development connection-local TLS policy
  and historical session allowances separate. No repeated CA confirmation for
  approved nonsensitive/credential-free development requests; no global/SSH/
  production/other-endpoint bypass or automatic model-attempt renewal.
- Prefer the standard library for small repository tools.
- Use `argparse` for command-line interfaces.
- Keep tool behavior explicit: input paths, output paths, timeout values, and device targets should be arguments or environment variables.
- Return clear exit codes and concise error messages.
- Avoid hardcoded local machine paths and device identifiers.

## Safety

- Use `subprocess.run([...], check=...)` with argument lists, not shell strings, unless shell behavior is explicitly required.
- Add timeouts for subprocesses, SSH-driven commands, and long-running collectors.
- Keep generated logs and reports in predictable output directories.
- Do not let Python tooling silently change product runtime behavior.

## Validation

- Run `python3 -m py_compile <script>` for every changed Python file.
- Run focused unit tests when present.
- Run a safe smoke test with `--help`, sample input, or dry-run mode when available.
- Device-facing Python tools require the same validation and log-compaction discipline as shell device scripts.

## Wire-Protocol Delimiters and Unicode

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
