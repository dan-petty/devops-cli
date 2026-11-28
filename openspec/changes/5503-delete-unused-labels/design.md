# Design

## Decisions
- Store `labels:` and `removed:` in `.github/labels.yml` as a single YAML mapping while continuing to accept legacy YAML lists in `load_label_specs` and `declared_label_specs` for fixture compatibility.
- Add `validate_removed_labels(removed, desired, issue_form_labels)` in `src/devops_cli/github/labels.py` raising `ValidationError` before any network request runs.
- Extend `LabelClient` and `GhCliClient` with `delete_label` (calling `gh label delete <name> --yes`) and extend `sync_repository_labels` / `sync_labels_requests` to delete held `removed` labels or plan `--dry-run` deletes with zero API calls.

## Rejected alternatives
- Splitting removed labels into `.github/labels-removed.yml`: splits the declarative schema across two files.
- Validating removed-label conflicts only in tests: leaves CLI runs unprotected against future issue-form edits.
- Reading remote labels during `--dry-run`: violates the zero-request dry-run guarantee.
