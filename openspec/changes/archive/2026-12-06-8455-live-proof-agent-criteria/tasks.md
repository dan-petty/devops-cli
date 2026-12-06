# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for agent live-proof criteria, shared resolver rule, `cannot_build` `agent_command` recording, and `agent` inbox class with bounded comment reads
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/test_roadmap_inbox.py`
- [x] 1.2 Implement `post_merge_step.py`, `refine.py`, `resolve_answer.py`, `inbox.py`, `inbox_kind.py`, `store.py`, `job_result.py`, `constants.py`, and `messages.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_person_wait.py tests/roadmap/test_roadmap_resolve_answer.py tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/test_roadmap_inbox.py`

## 2. Documents

- [x] 2.1 Update `roadmap_refine_reply.md`, `roadmap_refine_proposal.md`, `docs/roadmap/refine.md`, `docs/roadmap/inbox.md`, and `openspec` specs
  - Verification: `$ uv run devops docs check`

## Workflow follow-up
Pending an agent: after the release that ships this change is public, run `uv run devops roadmap inbox --kind agent`, post the lines on #8455, and have a second agent verify the comment.
