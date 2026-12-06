# Proposal: #8519

## Why

`devops k8s deploy-stack` finds a stuck Helm release with `helm status <release> -n <namespace> -o json` in `_recover_stuck_helm_release` (`src/devops_cli/commands/k8s/stack_lifecycle.py:410-450`). A non-zero exit or an empty stdout returns as "no release" (`:425-426`). So a cluster that cannot be read passes for a cluster with no pending release. `except json.JSONDecodeError, KeyError, TypeError: pass` (`:449-450`) hides a parse error. The `helm rollback` and `helm uninstall` runs (`:436-450`) pass `check=False`, and no line reads their exit codes. A failed recovery therefore goes on to `helm upgrade --install`. Helm then stops with "another operation (install/upgrade/rollback) is in progress", and that error names no failed recovery.

Each Helm child gets the fixed `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` of 1,800 s through `runtime._run_cmd` (`src/devops_cli/commands/k8s/cluster_runtime.py:29-77`, `src/devops_cli/config/defaults.py:416`). That bound does not follow `--timeout`. With a long `--timeout` the outer bound stops Helm before Helm's own limit, and `deploy-stack` passes `--timeout` to Helm with no check (`:1716-1719`). #8519.

## What Changes

- Detection: one `helm list -n <namespace> --pending -o json` call for each namespace of the selected releases, with the same `--kube-context`. The read runs once for each namespace before the Helm step, and its result serves each release of that namespace. Product code refuses a non-zero exit, an empty stdout and JSON that is not a list, and stops with exit 1 and an error line that names the namespace.
- Recovery: a `pending-upgrade` or `pending-rollback` release is rolled back with a checked `helm rollback <release> -n <namespace> --timeout <T>`. A `pending-install` release is uninstalled with a checked `helm uninstall <release> -n <namespace> --wait --cascade foreground --timeout <T>`. A non-zero exit stops `deploy-stack` with exit 1 and an error line that names the release. A namespace with no pending release runs no rollback and no uninstall.
- `--timeout`: a Typer callback parses the value with `durationpy.from_str` and returns `durationpy.to_str` of the parsed value, so Helm gets Go duration units only (`1d` becomes `24h`, `1w` becomes `168h`). A zero, a negative or an unparsable value is a usage error (exit 2) before any child starts. The default `10m` stays `10m`, so `details.timeout` of the dry run (`:1666`) does not change.
- Child bound: each `helm upgrade`, `helm rollback` and `helm uninstall` child gets a `timeout` of `3 x T + 120 s`, which is 1,920 s at the default `10m`. The factor and the margin are module constants of `stack_lifecycle.py`. The bound is a heuristic backstop: Helm's `--timeout` is the "time to wait for any individual Kubernetes operation (like Jobs for hooks)", so one Helm run can wait for more than one period of `T`.
- `_is_helm_v4_or_newer` goes, with its test: each caller passes `is_v4` (`:1652` and `:1863`), so the fallback at `:702` never runs. `is_v4` becomes a required `bool` of `_build_helm_upgrade_cmd` and `_install_single_release`.
- `durationpy==0.12` joins `dependencies` of `[project]` (`pyproject.toml:11`), and `uv lock` records it as a direct dependency, so deptry DEP003 accepts the direct import.
- The `--timeout` help names the Go duration form and the refusal of zero and negative values. `devops docs generate` writes it to `docs/commands/k8s.md` and `docs/MCP_TOOLS.md`, and the MCP tool listing snapshot follows.
- `ARCHITECTURE.md` gains two items to the "Nested Time Limits" list (`:153-160`): Helm's `--timeout` sits inside the child bound `3 x T + 120 s`, and the 360 s limit of the MCP tool `k8s_deploy_stack` (`src/devops_cli/config/constants.py:390`, `src/devops_cli/ai/mcp/generator.py:697`) is a known break.
- The delta of `k8s-helm-deploy` MODIFIES "Release status inspection and recovery" and ADDS "Helm operation time limit".
- A command changes the status that it exits with and the values that it accepts, and three messages are new, so the change carries a spec delta. No consumer that passes a Go duration of more than zero sees a break: the default `10m` keeps its text, and the exit status of a healthy run stays 0.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-helm-deploy`: MODIFIES "Release status inspection and recovery", so the detection is one `helm list --pending` read for each namespace and each recovery command is checked. ADDS "Helm operation time limit", so `--timeout` is a Go duration of more than zero and each Helm child has the bound `3 x T + 120 s`.

## Impact

- Code: `src/devops_cli/commands/k8s/stack_lifecycle.py`; `src/devops_cli/lang/en/errors.py` (three messages in `K8sErrorMessages`); `pyproject.toml` and `uv.lock` (one dependency).
- Tests: `tests/support/cluster_secret_fakes.py` and `tests/support/k8s_commands.py` (the answers of the process doubles); the eight files under `tests/commands/k8s/` that reach the Helm loop: `test_k8s.py`, `test_k8s_bootstrap.py`, `test_k8s_context.py`, `test_k8s_gpu_placement.py`, `test_k8s_logging_stack.py`, `test_k8s_networking.py`, `test_k8s_qdrant_security.py` and `test_k8s_tempo.py`; and `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/`.
- Documents: `docs/commands/k8s.md` and `docs/MCP_TOOLS.md` (both generated), and `ARCHITECTURE.md`.
- Behavior changes: exit 1 where `deploy-stack` went on; exit 2 for a refused `--timeout`; a child bound that follows `--timeout`; an uninstall that waits for the deleted resources.
- Not changed: the 360 s MCP limit of `k8s_deploy_stack`, the signal path of Ctrl+C, and the exit 0 that `deploy-stack` gives after a failed `helm upgrade` (`:882-885`). The last is a separate bug with its own follow-up issue.
- No setting, no command name and no option name changes. `helm rollback` and `helm uninstall` of a pending release now exit 1 where the deploy went on, and that is the fix.

## Feasibility

Confirmed on `origin/main` at 9ed592b8c with the tools of the plan run.

- Helm v4.3.2+g8346aaa is on PATH. `helm list --help` gives `--pending`; `helm uninstall --help` gives `--cascade` ("Must be \"background\", \"orphan\", or \"foreground\" ... Use \"foreground\" with --wait to ensure resources with finalizers are fully deleted before returning"), `--wait` and `--timeout duration`; `helm rollback --help` gives `--timeout duration`. Helm v3.17.0 has the same flags: `cmd/helm/uninstall.go:79-81` of the tag v3.17.0 gives `--wait`, `--cascade` and `--timeout`. `CONST_HELM_MIN_VERSION = "3.17.0"` (`src/devops_cli/config/constants.py:3141`).
- An empty result prints `[]` and exits 0. Helm v3.17.0 `cmd/helm/list.go:151-152` initializes `elements := make([]releaseElement, 0, len(releases))` with the comment "Initialize the array so no results returns an empty array instead of null", and `WriteJSON` (`:189-190`) encodes it. Helm v4.3.2 does the same at `pkg/cmd/list.go:158-159` and `:228-229`. Each item holds `name`, `namespace` and `status` (`releaseElement`, v3.17.0 `:133-141`, v4.3.2 `:139-147`). `--pending` filters on `pending-install`, `pending-upgrade` and `pending-rollback` (`pkg/action/list.go:42-47` of v3.17.0). A scratch run in this container did not repeat the memory-driver run: `HELM_DRIVER=memory helm list --pending -o json` exits 1 with `Unable to read memory driver data`, so the evidence for the empty result is the upstream source above.
- durationpy 0.12: `from_str` accepts `10m`, `1d`, `1w`, `1mm` and `2y` and raises `DurationError` for `nope`; `to_str` writes Go units only: `10m` gives `10m`, `1d` gives `24h`, `1w` gives `168h`, `1mm` gives `720h`, and `-5m` gives `-5m`. `from_str("0")` gives a zero `timedelta`. `uv.lock:1282-1288` already holds 0.12, and `uv.lock:2178` gives it through `kubernetes==37.0.3`.
- Test doubles: a probe of the plan run replaces `_recover_stuck_helm_release` with a `helm list --pending` read and runs the eight files. 35 tests reach the Helm loop, in 8 files: `test_k8s.py` 18, `test_k8s_gpu_placement.py` 6, `test_k8s_qdrant_security.py` 3, `test_k8s_bootstrap.py` 2, `test_k8s_context.py` 2, `test_k8s_logging_stack.py` 2, `test_k8s_networking.py` 1 and `test_k8s_tempo.py` 1. Four of the 18 import the private function, so 31 CLI-level tests reach the loop. Each of the 35 gets exit 0 and an empty stdout for the read from its double. Four of the 31 install `install_kubectl_world` and answer Helm only through `FakeCluster` (`tests/support/k8s_commands.py:232-241`, `tests/support/cluster_secret_fakes.py:114-134`): the two tests of `test_k8s_bootstrap.py`, `test_k8s_context.py::test_k8s_bootstrap_success` and `test_k8s.py::test_k8s_bootstrap_and_stacks`. The other 27 answer Helm themselves, through `process_fake.answer` or the `_Cluster` double of `test_k8s.py:2423-2470`.
- A Typer option callback that raises `typer.BadParameter` gives exit 2: `uv run devops k8s doctor --stack nope` prints `Error: Invalid value for '--stack': ...` and exits 2.
- `node_modules/.bin/openspec validate --all --strict` passes 483 of 483 items with the artifacts of this change in place.

## Existing Tool Considered

Helm (https://github.com/helm/helm, Apache-2.0, in use) covers detection, rollback and uninstall: `helm list --pending` gives every pending release of a namespace in one read, `helm rollback` rolls a release back, and `helm uninstall --wait --cascade foreground` waits for the deleted resources. The alternatives check of 2026-12-05 in the issue records the verdict `in-use` and names no lack. durationpy 0.12 (MIT, `py.typed`) covers the Go duration form: `from_str` parses it and `to_str` writes it, so the change writes no duration parser. The change deletes `_is_helm_v4_or_newer` (`:679-691`) with `test_is_helm_v4_or_newer_capability_detection` (`tests/commands/k8s/test_k8s.py:2265-2289`), the `helm status -o json` read with its `except ...: pass`, the per-release read, and the four tests that import `_recover_stuck_helm_release` (`tests/commands/k8s/test_k8s.py:1228-1300`). Their cases run through `devops k8s deploy-stack` instead. The change builds no adapter: it calls the Helm CLI and durationpy, so it costs no code to keep and fix.
