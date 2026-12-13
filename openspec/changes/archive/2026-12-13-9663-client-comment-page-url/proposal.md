# Proposal: #9663

## Why
#9663: the shared job-comment writer `write_job_comment` reads the page of a matched comment with `getattr(<comment>, "url", None)` at 4 places. Two records reach the writer. The store `IssueComment` has `url`, the page of the comment. The client `IssueComment` of `src/devops_cli/github/client.py` has no `url` field, and it drops the `url` and the `html_url` that GitHub sends. Thus each of the 4 reads gives None for a client record.

mypy does not find this gap. Two reads are of `Any`. The type of `refused_repeat` names the store record, but the writer gives it client records at run time. Before the fix of #9613, the direct read `earlier.url` passed mypy and stopped the incident run with `AttributeError`. The fix of #9613 changed that read to `getattr`, and the client record still drops a field that GitHub sends.

## What Changes
- The client `IssueComment` gets the field `html_url: str | None = None` and the read-only property `url`, which gives `html_url`. The field name is the GitHub key, as in the other client models. The record does not keep the API address that GitHub sends as `url`.
- `write_job_comment` reads `<comment>.url` at its 4 URL reads, with no `getattr` fallback. A matched client comment now gives its page to `make_result`, as a store comment does.
- The docstring of `test_a_state_comment_that_repeats_the_comment_of_another_login_writes_nothing` no longer says that the client comment holds no URL.

The change alters the fields of a public client model and the URL that `write_job_comment` gives to `make_result` for a client comment. Thus it carries a delta of the capability `roadmap-job-comments`. No caller on a client path reads that URL today, so no command output changes.

## Capabilities
- `roadmap-job-comments`: adds "The client comment gives its page as its url" and "The writer gives the page of the matched client comment".

## Impact
- No command, option, message, setting or manifest changes. The change sends no new request, because the comment listing already holds `html_url`.
- `post_client_job_comment` and the steps `infra_plan` and `infra_apply` give `make_result` a page in place of None when a client comment stops the write. Their `make_result` reads only the posted flag, so their results do not change.
- A client `IssueComment` holds one more string. Its `model_dump` holds `html_url` and no `url`, because `url` is a property. No code dumps a client comment.
- The change fits one pull request.

## Feasibility
Confirmed on `origin/main` at `044b64f12` with pydantic 2.14.4:
- The probe of the issue prints `False ['author', 'body', 'created_at', 'id']`. The client record has no `url`, and it drops `html_url`.
- `git grep -c -F '"url", None)' -- src/devops_cli/roadmap/stores/job_comments.py` gives 4, at the lines 140, 154, 160 and 166.
- `src/devops_cli/roadmap/stores/store.py:902` gives the store record its `url`, and `src/devops_cli/roadmap/stores/github_store.py:456` fills it from `html_url`.
- The new tests fail on the base. The two client tests fail with `AttributeError: 'IssueComment' object has no attribute 'html_url'`. The 4 writer cases give `([(None, False)], [])` in place of the page.
- The code builds a client `IssueComment` by keyword only with `id`, `body` and `author` (`src/devops_cli/roadmap/steps/comment.py:100`, `tests/roadmap/steps/test_roadmap_step_comment.py:249` and `tests/roadmap/steps/test_roadmap_step_infra_apply.py:53`). No code sets `url` on a client record.
- The 5 modules that read client comments (`src/devops_cli/roadmap/stores/job_comments.py`, `src/devops_cli/roadmap/steps/comment.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/research.py` and `src/devops_cli/github/pr_evidence.py`) call no `model_dump` on a comment. No consumer needs `url` in a dump.
- Each fact of the issue holds on this base, at the same lines.

## Existing Tool Considered
The alternatives check of the issue found no tool. githubkit and PyGithub are GitHub API model libraries, and ADR 0006 rejects both. The session sends its requests through gidgethub and reads them into small models of the project. The change edits the client record and the writer of the project. The cost to build, keep and fix it is about 15k tokens and 1 hour. The change deletes the 4 `getattr(..., "url", None)` fallbacks of `src/devops_cli/roadmap/stores/job_comments.py`.
