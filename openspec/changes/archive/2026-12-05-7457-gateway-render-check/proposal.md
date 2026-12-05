# Proposal: #7457

## Why

`devops ai gateway render` without `--apply` prints the unified diff of rendered regions (`llm/profiles/ollama-profiles.yaml`, `llm/profiles/services.yaml`, `llm/gateway/config.yaml`) and exits 0 (`render_cmd` in `src/devops_cli/commands/ai_gateway.py`). As a result, no CI check fails when a rendered region drifts on a pull request.

## What Changes

- Add `--check` flag to `render_cmd` in `src/devops_cli/commands/ai_gateway.py` (check mode: exits 1 after printing the unified diff when any region differs, exits 0 with no diff when current, and writes no file).
- Refuse `--check` together with `--apply` using `typer.BadParameter` (exit code 2, usage error naming `--check` and `--apply` as mutually exclusive, no file writes).
- Regenerate `docs/commands/ai.md` via `uv run devops docs generate` so `--check` appears in the `devops ai gateway render` option table.
- Add unit tests in `tests/commands/test_ai_model_gateway_dry_run.py` covering stale regions with `--check`, current regions with `--check`, `--check --apply` conflict, `--help`, and `docs/commands/ai.md` documentation.

## Capabilities

### Modified Capabilities

- `ai-gateway-routing`: add check-mode behavior (`--check` and `--check --apply` mutual exclusion) to `devops ai gateway render`.

## Impact

- Downstream environment checks (such as `dan-petty/homelab`) can invoke `devops ai gateway render --check --k8s-dir <dir>` to fail CI when rendered gateway/profile files drift.
- Existing behavior of `devops ai gateway render` without `--check` or `--apply` remains unchanged (exits 0 with unified diff).

## Feasibility

- Inspected `render_cmd` in `src/devops_cli/commands/ai_gateway.py:784-885`: computes `diff` from `diff_gateway_config` across `config.yaml`, `ollama-profiles.yaml`, and `services.yaml`, returns early on empty `diff`, writes `diff` to stdout, and writes files only when `apply` is true.
- Inspected `tests/commands/test_ai_model_gateway_dry_run.py` and `tests/support/k8s_tree.py`: `write_gateway_render_inputs` builds temporary environment trees cleanly for testing.

## Existing Tool Considered

No open tool renders the project marker regions in `llm/gateway/config.yaml`, `llm/profiles/ollama-profiles.yaml`, and `llm/profiles/services.yaml`. Extending `render_cmd` with `--check` follows `ruff format --check` and `terraform fmt -check`, costing ~4,000 tokens and <2 hours with zero new dependencies.
