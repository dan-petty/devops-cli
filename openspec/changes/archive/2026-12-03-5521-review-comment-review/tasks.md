# Tasks

## 1. Write the verdict as a COMMENT review

Kind: behavior. Reads: `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/steps/review.py`, `tests/github/test_github_client.py`, `tests/roadmap/steps/test_roadmap_step_review.py`, `tests/support/fakes/github.py`, `docs/TESTING.md`. Changes: `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/steps/review.py`, `tests/github/test_github_client.py`, `tests/roadmap/steps/test_roadmap_step_review.py`.
Adds: `review_pull`, `list_pull_reviews`, `_review`

- [x] 1.1 Write `test_a_review_of_a_pull_request_has_the_comment_event_and_the_head` in `tests/github/test_github_client.py` first; it fails before the change, because the client has no `review_pull`
  - Verification: `$ uv run devops ci test tests/github/test_github_client.py` fails on the base
- [x] 1.2 In `tests/roadmap/steps/test_roadmap_step_review.py`, change the verdict tests to read the posted review, and write first the tests that a failed check posts one `COMMENT` review and no request with the event `APPROVE`, and that a head with a review of the session login that holds the marker gets no second review
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_review.py` fails on the base
- [x] 1.3 In `src/devops_cli/github/client.py`, add `review_pull(repo, number, body, commit_id)` with the fixed event `COMMENT`, and `list_pull_reviews(repo, number)` with a model of the id, body and author of a review. In `src/devops_cli/roadmap/steps/review.py`, add `_review(call, body)`, which skips the write when a review of the session login holds the marker of the head and else posts the review, and call it in `write_verdict` in place of the verdict comment
  - Verification: `$ uv run devops ci test tests/github/test_github_client.py tests/roadmap/steps/test_roadmap_step_review.py` passes

## 2. Check each acceptance criterion

Kind: behavior. Reads: `src/devops_cli/roadmap/steps/review_facts.py`, `src/devops_cli/roadmap/steps/review.py`, `src/devops_cli/roadmap/stage/stage_criteria.py`, `tests/roadmap/steps/test_roadmap_step_review.py`. Changes: `src/devops_cli/roadmap/steps/review_facts.py`, `src/devops_cli/roadmap/steps/review.py`, `tests/roadmap/steps/test_roadmap_step_review.py`.
Adds: `unmapped_criteria`

- [x] 2.1 Write in `tests/roadmap/steps/test_roadmap_step_review.py` first the tests that a delivery with an unmapped criterion needs a fix and names it, that a delivery with each criterion named gets no verdict from the rule, and that a plan is not checked
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_review.py` fails on the base
- [x] 2.2 In `src/devops_cli/roadmap/steps/review_facts.py`, add `ReviewFacts.unmapped` and `unmapped_criteria`, which reads `acceptance_criteria` of the issue, reads the files of the diff under `openspec/` and `tests/` at the head (at most 40), and returns each criterion that no file holds. In `src/devops_cli/roadmap/steps/review.py`, give needs fix in `_open_work` after the incomplete change
  - Verification: `$ uv run devops ci test tests/roadmap/steps/test_roadmap_step_review.py` passes

## 3. Update the setting text and the documents

Kind: other. Reads: `src/devops_cli/config/settings.py`, `docs/ENV_VARS.md`. Changes: `src/devops_cli/config/settings.py`, `docs/ENV_VARS.md`.

- [x] 3.1 In the description of `roadmap.review.mode` in `src/devops_cli/config/settings.py`, say that the mode `on` writes the verdict label and the COMMENT review. Run `uv run devops docs generate` so the generator writes `docs/ENV_VARS.md`. Write no line of the page by hand
  - Verification: `$ uv run devops ci docs` passes
