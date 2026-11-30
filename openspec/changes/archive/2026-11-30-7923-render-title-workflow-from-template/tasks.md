# Tasks

## 1. The finding titles read both forms of the labels file (behavior)

- [x] 1.1 Write a failing test in `tests/roadmap/test_finding_issues.py`: a finding title keeps its area scope with a labels file in the list form.
  - Verification: `$ uv run devops ci test tests/roadmap/test_finding_issues.py`
- [x] 1.2 Read the scopes with `declared_label_names` in `src/devops_cli/roadmap/finding_issues.py`, and delete the private YAML reader.
  - Verification: `$ uv run devops ci test tests/roadmap/test_finding_issues.py`
- [x] 1.3 Write a failing test: a labels file that is no label list raises a `ValidationError` that names the file. Move the checkout read of `devops pr describe` into `pull_labels.checkout_labels` and use it for the finding titles.
  - Verification: `$ uv run devops ci test tests/roadmap/test_finding_issues.py tests/commands/test_pr_describe.py`

## 2. The title workflows come from the template

- [x] 2.1 Add `.github/workflows/pr-checks.yml` with the jobs `semantic-title` and `plan-check` of the old `pr-title.yml`.
- [x] 2.2 Run `copier update` to v0.4.0 with the new answers. Take the exact render of `pr-title.yml` and `labels.yml`, and keep `release.yml`.
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`

## 3. Documents

- [x] 3.1 Name the new files in `CONTRIBUTING.md`, `docs/SDLC.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/plan-check.md` and the docstring of `pull_form.py`.
  - Verification: `$ uv run devops ci docs`
- Pending a person: after the merge, give each open pull request a new head, and then add `PR title / Semantic PR title` to the ruleset of `main`.
- Pending a person: delete the ten labels of the old `removed` list, or keep them.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
