# Proposal: #5503

## Why
`.github/labels.yml` does not list ten legacy labels that no code, workflow, or issue form writes (`review/ai-reviewed`, `review/approved`, `review/changes-requested`, `documentation`, `duplicate`, `good first issue`, `help wanted`, `invalid`, `question`, and `wontfix`), and `devops gh label sync` never deletes deprecated labels from the repository.

## What Changes
- Convert `.github/labels.yml` to a mapping with `labels:` (the desired labels) and `removed:` (the 10 labels to remove).
- Support both the legacy list format and the `{labels, removed}` mapping in `load_label_specs`, `declared_label_specs`, and onboarding label readers.
- Extend `sync_repository_labels`, `LabelClient` / `GhCliClient.delete_label`, and `sync_labels_requests` to delete held `removed` labels on live runs and list planned deletes on `--dry-run` with zero requests.
- Add `validate_removed_labels` and `load_issue_form_labels` so any overlap between `removed` and desired or issue-form labels raises `ValidationError` before sending requests.

## Capabilities
- `github-labels`: Support `removed` label declarations, pre-sync validation against desired and issue-form labels, dry-run delete planning, and deleting held deprecated labels.

## Impact
- `devops gh label sync` reconciles deprecated labels alongside creations and updates while reporting deleted, before, and after label counts.
- No workflow labels (`WORKFLOW_LABELS`) or issue-form labels (`bug`, `enhancement`, `triage`) are removed.

## Feasibility
- Confirmed against `.github/labels.yml`, `.github/ISSUE_TEMPLATE/bug_report.yml`, `.github/ISSUE_TEMPLATE/feature_request.yml`, `src/devops_cli/github/labels.py`, `src/devops_cli/github/client.py`, and `src/devops_cli/commands/gh.py`.

## Existing Tool Considered
- Alternatives check recorded `not-applicable`; reuses existing `devops gh label sync` and `gh label delete --yes` via `GhCliClient` (estimated build cost: 50k-100k agent tokens, 0.25 day).
