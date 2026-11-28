# Tasks

## 1. Behavior

- [ ] 1.1 Write failing tests for `.github/labels.yml` `removed` list, conflict validation, dry-run zero-request plan, and deleting held labels
  - Verification: `$ uv run pytest tests/github/test_github_labels_removed.py`
- [ ] 1.2 Implement `removed` schema support, `validate_removed_labels`, `GhCliClient.delete_label`, and sync deletion
  - Verification: `$ uv run pytest tests/github/test_github_labels_removed.py tests/github/test_github_labels.py tests/roadmap/test_roadmap_labels_file.py`

## 2. Documents

- [ ] 2.1 Verify docs and static gates pass
  - Verification: `$ uv run devops ci --check --only docs,lint,format,typecheck`
