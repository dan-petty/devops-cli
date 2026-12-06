# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for optional `repository`, configured/unconfigured `service.repos` planning and filing, cross-repository split link, `refine.deferred` `<owner>/<name>#<n>` persistence, and docs
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_deferred.py`
- [x] 1.2 Implement cross-repository deferred part validation, planning, filing, and record reading in `refine.py`, `messages.py`, and `roadmap_refine_reply.md`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_deferred.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/refine.md` and `roadmap-refine/deferred-parts` spec, and verify generated docs
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
