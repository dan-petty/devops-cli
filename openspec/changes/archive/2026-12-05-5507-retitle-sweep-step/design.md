# Design

## Decisions
- **Deterministic sweep step (`steps/retitle.py`)**: Evaluates open issues up to `DEFAULT_ROADMAP_RETITLE_LIMIT` (25) against `unlisted_type`, `title_length` (> 60 UTF-16 code units via `SUMMARY_MAX_CHARS`), and required sections parsed from `.github/ISSUE_TEMPLATE/*.yml`. Uses `retitle.checked` (`skip_hash`) to page cleanly across sweeps without rewriting `retitle.skipped`.
- **Person-edit preservation (`#4620`)**: Retains `person_changed_title` check when title rules fail, writing `retitle.skipped` and emitting `result=skipped` with no fault mark.
- **Intake title rewrite**: Adds optional `retitle_fault` (omitted when empty) to `ProposalRequest` and `title_summary` to `ModelProposal`. For candidates with title faults and open placed items carrying title-rule `retitle.fault` marks, intake applies `corrected_title` (for `unlisted_type`) and validated `title_summary` (for `title_length`), clears `retitle.fault`/`retitle.checked`, and emits fix count and edit-to-fix lag metrics.
- **Settings and ConfigMap cleanup**: Removes `AITasksConfig.retitle`, `DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES`, `devops roadmap retitle`, and `ai.tasks.retitle` from `k8s/devops/configmap*.yaml` with no shim.

## Rejected alternatives
- **Keep `retitle` as a separate model-lane row**: Costs a separate model pass every 61 minutes even when no rules fail.
- **Run a Kubernetes Job pod for rule checks**: Creating a pod per tick exceeds the cost of deterministic store evaluation.
- **Rewrite only candidates in intake**: Placed items with faulty titles would remain blocked from `stage`.
