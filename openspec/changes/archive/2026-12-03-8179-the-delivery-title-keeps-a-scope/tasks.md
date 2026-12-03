# Tasks: #8179

## 1. Drop a scope that the title check refuses

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/commit_title.py`, `src/devops_cli/roadmap/title_labels.py`, `tests/roadmap/implement/test_roadmap_implement_title_sync.py`, `tests/roadmap/test_roadmap_commit_title.py`, `.github/labels.yml`, `.github/workflows/pr-title.yml`. Changes: `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/commit_title.py`, `tests/roadmap/implement/test_roadmap_implement_title_sync.py`, `tests/roadmap/test_roadmap_commit_title.py`.
Adds: `_PR_TITLE_SPECIAL_SCOPES`, `valid_scope_labels`, `scopeless_title`

- [x] 1.1 Write the failing tests in `tests/roadmap/implement/test_roadmap_implement_title_sync.py` and `tests/roadmap/test_roadmap_commit_title.py`: `_title` gives `test: mock HTTP in the IPv6 zone probe test` for the item title `fix(test): mock HTTP in IPv6 zone probe test`, the summary `mock HTTP in the IPv6 zone probe test`, the changed paths under `tests/` and a label list with no `scope/test`; `_title` keeps the scope `roadmap` for the item title `fix(roadmap): keep the delivery scope` and a label list with `scope/roadmap`; `_title` keeps each scope of `ci`, `deps`, `docs`, `main` and `spec` for a label list that declares none of them; each scope of the `scopes` input of `.github/workflows/pr-title.yml` is valid with the label names of `.github/labels.yml`, and `test` is not; and `scopeless_title` gives `fix: mock HTTP in the IPv6 zone probe test` for `fix(test): mock HTTP in the IPv6 zone probe test`. The tests fail on the base, where `_title` keeps the scope `test`.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_title_sync.py tests/roadmap/test_roadmap_commit_title.py` fails on the base
- [x] 1.2 Add `scopeless_title` to `src/devops_cli/roadmap/commit_title.py` and let `fitted_title` call it. Add `valid_scope_labels` and `_PR_TITLE_SPECIAL_SCOPES` to `src/devops_cli/roadmap/implement/implement_phases.py`, read the label names of `.github/labels.yml` in `_describe` from the new tree, and drop the scope that `title_labels` names as undeclared in `_title`.
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_title_sync.py tests/roadmap/test_roadmap_commit_title.py` passes

## 2. The document of the implement job

Kind: other. Reads: `docs/roadmap/implement.md`. Changes: `docs/roadmap/implement.md`.

- [x] 2.1 State in `docs/roadmap/implement.md` that the delivery title keeps the scope of the issue title only when `.github/labels.yml` of the target repository declares `scope/<scope>`, or when the scope is one of `ci`, `deps`, `docs`, `main` and `spec`.
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A test in `tests/roadmap/implement/test_roadmap_implement_title_sync.py` gives `_title` an item with the title `fix(test): mock HTTP in IPv6 zone probe test` and a label list with no `scope/test`. The result has no scope, for example `test: mock HTTP in the IPv6 zone probe test`.
- Group 1: A test gives `_title` an item with a scope that the label list declares (`scope/roadmap`). The result keeps the scope `roadmap`.
- Group 1: A parametrized test gives `_title` an item with each of the scopes `ci`, `deps`, `docs`, `main` and `spec` and a label list that declares none of them. Each result keeps its scope.
- Group 1: A test proves that each scope of the list `scopes` in `.github/workflows/pr-title.yml` of this repository is valid by the new rule, and that `test` is not.
- Group 1: `uv run pytest tests/roadmap/implement/test_roadmap_implement_title_sync.py` passes.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
