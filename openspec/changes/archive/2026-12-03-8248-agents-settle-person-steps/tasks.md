# Tasks

## 1. Behavior

- [x] 1.1 Add the failing tests that the refine model decides a `covers` question with no reply by a review of 2 options, and that any other answer is a job failure and no person wait
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_covers_check.py`
- [x] 1.2 Add the failing test that a Ready item whose `covers` question stays open goes back to New
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_covers_check.py`
- [x] 1.3 Number the `covers` question in each request, close it only with a review of options (`_reviews_options`), and set a Ready item back to New when the round fails before it decides a new covering tool
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_covers_check.py tests/roadmap/refine/test_roadmap_refine_alternatives_gate.py`
- [x] 1.4 Add the failing test that the `person` kind of the refine reply prompt names no agent step and that a `decision` compares at least 2 options, then change the prompt
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_proposal.py`

## 2. Texts

- [x] 2.1 Give each project step of the Service comments, the prompts and the knowledge base to an agent with a command, a limit and a review, and change the tests that pin the texts to read them from `MESSAGES`
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_review.py tests/roadmap/intake tests/roadmap/test_roadmap_inbox.py tests/crypto/test_ssh.py`
- [x] 2.2 Regenerate the command documents
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
