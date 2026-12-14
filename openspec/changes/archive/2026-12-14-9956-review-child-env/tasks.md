# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test: the due review child gets the GitHub App key, the model key, the state store password and the object store keys of its parent
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py -k credentials_of_its_parent`
- [x] 1.2 Start the review child with `isolate_env=False` in `src/devops_cli/roadmap/project_review/due.py`
  - Verification: `$ uv run pytest tests/roadmap/project_review/`

## 2. Documents

- [x] 2.1 Add the credential scenario to the requirement "Review child start"
  - Verification: `$ uv run openspec validate --all --strict`

## Workflow follow-up

- Pending an agent: after the release that carries this change is live in the homelab, run `kubectl -n devops get cronworkflows.argoproj.io project-review -o jsonpath='{.status.succeeded}'` after the next run, and post in one comment on #9956 the result, which must be 1 or more.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
