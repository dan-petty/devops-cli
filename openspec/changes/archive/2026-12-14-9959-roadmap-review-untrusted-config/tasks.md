# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test: a project review in a clone that commits `.devops/config.yaml` builds its tracer from the user's config alone
  - Verification: `$ uv run pytest tests/review/test_review_untrusted_tree.py -k project_review`
- [x] 1.2 Add `("roadmap", "review")` to `CONST_REVIEW_COMMAND_WORDS`
  - Verification: `$ uv run pytest tests/review/test_review_untrusted_tree.py tests/roadmap/project_review/`

## 2. Documents

- [x] 2.1 Name the three review command groups in the description of `DEVOPS_CLI_CONFIG` and in the configuration guide
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
