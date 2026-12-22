# Design

## Decisions
- Read `.github/labels.yml` directly from the base clone `source` inside `stage_job_phases.py` instead of making an extra GitHub API call.
- Default `has_spec_scope` to `True` when `.github/labels.yml` is absent, matching `store_has_spec_scope`.
- Reuse `declared_label_names` so label parsing stays consistent across `stage` and `implement_pull`.

## Rejected alternatives
- Always emit `docs: plan`: breaks repositories that enforce `scope/spec` via semantic PR title checks.
