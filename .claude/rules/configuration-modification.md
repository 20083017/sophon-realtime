# Configuration and resource changes

Inherit `.claude/workflows/sophon-workflow.md` and select the affected profile. Resolve the requested file and references relative to the actual loader's root. Keep source templates, transferred disk files, environment overrides and the running process's loaded configuration distinct.

For the selected Sophon runtime endpoint, use the user-local deployment-session
binding referenced by `.claude/workflows/sophon-serving-profiles.md`. Keep it
separate from development/test SSH/interpreter bindings; never copy current
connection values into repository rules/templates or infer deployment ownership,
activation, TLS exceptions or renewed session authority from a URL selection.

The selected development TLS policy permits connection-local certificate bypass
for nonsensitive, credential-free requests without repeated CA confirmation.
Keep unverified identity visible and other endpoints/production/SSH/private-data
contexts strict; do not change global trust or infer unlimited model sessions.

Inspect schema, defaults, load order, path handling and activation behavior before editing. Change only requested keys/records; preserve comments/encoding/order where relevant and do not normalize whole files. Confirm dependent values and preserve unrelated resources. Strict JSON does not allow comments.

Use focused parser/consumer checks. A disk edit or source upload is not runtime activation; do not restart services or make model requests unless the task authorizes them. Keep machine-specific connection settings outside the checkout. Record changed behavior, affected consumers, actual checks and any activation uncertainty. Use the canonical correction boundaries rather than adding a separate approval process.
