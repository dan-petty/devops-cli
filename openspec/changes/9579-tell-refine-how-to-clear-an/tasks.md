# Tasks

## 1. The remedy of an unknown_path stop

- [ ] 1.1 Write the failing test: the failure of a round with `unknown_path` holds `*(target)*` and says to correct a path that exists elsewhere
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_fact_checks.py`
- [ ] 1.2 Add the sentence to `refine_failure_unknown_path`, and the sentences to `roadmap_refine_reply.md` and `roadmap_refine_proposal.md`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_fact_checks.py`

## 2. Documents

- [ ] 2.1 Check that the `unknown_path` line of `docs/roadmap/refine.md` stays true, and regenerate the generated documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
