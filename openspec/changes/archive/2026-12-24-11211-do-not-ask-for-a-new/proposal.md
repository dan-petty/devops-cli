# Proposal: #11211

## Why

`devops pr ready <number>` on a pull request that is already ready reads the code scanning blockers and nothing else (`src/devops_cli/commands/pr.py:1675-1679`), so it never reads the state of the checks of the head. A scratch test of this tree with a `code_scanning` rule for the tool CodeQL, no result of the tool on the head and the check `Analyze (python)` in progress gave exit 1 and the blocker text `Push a new head, with an empty commit or an amended commit, to start the run of CodeQL.`, although a check was still running; the only `gh` call of that run was the read of the pull request. The same head as a draft gives exit 8 and `A check runs: Analyze (python).` (#11211). A new head starts each check again, so the instruction to push one costs another full CI run.

The fix of the same fault in the readiness path (#10974, closed; pull request #11016, merged) added `_refuse_code_scanning_blockers` to the ready path and does not read the check state there.

## What Changes

- `devops pr ready` on an already ready pull request reads the checks of the head before it reads the code scanning blockers. While a check of the head is pending, it prints `A check runs: <name>.` and exits 8, also when another check of the head failed, and it prints no code scanning blocker and no instruction to push a new head.
- When the read of the checks fails, it prints the reason of the failed read and exits 1, as the draft path does, and it prints no instruction to push a new head: a check can still run.
- A head that reports no check keeps the code scanning answer: the pending stand-in `no checks reported` of `gh pr checks` (`CheckVerdictSummary.reports_nothing`, `src/devops_cli/github/check_verdict.py:132-135`) is not a running check.
- The pending-check message and the choice of the check name come from one function: the pending branch of `_judge_checks` (`src/devops_cli/roadmap/implement/implement_pull.py:240-252`) becomes the public function `running_check_text`, and `_judge_checks` and the new ready-path helper call it, so the draft path and the ready path report the same text.
- A merged pull request reads no check, because nothing waits for it. `code_scanning_blockers` already returns no blocker for one.
- The docstring of `devops pr ready` states the behavior for an already ready pull request, and `uv run devops docs generate` rewrites `docs/commands/pr.md`, `docs/commands/gh.md` and `docs/MCP_TOOLS.md`. The snapshot of the MCP tool listing (`tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`) holds the same text and changes with it.
- A test in `tests/commands/test_pr.py` covers an already ready pull request with a `code_scanning` rule for CodeQL and a running check, the same head with one more check that failed, a head whose checks cannot be read, a head that reports no check, and a merged pull request with a running check.
- The message and the exit code of `devops pr ready` on an already ready pull request change, which a consumer observes, so the change carries a spec delta on `pr-merge-readiness`, which also limits the exit 1 of `pr ready names an absent code scanning result` to a head with no running check, and limits four requirements to a draft for `devops pr ready`: the exit codes of the verdict, a repository with no CI, the checks that the base branch requires, and the question to `draft_readiness`. The delta also corrects the exit codes of a draft, which three requirements state wrongly since #10395: the exit codes of the verdict, an unfinished step before the merge, and a `Refs` footer line. It fits one pull request.

## Capabilities

### Modified Capabilities

- `pr-merge-readiness`: `devops pr ready` on an already ready pull request reads the check state of the head before the code scanning blockers, exits 8 while a check runs and exits 1 when it cannot read the checks.

## Impact

- Source: `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/implement/implement_pull.py`.
- Tests: `tests/commands/test_pr.py`, and the snapshot `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.
- Documents: `docs/commands/pr.md`, `docs/commands/gh.md` and `docs/MCP_TOOLS.md`, which `devops docs generate` writes from the command tree.
- No command, option, setting, manifest, workflow or dependency changes. An already ready pull request makes one more `gh pr checks` request.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `01c0cf355` of this checkout, Python 3.15.3 (`uv 0.13.15`, `uv sync --all-groups --all-extras`):

- `ready_pr` prints `MESSAGES.pr.pr_already_ready` and then calls `_refuse_code_scanning_blockers`, which calls `code_scanning_blockers` alone (`src/devops_cli/commands/pr.py:1675-1679,1588-1599`). `read_pr_checks` is not called on that path.
- A scratch test appended to `tests/commands/test_pr.py` (reverted after the run) configured the `github` fixture with `github.checks(_check("Analyze (python)", state="IN_PROGRESS", bucket="pending"))` and `github.code_scanning("CodeQL")`, ran `devops pr ready 335 --repo dan-petty/devops-cli` and got exit `1` with the output `PR #335 is already marked ready for review. PR #335 has no code scanning result from the required tool CodeQL for its head. Push a new head, with an empty commit or an amended commit, to start the run of CodeQL.` The recorded `gh` argv list held one call, `('gh', 'api', 'repos/dan-petty/devops-cli/pulls/335')`; no `gh pr checks` call ran. `uv run pytest -n 0 -q -s tests/commands/test_pr.py -k zz_probe` gave `1 passed`.
- The draft path reports the running check and exit 8 for the same head: `test_pr_ready_waits_when_checks_are_pending_with_a_code_scanning_rule` (`tests/commands/test_pr.py:1051-1065`) passes on this tree, `_validate_pr_ready` prints `readiness.reason` and exits 8 (`src/devops_cli/commands/pr.py:1554-1560`), and `_judge_checks` builds that reason as `A check runs: {name}.` (`src/devops_cli/roadmap/implement/implement_pull.py:240-252`, `src/devops_cli/lang/en/messages.py:3935-3936`).
- `uv run pytest -n 4 -q tests/commands/test_pr.py -k "already_ready or code_scanning"` gave `7 passed`, which keeps the existing already-ready code scanning test `test_pr_ready_names_an_absent_code_scanning_result_of_a_pull_request_already_ready` (`tests/commands/test_pr.py:1068-1083`) as the behavior a head with no pending check keeps.
- The issue names the head `619d7927c` of the readiness fix; that revision is not an object of this checkout (`git cat-file -e 619d7927c` prints `fatal: Not a valid object name`, and `git rev-parse --is-shallow-repository` prints `false`). The merged fix is commit `89a2307ee` (pull request #11016, merged), which added `_refuse_code_scanning_blockers` and its one call on the ready path, so the fault is still in the tree.
- `openspec/specs/pr-merge-readiness/spec.md` holds 58 requirements (`grep -c "^### Requirement:"`), below the limit of 80 requirements of `openspec/config.yaml`.

## Existing Tool Considered

The alternatives check of 2026-12-23 in the issue body records verdict `none` and names no tool. The need is a fix in the project's own CLI, and the pieces exist: `read_pr_checks` reads the check state of the head through `gh pr checks` (`src/devops_cli/github/check_verdict.py:511-539`), and `_judge_checks` already turns a pending check into the message (`src/devops_cli/roadmap/implement/implement_pull.py:240-252`). The change uses both and adds no dependency. Cost to build, keep and fix: about 1,000-2,000 tokens and under 1 hour, for one helper of about 10 lines, one function that moves out of `_judge_checks`, and five tests. Internal code deleted: none.
