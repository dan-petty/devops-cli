# Proposal: #4616

## Why

Runner Jobs (`implement` and `fix-checks`) start with an empty `emptyDir` cache for `uv` (`k8s/devops/cronjob-runner.yaml`). Ten empty-cache runs of `uv sync --all-groups --all-extras` inside `ghcr.io/dan-petty/devops-cli/runner:v0.317.0` on node `hog` measured a 32.84 s median (min 32.05 s, max 34.47 s), exceeding the 30 s target of `#4616`.

## What Changes

- Add `roadmap.implement.python_index_url` (`DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL`, `HttpUrlStr | None = None`) to `RoadmapImplementConfig` in `src/devops_cli/config/settings.py`.
- Wire `UV_INDEX_URL` in `environment()` of `src/devops_cli/roadmap/phases/agent.py` when `roadmap.implement.python_index_url` is set, uniformly across every repository with no repository-specific step.
- Register `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` in `tests/security/test_config_declarations.py` and refresh generated docs (`docs/CONFIGURATION.md`, `docs/ENV_VARS.md`).
- Fits one pull request in `devops-cli`. The read-only pull-through package proxy deployment stays tracked separately in `dan-petty/homelab#1063`.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/agent`: Set `UV_INDEX_URL` from `roadmap.implement.python_index_url` across all repositories uniformly when configured.

## Impact

- Any runner Job whose environment sets `roadmap.implement.python_index_url` passes `UV_INDEX_URL` to its setup commands and hooks without granting upload permissions to Jobs.

## Feasibility

Verified `environment()` in `src/devops_cli/roadmap/phases/agent.py:252-271` already constructs the subprocess env dictionary (`UV_CACHE_DIR`, etc.), and `admissionpolicy.yaml` permits arbitrary plain `RoadmapImplementConfig` env settings. Ten timed empty-cache runs in pod `bench-4616-uv` on `hog` established the 32.84 s baseline median.

## Existing Tool Considered

Pulp with `pulp_python` pull-through proxy caching (`https://pulpproject.org/pulp_python/docs/user/guides/host/#enable-pull-through-caching`) is an open, maintained pull-through proxy that serves cached packages to read-only Jobs while `uv.lock` verifies hashes. No proxy code is built in `devops-cli`; only the index URL setting and `UV_INDEX_URL` wiring are added here, with proxy manifests deferred to `dan-petty/homelab#1063`. No internal code is deleted.
