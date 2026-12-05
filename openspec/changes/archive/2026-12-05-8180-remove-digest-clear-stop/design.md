# Design: #8180

## Context

`src/devops_cli/roadmap/stop_clear.py` clears `status/blocked` items via three rules: `retry` (trusted comment `implement: retry`), `continue` (job stopped without a result for a `retry`-action class under `continuations_per_item`), and `digest` (runner image digest differs from `implement.job_digest`). Because the Service holds digests without commit diffs, `digest` clears stops repeatedly without checking whether the new runner image fixed the cause.

## Goals / Non-Goals

- **Goals:**
  - Delete `ClearRule.DIGEST` and all supporting code, module (`digest_clears.py`), constants, defaults, settings, ConfigMap keys, messages, and tiebreaker ordering in `priority_order`.
  - Keep `ClearRule.RETRY` and `ClearRule.CONTINUE` intact, including all job report and `implement.job_digest` recording behavior in `implement_submit.py` (which continues to log the runner digest).
  - Remove digest-clear docs and spec requirements in the same PR.
- **Non-Goals:**
  - Removing `implement.job_digest` recording (`implement_submit.py:430,681` continues recording and logging the job digest).
  - Adding any replacement auto-clear or retry rule, or changing `stage_job_phases.py` stage failure behavior.

## Decisions

1. **Delete digest clear helpers and parameters completely:** Remove `ClearRule.DIGEST`, `_TemplateDigest`, `_new_digest`, `_digest_decision`, `digest` parameter on `clear_stops`, and `per_class`/`per_item` fields on `ClearLimits`, leaving only `ClearLimits(continuations: int)`.
2. **Delete `digest_clears.py` and `ImplementRecordKey` digest-clear keys:** Update `priority_order` (`stage.py:664`) from `(rank, has_digest_clear(item), item.number)` to `(rank, item.number)`, update `test_roadmap_implement_record_readers.py` (`implement.job_digest` reader moved from `stop_clear.py` to `implement_submit.py`), and update `test_roadmap_limit_classes.py` and `test_config_declarations.py`.
3. **Update docs, generated reference docs, and live ConfigMaps together:** Regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` via `uv run devops docs generate`, and update `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `CONTEXT.md`, `k8s/devops/configmap.yaml`, and `k8s/devops/configmap-sandbox.yaml`.

## Rejected alternatives

- **Keep `digest` parameter and unused helpers on `clear_stops`:** Rejected because dead code obscures that no rule reads a runner digest in stop clearing and would still hit `Template` reads or unused arguments in callers.
- **Replace `digest` clear with commit/PR inspection:** Rejected per #8180 problem statement; no replacement retry rule is desired, and `implement: retry` handles manual retries after fixes merge.
