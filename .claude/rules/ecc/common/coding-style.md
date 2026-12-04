# Coding Style

Follow the conventions of the module being changed and the execution scope in `.claude/workflows/sophon-workflow.md`.

## Names and functions

Use the names callers use for the same concepts. Include units when quantities can be confused, such as `timeout_s` and `duration_ms`. Keep fixed protocol values close to their consumer and operator-adjustable values in the existing configuration.

Give each function a responsibility a caller can describe. Extract a helper when it gives a distinct operation a useful name or lets callers share the same behavior. Keep related code together. Use comments to explain constraints a reader could miss, such as why two events must be emitted in order.

## State and side effects

Give each mutable value an owner. Update it there. If callers need a snapshot that survives later mutations, return a value with that lifetime. Make externally visible effects, including file writes and emitted events, apparent from the call site.

When an operation must reject an invalid input without side effects, finish validation before the first write or state change. When callers can retry after a partial failure, define what they can observe and which effects can safely repeat.

## Inputs and errors

Validate external input at the boundary that understands its contract. Reuse its parser and check the fields, ranges or units the consumer relies on. Preserve the documented meanings of missing, empty and zero values.

Handle a failure where the code can recover or translate it into the error the caller expects. Let other failures reach the existing error handler. Give the reporting layer ownership of diagnostics so a single failure produces one useful report. For a CLI with machine-readable stdout, write diagnostics to stderr. Keep private input and raw payload-bearing errors out of logs and public messages.

## Checking a change

Test the result through the interface its consumer uses. If a change affects rejection or cleanup, assert the resulting error and observable state, including any output that must stay untouched. Use the existing [testing rules](testing.md) to choose the smallest relevant check.
