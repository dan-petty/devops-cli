# Tasks

## 1. Exempt a named hook

- [ ] 1.1 Write the failing test: a hook that the requirement names passes; an unnamed unknown hook, and a stage mismatch of a hook of the config, still fail
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`
- [ ] 1.2 Give `_precommit_findings` the `exempt_text`, and make `_is_exempt` take the needle of the command
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_proof_commands.py`

## 2. Documents

- [ ] 2.1 Say in `docs/roadmap/refine.md` that the rule covers a hook that the config does not hold
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
