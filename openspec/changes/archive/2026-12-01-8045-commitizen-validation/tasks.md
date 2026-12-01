# Tasks

## 1. The generators fit the first line

- [x] 1.1 Write failing tests for the delivery title, the step commit message and the job commit message
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_generated_titles.py`
- [x] 1.2 Fit the generated titles and commit messages to 72 characters
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_generated_titles.py`

## 2. commitizen holds the form

Kind: other. Configuration and a workflow.

- [x] 2.1 Add `commitizen`, `[tool.commitizen]`, the hooks, the CI step and the pull request template
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 2.2 Check in a temporary clone that a bad message fails and a good one passes at `git commit` and at the push stage
  - A person runs `uv run pre-commit install` in a clone, `git commit -m "bad message"`, then a good commit and `git push` to a bare repository.

## 3. Delete the custom form rules

Kind: other. A deletion.

- [x] 3.1 Delete the title and delivery body rules with their callers, messages and tests, and keep the closing keyword guard in `build_body`
  - Verification: `! git grep -n -E "title_problems|open_body_problems|title_with_declared_scope|BODY_FORM" -- src`

## 4. Documents

- [x] 4.1 Update `CONTRIBUTING.md`, `docs/SDLC.md`, `docs/CLUSTER.md`, the roadmap documents, the skill and the generated references
  - Verification: `$ uv run devops ci --check --only docs`

## Workflow follow-up

- The repository template file `.github/workflows/pr-title.yml` keeps its scope list and its limit of 60 characters until dan-petty/github-workflows#70.
- The plan body check of the stage job goes with #8039.

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
