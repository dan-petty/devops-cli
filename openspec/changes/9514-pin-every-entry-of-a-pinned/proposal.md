# Proposal: #9514

## Why

The admission policy `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`)
uses `c.env.exists(...)` for 3 value pins. A container with two entries of the same env name
passes a pin when one entry has the pinned value, and the API server keeps both entries. The
policy header (lines 34-35) and `docs/CLUSTER.md` line 112 say that the pins cover the token
repository and the worker count. That statement is true only for the matching entry (#9514).

The trigger is a compromised roadmap-service: code execution in its pod, or a theft of its
projected ServiceAccount token. The Service code cannot make a duplicate by mistake, because
`_with_env` (`src/devops_cli/k8s/cluster_job.py:216-221`) removes each template entry of a name
that it sets, and `stage_job_env` and `RunnerUnit.env` are dicts. The in-image guards
`require_job_token_scope` (`src/devops_cli/roadmap/stage/stage_job.py:186-201`) and
`require_runner` (`src/devops_cli/roadmap/phases/guard.py:22-31`) refuse a token for another
repository before a mint. So the effect is one weaker layer of defense in depth, not a token for
another repository. The severity is low, and the fix is hardening.

## What Changes

- `k8s/devops/roadmap-service/admissionpolicy.yaml`: the stage rule adds a value pin to its
  existing `c.env.all(...)` for `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, next to the
  `DEVOPS_CLI_CONFIG_OVERRIDE` pin. The resources rule adds a `c.env.all(...)` for
  `PYTEST_XDIST_AUTO_NUM_WORKERS` after the existing `c.env.exists(...)` in the stage `agent`
  branch and in the runner `agent` branch. The 3 `exists()` checks stay, so each name is still
  required.
- No document changes. The policy header (lines 34-35) and `docs/CLUSTER.md` line 112 become true
  for every entry after the fix, as they read today.
- The runner rule still does not pin `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`, because
  the policy does not pin the args of a runner Job. The in-image guard stays the control there.
- The change carries a spec delta because the admission policy is a manifest, and a manifest is
  observable.

This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: the requirement "The stage agent bounds its test workers" now refuses a
  stage `agent` when any entry of `PYTEST_XDIST_AUTO_NUM_WORKERS` differs from the CPU limit, and
  a new requirement "The stage rule pins every token repository entry" covers the token
  repository pin.
- `roadmap-implement-runner`: a new requirement "The policy pins every worker count entry of the
  agent of a runner Job" covers the runner `agent` worker count pin.

## Impact

- `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- `openspec/changes/9514-pin-every-entry-of-a-pinned/specs/roadmap-stage/job/spec.md` and
  `openspec/changes/9514-pin-every-entry-of-a-pinned/specs/roadmap-implement-runner/spec.md`.
- No Python code, no test, no dependency, no setting, no command and no document changes.
- A duplicate entry of a pinned name is now refused by the API server. A base Job of the
  template stays admitted.

## Feasibility

Confirmed against this checkout at base commit `dabc48c88` of `main`.

- `grep -n "c\.env\.exists\|c\.env\.all" k8s/devops/roadmap-service/admissionpolicy.yaml` prints
  3 `c.env.exists` lines: 231 (`DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY`), 438 (stage
  `agent` `PYTEST_XDIST_AUTO_NUM_WORKERS`) and 449 (runner `agent`
  `PYTEST_XDIST_AUTO_NUM_WORKERS`). It prints 3 `c.env.all` lines: 143 (runner plain env), 191
  (`valueFrom`) and 233 (stage plain env). So the set of `exists`-only value pins is 3, the set
  that the issue names.
- `_with_env` (`src/devops_cli/k8s/cluster_job.py:216-221`) replaces each template entry of a name
  that it sets. `require_job_token_scope`
  (`src/devops_cli/roadmap/stage/stage_job.py:186-201`) and `require_runner`
  (`src/devops_cli/roadmap/phases/guard.py:22-31`) refuse a token for another repository. The
  trigger and the gates of the issue hold in the source.
- The issue gives the server dry-run results against the live policy generation 26. This plan did
  not re-run them, because the live cluster is not in this checkout. The source confirms the CEL:
  `c.env.exists` tests one entry, so one matching entry passes and one other entry is kept.
  `c.env.all` tests every entry.

The premise holds. The fix is 3 CEL clauses in one manifest.

## Existing Tool Considered

The alternatives check of 2026-12-13 gives `partly` and names cel-go
(https://github.com/cel-expr/cel-go, Apache-2.0, maintained). cel-go compiles and evaluates the
`all`, `exists`, `exists_one` and `has` macros on fixture objects. It has no runner for a
Kubernetes ValidatingAdmissionPolicy, so it cannot prove the admission request, the match
conditions or the binding.

This change uses the CEL engine of the Kubernetes API server, which is the engine that runs the
policy. It builds no evaluator. A local cel-go harness would need a Go program in a Python
repository, a fixture loader and a mapping from the policy to the harness, about 20,000 tokens to
build and keep and about 8 hours of agent time. The devtools image has no CEL runner or Kyverno
CLI. The Service probe (#9493, #9598) sends the base Jobs to the API server each hour, so it shows
that a base Job stays admitted after the new CEL syncs. It has no CEL evaluator and it sends no
duplicate Job. So the post-merge server dry-run of the duplicate Jobs is the behavior proof. The
change deletes no internal code.
