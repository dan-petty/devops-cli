# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for agent live-proof criteria, shared resolver rule, `cannot_build` `agent_command` recording, and `agent` inbox class with bounded comment reads
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/test_roadmap_inbox.py`
- [x] 1.2 Implement `post_merge_step.py`, `refine.py`, `resolve_answer.py`, `inbox.py`, `inbox_kind.py`, `commands/roadmap_items.py`, `store.py`, `job_result.py`, `constants.py`, and `messages.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/test_roadmap_inbox.py`
- [x] 1.3 Regenerate command documentation after modifying `commands/roadmap_items.py` and `lang/en/messages.py`
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. Documents

Kind: documents.

- [x] 2.1 Update `roadmap_refine_reply.md`, `roadmap_refine_proposal.md`, `docs/roadmap/refine.md`, `docs/roadmap/inbox.md`, `docs/roadmap/job-success.md`, and `openspec` specs
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the release that ships this change is public, run `uv run devops roadmap inbox --kind agent`, post the lines on #8455, and have a second agent verify the comment.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
