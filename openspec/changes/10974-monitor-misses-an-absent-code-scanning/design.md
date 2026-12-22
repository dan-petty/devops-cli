# Design

## Context

See proposal.md — Why. The constraints that shape the approach:

- One verdict serves both commands: `assess_merge_readiness`
  (`src/devops_cli/github/merge_readiness.py:774-814`) is called by `devops pr check-readiness` and
  `devops pr merge-check` (`src/devops_cli/commands/pr.py:1981-1983`), by `devops pr ready`
  (`src/devops_cli/commands/pr.py:1533-1535`) and by the monitor
  (`src/devops_cli/github/pr_monitor.py:565-572`). A blocker that the verdict adds reaches all four.
- The verdict reads the rules of the base branch only inside `_requires_no_check`
  (`src/devops_cli/github/merge_readiness.py:299-307`), which runs only when the head reports no
  check, and `read_required_check_names` keeps the `required_status_checks` contexts alone
  (`src/devops_cli/github/check_verdict.py:360-374`).
- The verdict reads the check runs of the head through the session with
  `_fetch_check_runs_from_rest` (`src/devops_cli/github/check_verdict.py:309-332`), which returns
  items of `PRCheckItem` (`src/devops_cli/github/check_verdict.py:71-78`) and so keeps no `app`.
- The repository already reads the approval count of the rules of a branch: `requires_review` is
  true when a rule holds `required_approving_review_count` of 1 or more
  (`src/devops_cli/roadmap/project_review/readiness.py:870-875`).
- The live rules of `main`, read with `gh api repos/dan-petty/devops-cli/rules/branches/main`,
  hold:

```json
{"type": "code_scanning",
 "parameters": {"code_scanning_tools": [
   {"tool": "CodeQL", "security_alerts_threshold": "medium_or_higher", "alerts_threshold": "errors_and_warnings"}]},
 "ruleset_source_type": "Repository", "ruleset_source": "dan-petty/devops-cli", "ruleset_id": 1}
{"type": "pull_request",
 "parameters": {"required_approving_review_count": 0, "dismiss_stale_reviews_on_push": false, ...}}
```

- The check runs of the head `6522c909175327aeaab5dd6ae34917d35afa4d10` of pull request #10989 of
  this repository, read with `gh api
  repos/dan-petty/devops-cli/commits/6522c909175327aeaab5dd6ae34917d35afa4d10/check-runs`, hold the
  names `CodeQL` and `Trivy` with `app.slug` `github-advanced-security`, beside `Analyze (python)`,
  `Analyze (javascript-typescript)` and `Analyze (actions)` with `app.slug` `github-actions`.
- The monitor's review gate adds the approval blocker when `require_reviews` is on and the review
  decision is not `APPROVED`, with no read of the rules
  (`src/devops_cli/github/pr_monitor.py:528-534`).
- `devops pr ready` prints the message "already marked ready for review" and returns 0 for a pull
  request that is not a draft, before any verdict (`src/devops_cli/commands/pr.py:1656-1659`).

## Goals / Non-Goals

**Goals:**

- The verdict names each tool of a `code_scanning` rule that has no result on the head, and gives
  the fix in the blocker itself.
- The monitor names the review approval only when the rules of the base branch require one.
- One read of the rules per verdict, shared by the code scanning judge, the no-check exemption and
  the monitor's review gate.

**Non-Goals:**

- The `resolve_review_decision` rule of two distinct clean approvals on the head (#9793) and the
  `--require-reviews` option: the change reads the rules of the base branch, it does not replace
  that gate.
- The code scanning analyses endpoint (`repos/<owner>/<repo>/code-scanning/analyses`): the check
  runs of the head answer the question with the read the verdict already makes.
- `devops pr merge`, the Service rows and the rulesets of the repository.
- A check that `required_status_checks` names: `gh pr checks` reports it already.

## Decisions

### D1. One read of the rules into `BranchRules`

`src/devops_cli/github/check_verdict.py` gains a frozen `BranchRules` with `required_checks`
(`frozenset[str]`), `required_approvals` (`int`) and `code_scanning_tools` (`tuple[str, ...]`,
sorted, one entry per tool). `read_branch_rules(session, repository, branch)` reads the pages of
`/repos/{repository}/rules/branches/{branch}` once and fills the three fields: the `context` of each
`required_status_checks` rule as today, `max` of the `required_approving_review_count` of the
`pull_request` rules (0 when the rules hold none or omit the field), and the `tool` of each entry of
`code_scanning_tools` of each `code_scanning` rule. `read_required_check_names` keeps its signature
and returns `read_branch_rules(...).required_checks`; its callers
(`src/devops_cli/github/merge_readiness.py:305`, `src/devops_cli/github/branch_update.py:109`,
`src/devops_cli/roadmap/incident.py:864`) are unchanged.

`assess_merge_readiness` reads the rules once, before `_judge_checks`, keeps them on the verdict
(`MergeReadiness.branch_rules`, `None` when the read failed) and passes them to `_judge_checks`,
which takes them in place of its own call of `_requires_no_check`.

- Chosen: one read per verdict, held on the verdict. The monitor needs the approval count and the
  verdict needs the tools, and a second read in `pr_monitor.py` would read the same answer twice
  per poll.
- Rejected: reading the rules only when the head reports no check, as `_requires_no_check` does
  (`src/devops_cli/github/merge_readiness.py:351`). A repository can hold a `code_scanning` rule
  with no `required_status_checks` rule, and the head of #10971 reported 22 passed checks and 4
  skipped (issue #10974), so that path names no tool.
- Rejected: a read of the rules in each command. `devops pr monitor`, `devops pr ready`,
  `check-readiness` and `merge-check` all read the one verdict; a second owner of the answer would
  let them disagree.

### D2. A tool's result is a check run of the app `github-advanced-security` named after the tool

`read_code_scanning_result_tools(owner, repo_name, head_sha, *, session=None)` returns an empty set
with an unread reason when `head_sha` is empty (as `read_check_runs` does at
`src/devops_cli/github/check_verdict.py:350-351`). Otherwise it reads the pages of
`/repos/{owner}/{repo}/commits/{head_sha}/check-runs` through the same paginating read as
`_fetch_check_runs_from_rest` (`src/devops_cli/github/check_verdict.py:309-332`, one helper shared
by both) and keeps the `name` of each check run whose `(run.get("app") or {}).get("slug")` is
`github-advanced-security`, with the reason of a page that fails. `missing_code_scanning_tools(required, results)` returns the
sorted required tools that are not in the result names.

Sample source: https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch and the capture `gh api repos/dan-petty/devops-cli/commits/6522c909175327aeaab5dd6ae34917d35afa4d10/check-runs`.

The capture in Context holds the check run `CodeQL` of the app `github-advanced-security` beside
the Actions jobs `Analyze (python)` and `Analyze (javascript-typescript)`, and the docs state that
the check that holds the results of code scanning shows the results for each analysis tool
separately. The first tests build the samples of Context:
`test_read_branch_rules_answers_the_checks_the_approvals_and_the_code_scanning_tools` routes the
rules of the first capture, and
`test_read_code_scanning_result_tools_keeps_the_names_of_the_advanced_security_app` routes the check
runs of the second.

- Chosen: the app slug and the name. `github/repository.yaml:58-63` writes the rule with
  `code_scanning_tools` and the tool `CodeQL`, and the live rules read answers the same parameter
  (Context).
- Rejected: matching the name alone. An Actions job named `CodeQL` that runs the tool without
  uploading a result would read as a result; the capture shows every Actions job of the head under
  the app `github-actions`.
- Rejected: matching the job names `Analyze (<language>)` of the CodeQL workflow, as the body of
  issue #10974 names them. They name a language and no tool, so the rule would be CodeQL's alone,
  and a repository with the CodeQL workflow would still name its tool absent when the workflow's
  job names change.

### D3. The blocker lives in the verdict

`_judge_code_scanning` runs in `assess_merge_readiness` after `_judge_checks` and adds one
`BlockerKind.CODE_SCANNING` blocker per missing tool, from
`MESSAGES.pr.code_scanning_absent`: "PR #<n> has no code scanning result from the required tool
<tool> for its head. Push a new head, with an empty commit or an amended commit, to start the run
of <tool>." The text names the tool and the fix, so each command prints it without its own
wording.

- Chosen: the verdict. `devops pr check-readiness` and `devops pr merge-check` then name the
  blocker too, and `devops pr ready` refuses the draft through the loop over `verdict.blocking`
  (`src/devops_cli/commands/pr.py:1559-1567`) with no new branch.
- Rejected: the blocker in `pr_monitor.py` alone, as the review gate is
  (`src/devops_cli/github/pr_monitor.py:507-535`). `devops pr ready` reads no review gate, and
  acceptance criterion 2 asks both commands for the same blocker.
- Rejected: a blocker for a tool whose result check run exists but has not passed. `gh pr checks`
  lists that check and `_judge_checks` blocks a failed or running one
  (`src/devops_cli/github/merge_readiness.py:340-366`), so a second blocker would name one fact
  twice.

### D4. Two blocker kinds, no new exit code

`BlockerKind` (`src/devops_cli/github/merge_readiness.py:98-116`) gains `CODE_SCANNING =
"code_scanning"` and `CODE_SCANNING_UNREAD = "code_scanning_unread"`. `CODE_SCANNING` joins no kind
set: the monitor exits 2 for a blocker that is no failed check (`_settled_result`,
`src/devops_cli/github/pr_monitor.py:634-640`), `pr ready` and `check-readiness` exit 1.
`CODE_SCANNING_UNREAD` joins `CHECK_FAILURE_KINDS` and `READ_FAILURE_KINDS`
(`src/devops_cli/github/merge_readiness.py:119-129`), as `CHECKS_UNREAD` does, so the monitor
exits 1 for a read that failed and `pr ready` does not wait on it.

- Chosen: a read of the check runs that fails blocks with `MESSAGES.pr.code_scanning_unread`. A
  failed read is no proof that the tool has a result, and the monitor would otherwise pass a
  blocked pull request.
- Rejected: reusing `CHECKS_UNREAD`. That blocker names `gh pr checks`, and a pull request whose
  `gh pr checks` read passes can still have a failed read of the check runs by the session.
- Rejected: a blocker for a read of the rules that fails. The failed read names no tool, and the
  check and review paths already fail closed (`_requires_no_check`,
  `src/devops_cli/github/merge_readiness.py:299-307`).

### D5. The monitor reads the approval count from the verdict's rules

`_review_blockers` (`src/devops_cli/github/pr_monitor.py:507-535`) takes `required_approvals: int
| None`, from `verdict.branch_rules.required_approvals` or `None` when the verdict holds no rules.
It names the approval when `required_approvals` is `None` or 1 or more; at 0 it names none.
`resolve_review_decision` (`src/devops_cli/github/pr_monitor.py:479-504`) and the blocker for a
review that requests changes stay as they are.

- Chosen: `None` for unread rules, so a failed read keeps the blocker the monitor names today. The
  rules of `main` set `required_approving_review_count: 0` (`github/repository.yaml:43`), which is
  the false reason that issue #10974 records for pull request #10971, closed.
- Rejected: dropping the review gate. `--require-reviews` stays the way to ask for two clean
  approvals of the head (#9793), and the rules of another repository can require an approval.
- Rejected: reading the rules a second time in `get_pr_monitoring_status`
  (`src/devops_cli/github/pr_monitor.py:565-572`). The verdict holds the answer already.

### D6. `pr ready` names an absent result on a pull request that is already ready

`merge_readiness.py` gains `code_scanning_blockers(pr_data, owner, repo_name, pr_num, *,
session=None)`, which returns `()` immediately when `pr_data.get("merged") is True`, and otherwise
runs `_judge_code_scanning` alone on a fresh `_Verdict` and returns its
blockers. `ready_pr` calls it where it now returns after "already marked ready for review"
(`src/devops_cli/commands/pr.py:1656-1659`), prints each blocker as an error and exits 1.

- Chosen: the same blocker on both sides of the ready transition, so acceptance criterion 2 holds
  for a draft and for a ready pull request.
- Rejected: judging the whole verdict there. `devops pr ready` judges the draft readiness and the
  checks before the transition; a second full verdict after it would read the threads, the files
  and the review records to name a blocker the command no longer acts on.

### D7. The message states the fix in the words of the issue

`MESSAGES.pr.code_scanning_absent` and `MESSAGES.pr.code_scanning_unread` sit beside
`readiness_no_ci` (`src/devops_cli/lang/en/messages.py:2110-2113`). The docstrings of `pr monitor`
and `pr ready` state the new blocker and that the review approval is named only when the rules
require one; `uv run devops docs generate` rewrites `docs/commands/pr.md` from them.

- Rejected: an advisory instead of a blocker. GitHub refuses the merge, so the pull request is not
  ready; an advisory would let `devops pr ready` mark it ready.

## Risks / Trade-offs

- The result check run appears after the analysis job ends, so a poll in the gap names the absent
  result → the monitor waits while any check runs and for `--settle-timeout`, and a later run of
  `devops pr monitor` names nothing once the check exists. The fix in the message, a new head,
  starts the run in either case.
- An analysis job that fails leaves no result check run: the monitor names the failed check and
  the absent result → the fix of the failed check comes first, and the second blocker stays true
  of the head.
- Each verdict now reads the rules of the base branch once and, when the rules hold a
  `code_scanning` rule, the check runs of the head once. Both are one paginated read beside the
  reads the verdict already makes (`src/devops_cli/github/merge_readiness.py:804-809`).
- A repository whose rules require a tool that uploads its result under another name than the tool
  names that tool absent → the blocker names the tool, so the owner sees the mismatch. A private
  repository on a plan without rulesets answers 403 to the rules read and gets no blocker.

## Open Questions

- Whether a third-party tool can upload a result whose check run name differs from the `tool` of
  the `code_scanning` rule: the capture shows `CodeQL` and `Trivy` named after their tools, and no
  other tool is in this checkout. A repository that needs it can read
  `repos/<owner>/<repo>/code-scanning/analyses`, which names the tool in each analysis.

## Rejected alternatives

- Reading the code scanning analyses of the head
  (`repos/<owner>/<repo>/code-scanning/analyses?ref=<head>`) instead of the check runs: it names
  the tool in each analysis, but the endpoint needs the `security_events` scope
  (https://docs.github.com/en/rest/code-scanning/code-scanning#list-code-scanning-analyses-for-a-repository),
  and the GitHub App token of the Service holds `checks: read` and no `statuses`
  (`src/devops_cli/github/check_verdict.py:345-348`).
- Naming the absent tool from the check items of `gh pr checks` (D2): the items keep the workflow
  name and no app (`src/devops_cli/github/check_verdict.py:71-78`), so an Actions job named after a
  tool would read as its result.
- A read of the rules per command (D1), a blocker in `pr_monitor.py` alone (D3), a reused
  `CHECKS_UNREAD` kind (D4) and an advisory in place of a blocker (D7).
