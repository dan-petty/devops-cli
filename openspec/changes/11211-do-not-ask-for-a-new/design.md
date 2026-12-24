# Design: #11211

## Context

- `ready_pr` reads the pull request, prints `MESSAGES.pr.pr_already_ready` and calls `_refuse_code_scanning_blockers` when the pull request is not a draft, then returns (`src/devops_cli/commands/pr.py:1675-1679`). `_refuse_code_scanning_blockers` prints each blocker of `code_scanning_blockers` and exits 1 (`:1588-1599`), and `code_scanning_blockers` reads the rules of the base branch and the check runs of the head (`src/devops_cli/github/merge_readiness.py:864-886`).
- The draft path builds the merge-readiness verdict (`src/devops_cli/commands/pr.py:1536-1538`) and passes its `checks` to `read_draft`. `draft_readiness` then calls `_judge_checks` (`src/devops_cli/roadmap/implement/implement_pull.py:240-252,267-270`), which answers `Answer.WAIT` with `A check runs: {name}.` when `CheckVerdictSummary.exit_code` is 8, and `_validate_pr_ready` prints that reason and exits 8 (`src/devops_cli/commands/pr.py:1554-1560`).
- `read_pr_checks` runs `gh pr checks <n> --json name,state,bucket,workflow,link --repo <owner>/<name>` and returns a `CheckVerdictSummary` (`src/devops_cli/github/check_verdict.py:511-539`). `exit_code` is 8 when a check of the head has the bucket `pending` and no check failed, was cancelled or is unread; one such check gives 1 first (`:112-128`). `pending_count` counts the pending checks alone (`:95-97`). `gh pr checks` answers exit 1 with `no checks reported` for a head with no check, which reads as one pending stand-in item (`:522-531,132-141`).
- The merge-readiness verdict names a pending check as `PR #<n> has <k> check(s) still running: <names>.` (`src/devops_cli/github/merge_readiness.py:375`).
- The fakes of pull request 335 are in `tests/commands/test_pr.py`: the `_GitHub` fixture (`:123-199`), `_check` (`:66-68`), `_ready` (`:533-536`), the draft pending-check test (`:1051-1065`) and the already-ready test (`:1068-1083`).

## Goals / Non-Goals

**Goals:**

- An already ready pull request whose head holds a pending check exits 8, names the running check, and prints no instruction to push a new head. This is also true when another check of the head failed.
- The draft path and the ready path report the pending check from one function and with one text.
- An already ready pull request with a code scanning rule, no result and no pending check keeps exit 1 and the blocker.

**Non-Goals:**

- Change what the ready path does with a failed check when no check of the head is pending, or with a check read that fails.
- Judge the review threads, the review records, the item grounding, the defects or the mergeability of an already ready pull request.
- Treat the `no checks reported` stand-in as a running check, or read the rules of the base branch on the ready path to decide whether a head with no check has a check to expect.

## Decisions

- **Read the checks on the already-ready path only, before the code scanning blockers.** Add `_wait_while_check_runs(pr_data: dict[str, Any], owner: str, repo_name: str, number: int) -> None` in `src/devops_cli/commands/pr.py` and call it between `print_info(MESSAGES.pr.pr_already_ready...)` and `_refuse_code_scanning_blockers` (`:1676-1678`). It returns when `pr_data.get("merged") is True`, as `code_scanning_blockers` does (`src/devops_cli/github/merge_readiness.py:881-882`). Else it reads `read_pr_checks(number, f"{owner}/{repo_name}", runner=run_gh)`, returns when `checks.reports_nothing` or when `checks.pending_count` is 0, prints `running_check_text(checks)` with `print_error(..., safe=True)` and raises `typer.Exit(8)`. Import `read_pr_checks` at the top of `src/devops_cli/commands/pr.py` beside the `merge_readiness` imports (`:54-65`), and import `running_check_text` inside the helper, as `_validate_pr_ready` imports from the same module (`:1539`). The draft path and its checks stay as they are.
- **Decide on the pending checks, not on the combined answer.** `_judge_checks` gives `Answer.WAIT` only when `exit_code` is 8, and one failed check makes `exit_code` 1 while CodeQL still runs. A helper that waits only for `Answer.WAIT` thus prints `Push a new head` for the head [Lint: fail, Analyze (python): pending], which is the fault of #11211. A lint check that fails while CodeQL runs is a common state. The helper therefore reads `pending_count`. When the last check ends, a head with a failed check and no pending check keeps today's course: the code scanning blockers answer.
- **Share the text of the draft path instead of a copy of it.** Move the pending branch of `_judge_checks` (`src/devops_cli/roadmap/implement/implement_pull.py:245-251`) into the public function `running_check_text(checks: CheckVerdictSummary) -> str` of the same module, and call it from `_judge_checks`. It gives `A check runs: {name}.` for the first pending check, or `A check runs.` for one with no name, from `MESSAGES.roadmap.draft_check_runs` and `draft_check_runs_unnamed` (`src/devops_cli/lang/en/messages.py:3935-3936`). The answers of the draft path do not change. No new language message is needed.
- **Limit the present requirement in the same delta.** `pr ready names an absent code scanning result` (`openspec/specs/pr-merge-readiness/spec.md:689-701`) asks for exit 1 on each already ready pull request with an absent result. The delta changes it to a head with no running check, because the main spec would else hold two opposite rules for one state.
- **Leave the `no checks reported` stand-in to the code scanning answer.** The guard `CheckVerdictSummary.reports_nothing` (`src/devops_cli/github/check_verdict.py:132-135`) keeps the existing requirement `pr ready names an absent code scanning result` (`openspec/specs/pr-merge-readiness/spec.md:692-701`) true for a head with no check, and stops the command from printing `A check runs: no checks reported.` The ready path reads no rule of the base branch, so it cannot tell whether a head with no check has a check to expect.
- **Add the tests beside the existing already-ready test in `tests/commands/test_pr.py`.** The `_GitHub` fixture answers `gh pr checks` through `checks()` and the rules and the head check runs through `code_scanning()` (`:123-199`), and both sibling tests are in the same file (`:1051-1083`). The file's module docstring already owns `pr ready` (`:1-8`). A new file `tests/commands/test_pr_ready.py` would either import from `tests/commands/test_pr.py`, which `docs/TESTING.md:107` forbids, or copy the fixture and move it to `tests/support/` for one test.
- **Name the new docstring sentence in `ready_pr` and regenerate the documents.** The docstring says that on a pull request that is already ready, a running check ends the command with exit 8 and the check name, and that the code scanning blockers answer otherwise (`src/devops_cli/commands/pr.py:1636-1650`). `uv run devops docs generate` rewrites `docs/commands/pr.md` and `docs/MCP_TOOLS.md` from the command tree.

## Rejected alternatives

- **Call `assess_merge_readiness` on the already-ready path.** The verdict reads the rules, the threads, the review records and the closing items (`src/devops_cli/github/merge_readiness.py:851`), so an already ready pull request would then exit 1 on an open review thread, an unticked task group or a failed check, which this issue does not ask for; its pending message is also `PR #<n> has <k> check(s) still running: <names>.` (`:375`), not the draft text. Rejected.
- **Read the checks after the code scanning blockers.** The scratch test of this tree shows the fault remains: exit 1 and `Push a new head, with an empty commit or an amended commit, to start the run of CodeQL.` while `Analyze (python)` is pending. Rejected.
- **Treat the `no checks reported` stand-in as a running check.** It would print `A check runs: no checks reported.` and turn the existing already-ready code scanning test (`tests/commands/test_pr.py:1068-1083`) from exit 1 to exit 8 for a head that reports no check, without the rules that decide whether a check is expected (`src/devops_cli/github/check_verdict.py:132-141`). Rejected.
- **Make `_judge_checks` public and wait for its `Answer.WAIT`.** It answers `Answer.REFUSE` for a head with a failed check and a running check, so the push-new-head text stays for that head. Rejected.
- **Duplicate the pending-check text in `src/devops_cli/commands/pr.py` instead of a shared `running_check_text`.** Two places would choose the name of the running check and hold both messages of `src/devops_cli/lang/en/messages.py:3935-3936`. Rejected.
- **Add the test in a new `tests/commands/test_pr_ready.py`.** The `_GitHub` fake, `_check` and `_ready` live in `tests/commands/test_pr.py` (`:66-68,123-199,533-536`), and `docs/TESTING.md:107` forbids a test file that imports from another test file. Rejected.

## Risks / Trade-offs

- An already ready pull request now makes one more `gh pr checks` request per `devops pr ready` run, after the read of the pull request. It is one read of the head that the code scanning blocker reads as well.
- A failed check on a head with no pending check, or a check read that fails, still reaches the code scanning answer. This change widens the ready path for a pending check alone.
- The command names only the running check of a head that also has a failed check. `devops pr checks <n>` lists the failed one, and the next run of `devops pr ready` after the last check ends gives the code scanning answer.

## Open Questions

- Should a failed check on a head with no pending check, or a check read that fails, of an already ready pull request also end `devops pr ready` before the code scanning blockers, with exit 1 as the draft path does? This change keeps the current answer for that state.
- Should the ready path read the rules of the base branch to decide that a head with no check has no check to expect, as the draft path does through `MergeReadiness.no_ci` (`src/devops_cli/github/merge_readiness.py:365-379`)? This change keeps the code scanning answer for a head that reports no check.
