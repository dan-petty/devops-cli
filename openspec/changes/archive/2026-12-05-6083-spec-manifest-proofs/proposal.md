---
change: 6083-spec-manifest-proofs
issue: 6083
skip_specs: false
---
# Change: Rewrite living spec scenarios that read a manifest, config, dashboard, or workflow

## Why
Living specs under `openspec/specs/` still contain scenarios whose proof is a test that reads a manifest, a config file, a dashboard, or a workflow. The stage and refine jobs read those specs and copy that form, which causes plans to ask for static value tests that #6060 and #6075 remove. Rewriting those in-scope scenarios to pre-commit hooks, `devops` CLI commands, or live `kubectl` checks stops new plans from requesting static file-read tests.

## What Changes
- Rewrite in-scope manifest, config, dashboard, CSS theme/token, and workflow scenarios to cite `.pre-commit-config.yaml` hook IDs, `devops <group>` CLI commands, `promtool`, or live `kubectl get` checks.
- Remove static file/comment restatements where no command or hook proves a runtime rule (`coverage-branch-measurement`, `pr-hardening-audit`, and comment scenarios in `roadmap-service-deployment`).
- Keep document, prompt, instruction-template, and skill scenarios for `#7564`, keep `roadmap-stage/*`, `roadmap-stage-eval`, and `ci-*` untouched, and keep scenarios whose tests execute Python source code.

## Census (Before)
`git grep -n -i -e "a test reads" -e "the test fails" -e "A test SHALL" -e "A test MUST" -- openspec/specs`: 176 hits (`167` excluding `roadmap-stage*`, `roadmap-stage-eval`, and `ci-*`).

## Impact
- Affected specs: 26 living specification files under `openspec/specs/`.
- Affected code/tests/workflows: None (`openspec/specs/` and archive only).
