---
name: isolated-gpu-model-deploy
description: Preflight and verify an authorized isolated single-GPU Sophon deployment, with explicit diagnostic or persistent lifecycle and protected-service isolation.
disable-model-invocation: true
---

# Isolated Single-GPU Model Deployment & Verification

Inherit [AGENTS.md](../../../AGENTS.md), the [workflow](../../workflows/sophon-workflow.md), [profiles](../../workflows/sophon-serving-profiles.md), [server session](../sophon-server-session/SKILL.md), [source sync](../sophon-source-sync/SKILL.md) and [observability rules](../../rules/observability.md). This checklist grants **no download, launch, live-test or stop authority**. Reuse actual approval/records; no additional approval lifecycle. Documentation use has no runtime effects.

## 1. Isolation contract

- **Never touch, probe, restart or modify** resident Tag 1.5.0, gateways 8780/8781, CUDA MPS, protected venvs or shared weights. Never use `tag/start.sh`, `tag/stop.sh`, broad `pkill`, global inventory or wrappers that can stop unrelated services.
- Privately pin **physical GPU index + PCI bus ID + UUID**, dedicated loopback ports and ownership. Reference ports: Native 9101, Bridge 9801, Test Gateway 8782. Recheck immediately before launch; busy/unknown ownership means STOP, not port clearing. Bind `CUDA_VISIBLE_DEVICES` to the verified UUID; stages use logical device `0`.
- New venvs/models/configs/caches/helpers/logs/audio/receipts stay under `/projectb/lq/`, separated by task/run/launch with resolved-path/link checks. Existing shared weights are a **read-only reuse exception**, not a copy/write destination. Historical evidence is immutable.
- Resolve exact interpreters, connections and URLs from private bindings; don't embed live UUIDs/PIDs/host/key/venv values in reusable rules. Linux-server loopback is not Windows localhost. No public forwarding or trust changes by default.

Authorized target-only check; compare the complete tuple with the private handoff:

```bash
nvidia-smi -i "$GPU_INDEX" --query-gpu=index,pci.bus_id,uuid,memory.total,memory.used,memory.free --format=csv,noheader,nounits
nvidia-smi -i "$GPU_UUID" --query-compute-apps=pid,used_gpu_memory --format=csv,noheader,nounits
```

A historical idle snapshot is not a reservation. Do not probe other GPUs/services to explain a conflict.

## 2. Phase 0 — mandatory before download or launch

- [ ] Read the selected variant's package/install/constraint/config files. Verify the exact executable/version and required imports **separately**; missing imports do not imply a wrong Python. Do not assume Tag 1.6.2 commands apply to another version/architecture.
- [ ] Inspect checkpoint index, complete shard list, quantization config and **safetensors headers**, without loading tensor payloads. Use local files or authorized small metadata/header-range reads, not a full download disguised as inspection. Aggregate actual tensor bytes by dtype from `data_offsets`; distinguish FP8/BF16 exceptions, auxiliary assets and download size.
- [ ] Budget **weights + speech stages + concurrent KV + activations/graphs/compiler overhead + TensorRT build transients + headroom** against usable VRAM. Approximately **16 GiB builder/transient reserve is a conservative planning assumption to verify**, not a measured requirement or universal workspace setting. Idle fit is insufficient.
- [ ] Recompute KV from layers/KV heads/head size/dtype. The observed 32B model used approximately **2 GiB at 8K / 4 GiB at 16K per BF16 sequence**. Fixed memory-utilization pools mean context changes need not change allocation by that amount. Internal `max_num_seqs=4` is not four user sessions.
- [ ] Verify disk/temp/cache capacity, Python/framework/CUDA/TensorRT compatibility and an authorized dependency route. Don't mutate a resident environment or infer ABI failure solely from package-name/metadata differences. Downloads/installs need actual authority.
- [ ] Reconcile/hash-verify VAD, bundled warmup and live WAV/manifest fixtures **before GPU launch**. Use existing source-sync preview/reconcile/upload/verify. Always exclude root `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md`, `doc/`, `book/`, plus private/env/model/generated content. No whole-directory transfer bypass; upload is not activation.

**Decision:** unresolved precision/fit/dependencies/fixtures => stop affected preparation; don't download a larger checkpoint, guess quantization, or silently use another GPU.

### Verified GPU 3 reference — correct units

Historical Tag 1.6.2, reported RTX PRO 5000 Blackwell; **not current availability**:

| Observation | Verified reference |
| --- | --- |
| GPU total | 73,415 MiB ≈ 71.69 GiB |
| Thinker tensor payload | 35,923,300,576 bytes ≈ 33.46 GiB; FP8 with BF16 exceptions |
| Fresh 8K sampled peak used / minimum free | 53,231 / 19,641 MiB |
| Conditional 16K sampled peak used / minimum free | 53,247 / 19,625 MiB |
| Thinker KV pool | 23,744 tokens in both runs |
| Configured TRT workspace | 4 GiB; not a bound on all transient allocations |

“53.2 GiB peak / 19.6 GiB free” confuses units: the measured baseline was approximately **52.00 GiB used / 19.17 GiB free**. Peaks are sampled lower bounds, not true hardware maxima.

For v2.0 **`Sophon-Realtime-v2-29B`**, the user-reported approximately **56 GB payload is unverified precision/fit evidence**. Confirm units, all shard dtypes, speech assets and KV/build budget **before download**. If single-GPU headroom is insufficient, report the quantized-checkpoint or two-GPU requirement for a decision; don't silently quantize or allocate another GPU. The 32B result does not qualify v2.0.

## 3. Declare lifecycle and context strategy

| Mode | Required behavior |
| --- | --- |
| **One-shot diagnostic** | Approved finite workload/lease, retained evidence, automatic **receipt-validated SIGTERM** teardown on completion/failure. |
| **Persistent keep-alive testbed** | **No short service/controller lease or cleanup-on-test-exit.** Native + Bridge + Gateway remain live across rounds until explicit teardown. Only stated fatal GPU/OOM/unrecoverable-hang exceptions allow safety shutdown. Startup/tests/collectors remain bounded. |

- **New/untested checkpoint:** 8K ignition; verify TRT build/load, startup checks, loaded code, peak/headroom and qualified idle. Promote to authorized 16K only after every gate passes; preserve other settings.
- **Verified checkpoint/config:** directly launch 16K; skip 8K. 16K is this workflow's eight-turn voice/tool target, **not proof that eight turns fit or work**; audit actual token usage and test it.
- Reference gates: **60,000.000 ms qualified idle**, startup free ≥ 4,096 MiB, idle free ≥ 6,144 MiB, thinker KV ≥ 16,384 tokens, no OOM/fallback/query errors/conflicting allocation. Reassess budgets for a new checkpoint; never weaken acceptance to pass.
- Select lifecycle explicitly. Old labels/receipts do not authorize a transition. Continue unchanged approved phases without repeated confirmation.

## 4. Cache and Linux startup defenses

**Never copy historical Torch/Inductor/Triton or vLLM compiler-cache metadata into a new launch.** Generated code/autotune state can retain absolute historical paths; `write_atomic` then crashes when write guards correctly refuse historical/shared writes. Preserve failed copies, but exclude them from runtime lookup.

Use **fresh writable per-launch directories**; validate containment before creating them:

```bash
export XDG_CACHE_HOME="$LAUNCH_ROOT/cache"
export TORCH_HOME="$XDG_CACHE_HOME/torch"
export TORCHINDUCTOR_CACHE_DIR="$XDG_CACHE_HOME/inductor"
export TRITON_CACHE_DIR="$XDG_CACHE_HOME/triton"
export VLLM_CACHE_ROOT="$XDG_CACHE_HOME/vllm"
export TORCH_EXTENSIONS_DIR="$XDG_CACHE_HOME/extensions"
export CUDA_CACHE_PATH="$XDG_CACHE_HOME/cuda"
export FLASHINFER_WORKSPACE_BASE="$XDG_CACHE_HOME/flashinfer"
export COSYVOICE3_TRT_CACHE="$LAUNCH_ROOT/trt"
export TMPDIR="$RUN_ROOT/t" TEMP="$RUN_ROOT/t" TMP="$RUN_ROOT/t"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPYCACHEPREFIX="$LAUNCH_ROOT/pycache"
```

- Inspect actual autotune/runtime consumers for other cache variables; contain HOME/XDG/HF/module/temp outputs too. Keep model access offline/read-only as applicable. Do not disable compilation/graphs or patch frameworks to evade path failures.
- Reuse **hash-pinned `.engine` files only** when model/ONNX bytes, precision, shapes/batch/profile/build settings, GPU architecture and TRT/runtime compatibility match. Copy these files into a task-private TRT directory if needed; preserve originals. An existing read-only tokenizer alias may also be reused. **Never reuse 1.6.2 engines for v2.0.** Require LOAD/no unexpected BUILD; a new model needs its own authorized build/fit audit.
- Linux pathname Unix sockets have a **107-byte pathname budget**. Check the **complete encoded ZeroMQ path including generated suffix**, not just TMPDIR. Prefer short task-owned `$RUN_ROOT/t`; don't fall back to shared `/tmp` or weaken guards.
- Helpers use LF and **raw-byte SHA256**, not normalized-text hashes. With `-I`, Python ignores `PYTHON*` environment settings: every helper child needs explicit flags too:

```bash
"$PYTHON" -I -B -X "pycache_prefix=$LAUNCH_ROOT/pycache" "$HELPER" --help
```

Inspect startup before using `--help`. Compile changed helpers with the same containment flags and `-m py_compile`, not by executing deployment code. A negative bootstrap fixture must actually be invalid on the selected Linux venv, not merely on Windows.

## 5. Activation and strict readiness

- Attest fresh **actual interpreter/prefix, package version/path, source and executed code**, bound to PID/start identity, including all observed GPU workers and Gateway entrypoint. Disk metadata, shell imports, HTTP200 and source upload alone are insufficient.
- vLLM titles can truncate original `/proc/<pid>/environ` strings. A missing run string is **not ownership**. Require PID/start ticks + kernel boot + PGID/SID + intact kernel-visible owner token. A narrowly verified titled-worker exception additionally needs exact parent/executable/cwd and PID/start-bound executed-source guard evidence. Missing token/evidence => refuse signalling; never substitute same UID/title/project path.
- Verified Tag setting: `SOPHON_WARMUP_HTTP_TIMEOUT_S=60` affects **startup only**; preserve **10,000.000 ms live**. Observed cold check ≈ 37,000.000 ms, cache-assisted ≈ 8,700.000 ms, warm ≈ 45.000 ms. These are observations, not predictions; TRT reuse alone does not make compiler caches warm. Exceeding **60,000.000 ms** means stop affected work and diagnose, never blindly raise/retry.
- Require **all three initial checks** plus realtime **explicit `completed` status and actual nonempty valid PCM16 matched to that response ID**. Bare `response.done`, missing status, error/cancelled/empty audio are not ready. Join reader cleanup. Only an explicitly permitted remaining realtime attempt can follow normal unavailability; it cannot erase initial failures.
- Verify only owned listeners/identities/routes. Expected Bridge root404 is metadata, not audio/function readiness. No invented `--strict-v3` flag or silent legacy fallback. Verify a new model's startup/receipt schema and timeout controls before reusing Tag-specific settings.

## 6. Gate 2 — separate functional proof

After fresh activation/readiness **and actual live authority**, run the bounded requested round against Test Gateway. Report audio completion, eight-turn stability, genuine tool/result receipts, deliberate barge-in recovery, live TimeoutError/unexpected aborts, receipt latency and GPU memory separately. Expected cancelled/tool-only terminals are not successful spoken responses. No reconnect/rerun to manufacture a pass.

**Actual lesson:** startup passed, but input1 failed the **15,000.000 ms ownership ACK** requiring matching initiating `event_id` and `metadata.input_item_id`. No public input ID/audio followed; inputs2–8/tools/barge-in were unrun. This was **not** a 10,000.000 ms turn-check failure; zero timeout/abort log matches did not qualify an unexercised path. Native ACK cause remained unverified. Diagnose that boundary; don't extend deadlines or disable strictness.

For the existing ASR-independent closed S1B fixture, use trusted `--s1b-direct-readonly` plus its exact policy/tools and RouteSession owner. Generic tool guards correctly reject unavailable ASR query evidence; `GROUND=0` is not a substitute. Mock DEMO_CAR is not real Mario/business qualification. Local cancel/fencing is not confirmed native GPU stop/drain/history.

Use raw same-origin monotonic intervals, UTC/domain/origin metadata and three-decimal `_ms` output. Keep integer sample positions and genuine IDs; unknown four-hop mappings/speculative release stay unknown. Client receipt is not rendering/audibility; WAV EOF is not linguistic speech end. Keep payloads private/bounded. Report actual failures and unrun checks, not promised first-try success.

## 7. Receipt-safe stop and low-overhead handoff

- Before effects, persist run-token-bound **PID/PGID/SID/start ticks/boot identity, argv/interpreter, source and parent/member evidence** for each service. Bridge can share Native's PID/group: record that mapping rather than inventing another PID. Query only owned groups.
- Validate **all present receipts** and fresh members before signals; graceful **SIGTERM**, bounded waiting, then postchecks. Absent/empty failed-service state must not prevent stopping other verified owned services; reused PID/conflicting token must refuse signalling. No SIGKILL fallback without explicit authority.
- Release the GPU through owned worker exit, **not GPU reset/disable or MPS changes**. Verify no surviving owned members/listeners; target GPU returns to verified idle state (reference 0 MiB used/no compute apps). If foreign work appears, don't kill it to force zero. Confirm no protected operations were issued, **not by adding prohibited resident probes**. Retain approved evidence/config/cache.
- Only with teardown authority and the recorded helper supporting this CLI, use the private template, not an unconditional kill:

```bash
"$PYTHON" -I -B -X "pycache_prefix=$RUN_ROOT/control-pycache" "$STOP_HELPER" stop-owned
```

- Prefer one execution owner; no mandatory agent chain/repeated discovery. Reuse passing relevant-version suites/probes/receipts: no automatic 93/56-suite or fork/observer replay. Check only affected source/model/config/helper changes. Compiler caches stay fresh per launch; compatible unchanged TRT engines need not be rebuilt.
- Handoff: lifecycle/authority, active-or-stopped state, source/model/config/engine hashes, current GPU/ports/ownership receipts, attempted/unrun rounds, actual audio/tool/cancel/latency/VRAM results, private artifacts and exact **validated-but-not-run** stop command for keep-alive. Close test clients/collectors, **not persistent services after ordinary failure**; stop affected traffic at a real blocker and report it.

Reference: existing [Warmup-R1 and Gate 2 CHECK](../../../doc/check/2026-12-08-conversation-latency-instrumentation-v1-CHECK.md). Historical results are not current availability, permission or v2.0 qualification.
