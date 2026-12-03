# Proposal

## Why

The step `devops roadmap step review` writes its verdict as an issue comment on the pull request, and it checks the tasks of the change but not the acceptance criteria of the issue. #5521 asks for a COMMENT review that never approves, and for a check that each acceptance criterion has a change or a test. The step, its record, its cap of rounds, its mode `plan` as shadow and its job result line exist since #5969 and #6024. The writer of the review and the criterion check are missing (#5521).

## What Changes

- `src/devops_cli/github/client.py` gets `review_pull`, which sends `POST /repos/{owner}/{repo}/pulls/{n}/reviews` with the event `COMMENT` and the judged head as `commit_id`, and `list_pull_reviews`, which reads the reviews of a pull request. The method takes no event argument, so no caller can send `APPROVE`.
- `src/devops_cli/roadmap/steps/review.py` writes the verdict of a call as one COMMENT review in place of the issue comment, and makes no second review for a head that already holds the review of the step. The other comments of the step (the cap, the wait on CI infrastructure, the shared branch and the link of a discard) stay issue comments.
- `src/devops_cli/roadmap/steps/review_facts.py` reads the acceptance criteria of the issue with `acceptance_criteria` and gives `ReviewFacts.unmapped`, the criteria of a delivery that no file of the diff names: no plan entry or spec requirement under `openspec/` and no test under `tests/`.
- `src/devops_cli/roadmap/steps/review.py` gives needs fix for a delivery with an unmapped criterion, after the rule of the incomplete change.
- `tests/github/test_github_client.py` and `tests/roadmap/steps/test_roadmap_step_review.py` prove the review, the COMMENT event, the missing APPROVE event, the repeated head and the criterion check.
- `src/devops_cli/config/settings.py` and `docs/ENV_VARS.md` say that the mode `on` writes the verdict label and the COMMENT review.
- The change fits one pull request. It does not close #5521: the live proof of 14 days in shadow stays with the issue.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: The review is a COMMENT review of the judged head and never approves, The step writes one verdict and its next action, A discard of a rule writes its verdict on the issue, A criterion with no plan entry, spec or test needs a fix

## Impact

- Code: `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/steps/review.py`, `src/devops_cli/roadmap/steps/review_facts.py`, `src/devops_cli/config/settings.py`
- Documents: `docs/ENV_VARS.md`
- Tests: `tests/github/test_github_client.py`, `tests/roadmap/steps/test_roadmap_step_review.py`

## Feasibility

- `git grep -n "event" -- src/devops_cli/github/client.py` finds no `pulls/{n}/reviews` write, and `git grep -n "/reviews" -- src` finds only the reads of `src/devops_cli/commands/pr_monitor.py` and `src/devops_cli/roadmap/pr_plans.py`. So the client has no writer of a review.
- `src/devops_cli/roadmap/steps/review.py` writes the verdict with `_comment(call, call.status.head_sha, verdict)` in `write_verdict`, and `comment_on_pull` posts an issue comment.
- `src/devops_cli/roadmap/stage/stage_criteria.py` holds `acceptance_criteria(body)`, which reads the criteria of the issue with the CommonMark parser and cuts off the refine block. The check reuses it.
- `src/devops_cli/roadmap/steps/review_facts.py` reads `tasks.md` for `draft_readiness` and no criterion, so the criterion check is missing.
- The GitHub API accepts the event `COMMENT` of a review by the author of the pull request. It refuses `APPROVE` and `REQUEST_CHANGES` there, so a COMMENT review is the one review that a bot can write on its own pull request (GitHub REST documentation, "Create a review for a pull request").
- Live proof of 14 days in shadow is an agent step after the release: the step runs as the App in the mode `plan`, and an agent comments the result lines on #5521. It is outside this change.

## Existing Tool Considered

The GitHub pull request reviews API covers the writer, and `markdown-it-py` through `acceptance_criteria` covers the read of the criteria. The change builds only the client method, the list read and a text match of about 40 lines, at about 150,000 agent tokens and half a day. A match of the criterion text is the one deterministic form that the refine proposal of #5521 names, and the mode `plan` measures how often it fails on a correct pull request.

## Dependencies

None.
