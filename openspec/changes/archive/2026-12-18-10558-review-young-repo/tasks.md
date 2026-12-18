# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests: a week before the creation is not due, and the facts come from one read
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py tests/github/test_github_client.py -q -k "repository"`
- [x] 1.2 Add `get_repo_facts` and the creation bound in the selector
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py -q`

## 2. Documents

- [x] 2.1 Add the requirement to the schedule spec
  - Verification: `$ /workspaces/devops-cli/node_modules/.bin/openspec validate --specs`
