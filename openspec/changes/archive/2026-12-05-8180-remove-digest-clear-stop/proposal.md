# Proposal: #8180

## Why

The clear rule `digest` in `src/devops_cli/roadmap/stop_clear.py` clears a stopped implement item whenever the runner image digest changes and the failure class has action `retry`, without knowing whether the new image fixes the failure. From 2026-11-26 to 2026-12-03 it triggered 49 clears (44 failed again, 1 drafted, spending ~115 M tokens). Removing the `digest` clear rule leaves `retry` and `continue` as the clear rules (#8180).

## What Changes

1. Remove the `digest` rule (`ClearRule.DIGEST`, `_TemplateDigest`, `_new_digest`, `_digest_decision`, `clear_stops(digest=...)` parameter, `ClearLimits` digest fields, digest branches in `_comment` and `_marks`), delete `src/devops_cli/roadmap/digest_clears.py`, remove `has_digest_clear` from `priority_order` (`src/devops_cli/roadmap/stage/stage.py`), and stop passing `digest=` from `src/devops_cli/roadmap/implement/implement_submit.py`.
2. Remove `digest_clears_per_class` and `digest_clears_per_item` from `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS` from `src/devops_cli/config/constants.py`, `DIGEST_CLEARS`/`DIGEST_CLEAR_COMMENTED_AT` from `src/devops_cli/roadmap/stores/store.py`, and `stop_clear_digest`/digest-clear text in `src/devops_cli/lang/en/messages.py`.
3. Remove tests of the `digest` rule, add tests confirming a new runner image clears no stop and only `retry`/`continue` remain, regenerate generated docs (`docs/CONFIGURATION.md`, `docs/ENV_VARS.md`), and update `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `CONTEXT.md`, and OpenSpec specs.

## Capabilities

- `roadmap-implement-job/stops`
- `roadmap-implement-job/deadline`
- `roadmap-implement-job/selection`
- `roadmap-stage/returns`

## Impact

- Code: `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/digest_clears.py` (deleted), `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`.
- Manifests & docs: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `CONTEXT.md`.
- Rollout note: in live cluster deployment, remove `digest_clears_per_class` and `digest_clears_per_item` from the ConfigMap before starting the Service image without those settings (#4036).

## Feasibility

Confirmed on `origin/main`: `src/devops_cli/roadmap/digest_clears.py`, `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/stage/stage.py:664-670`, `k8s/devops/configmap.yaml:301-302`, `k8s/devops/configmap-sandbox.yaml:299-300`, and all documented references exist on `origin/main`.

## Existing Tool Considered

No open tool applies: this change deletes repository-specific stop-clear logic, settings, manifests, and tests (and adds no code or dependency).
