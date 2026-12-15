## 1. Implementation

- [x] 1.1 Add GraphQL `userContentEdits(first: 3)` query (`body_edits_args`) and lost-edit recovery (`_find_lost_body_edit`, `_recover_lost_body_edit`) in `src/devops_cli/roadmap/stores/github_store.py`.
- [x] 1.2 Document `userContentEdits` and `ROADMAP_RECORD_LOST_EDIT_TOTAL` in the `github_store.py` module docstring.
- [x] 1.3 Add `userContentEdits` history and `person_edit` support to `GitHubFake` (`tests/support/fakes/github_repository.py`).

## 2. Verification

- [x] 2.1 Add lost-edit recovery, `text=` write refusal, double-loss refusal, self-edit exclusion, and docstring tests in `tests/roadmap/stores/test_roadmap_github_store_record_writes.py`.
- [x] 2.2 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
