# Proposal

## Why

`_probe_retention_and_config` catches `DevOpsCLIError` with `pass` in all three reads of the self-improvement section. A failed Prometheus retention or ConfigMap read, or a failed Loki read, then leaves the default values in the review: no lowest timestamp, 0 ConfigMap changes and no Loki probe. The report cannot tell a failed read from a measured 0 (#10908).

## What Changes

- The self-improvement probe returns a structured result with the Prometheus lowest timestamp, the ConfigMap change count, the Loki probe value and a list of probe errors. Each failed read adds an entry with `status` `error`, the probe name (`prometheus`, `configmap` or `loki`) and the message of the `DevOpsCLIError`. The review keeps its other sections and probes when one read fails.
- A failed measurement is `None`, not 0: a failed ConfigMap read gives no count, adds no `live-configmap` row and adds no `config changed` flag to an effect row.
- `SelfImprovementReview` holds the probe error entries, and the rendered self-improvement section shows them in a `Probe errors` table with status, probe and message.
- Successful probes keep their measured values and add no error entry.
- `docs/ROADMAP_WORKFLOW.md` states that a failed self-improvement probe records an error and no measurement.

The change alters the review data and the rendered report, so it carries a spec delta for `roadmap-self-improvement`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: the self-improvement probe records each failed read as an error entry with a `None` measurement, and the section renders the entries.

## Impact

- `src/devops_cli/roadmap/project_review/self_improvement.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/item_ranges.py` and `src/devops_cli/roadmap/project_review/page.py`.
- `tests/roadmap/project_review/test_self_improvement_probe_errors.py`, `tests/roadmap/project_review/test_review_page.py` and `tests/roadmap/project_review/test_item_ranges.py`.
- `docs/ROADMAP_WORKFLOW.md`.
- No manifest, dependency or command changes.

## Feasibility

**Premise verdict:** holds

The premise was confirmed in the checkout on 2026-12-21:

- `grep -n "except DevOpsCLIError" -A1 src/devops_cli/roadmap/project_review/self_improvement.py` prints three pairs in `_probe_retention_and_config` at `self_improvement.py:453-454`, `self_improvement.py:467-468` and `self_improvement.py:476-477`, each with `pass`. The issue lines 435, 444 and 453 moved to 453, 467 and 476 after later commits, but the behavior is the same.
- `self_improvement.py:441` returns `tuple[datetime | None, int, float | None]`, and `self_improvement.py:444` initializes `configmap_changes = 0`, so a failed ConfigMap read returns 0.
- `self_improvement.py:805` and `self_improvement.py:861-862` pass the three values to effect evaluation, and `item_ranges.py:256-262` adds a flag only for a count above 0. `self_improvement.py:875` adds the `live-configmap` row only when `configmap_changes > 0`.
- `SelfImprovementReview` at `data.py:487-552` has no field for probe errors, and `_self_improvement_subsections` at `page.py:906-999` renders no probe error table. The catalog facts already report an `error` status with a reason in `dispatch.py:560-576` and `dispatch.py:437-439`.

Not confirmed in this plan: no live Prometheus or Loki failure was replayed. The unit tests replace the query functions with fakes that raise `DevOpsCLIError`, as the scenarios require.

## Existing Tool Considered

The alternatives check of 2026-12-21 in the issue records verdict `none` and no tool: no open library replaces three internal exception handlers in the project's own probe code. The change edits `self_improvement.py`, its data model, the effect flag check and the page renderer. Estimated cost: about 15,000 tokens and 1 hour to build and keep, with no new dependency or runtime service. Internal code deleted: the three `except DevOpsCLIError: pass` handlers at `self_improvement.py:453-454`, `self_improvement.py:467-468` and `self_improvement.py:476-477`.
