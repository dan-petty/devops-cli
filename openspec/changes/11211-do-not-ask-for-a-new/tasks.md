# Tasks

## 1. Read the checks of an already ready pull request before the code scanning blockers

Kind: behavior. Reads: `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `src/devops_cli/github/check_verdict.py`, `tests/commands/test_pr.py`. Changes: `src/devops_cli/commands/pr.py`, `src/devops_cli/roadmap/implement/implement_pull.py`, `tests/commands/test_pr.py`.

- [ ] 1.1 Write two failing tests in `tests/commands/test_pr.py` beside `test_pr_ready_names_an_absent_code_scanning_result_of_a_pull_request_already_ready` (`:1068-1083`). `test_pr_ready_exits_while_a_check_of_a_pull_request_already_ready_runs` sets `github.checks(_check("Analyze (python)", state="IN_PROGRESS", bucket="pending"))` and `github.code_scanning("CodeQL")`, runs `_ready(cli)`, and asserts that the exit code is 8, that `_readied(github)` is False, that the output holds `already marked ready for review` and `A check runs: Analyze (python).`, and that it holds neither `no code scanning result` nor `Push a new head`. `test_pr_ready_keeps_the_code_scanning_blocker_of_a_pull_request_already_ready_with_no_check` sets `github.checks()` (gh answers `no checks reported`) and `github.code_scanning("CodeQL")`, and asserts that the exit code is 1, that `_readied(github)` is False, and that the output holds `no code scanning result from the required tool CodeQL`. Both fail on this tree: the first gives exit 1 and the push-new-head text.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr.py -k already_ready`
- [ ] 1.2 In `src/devops_cli/roadmap/implement/implement_pull.py`, rename `_judge_checks` to `judge_checks` (`:240-252`) and update its call in `draft_readiness` (`:268`); keep its body and docstring. In `src/devops_cli/commands/pr.py`, import `read_pr_checks` beside the `merge_readiness` imports (`:54-65`), add `_wait_while_check_runs(number, owner, repo_name)` that reads `read_pr_checks(number, f"{owner}/{repo_name}", runner=run_gh)`, returns when `checks.reports_nothing`, imports `Answer` and `judge_checks`, and for an `Answer.WAIT` prints `outcome.reason` with `print_error(..., safe=True)` and raises `typer.Exit(8)`. Call it in `ready_pr` between `print_info(MESSAGES.pr.pr_already_ready...)` and `_refuse_code_scanning_blockers` (`:1676-1678`).
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr.py tests/roadmap/test_roadmap_draft_readiness.py`

## 2. State the ready-path behavior in the command text and its documents

Kind: documents. Reads: `src/devops_cli/commands/pr.py`, `docs/commands/pr.md`, `docs/MCP_TOOLS.md`. Changes: `src/devops_cli/commands/pr.py`, `docs/commands/pr.md`, `docs/MCP_TOOLS.md`.

- [ ] 2.1 In the docstring of `ready_pr` (`src/devops_cli/commands/pr.py:1636-1650`), state that on a pull request that is already ready, the command names the running check and exits 8 while a check of the head is pending, and otherwise names each code scanning blocker and exits 1. In the docstring of `_refuse_code_scanning_blockers` (`:1588-1594`), state that the check state of the head is read before the blockers. Run `uv run devops docs generate` and commit its rewrite of `docs/commands/pr.md` and `docs/MCP_TOOLS.md`.
  - Verification: `$ uv run devops docs check`
- [ ] 2.2 Validate the change artifacts with OpenSpec strict validation.
  - Verification: `$ uv run devops openspec validate 11211-do-not-ask-for-a-new --strict`

## Workflow follow-up

- Pending an agent: after the merge, look for an open pull request of dan-petty/devops-cli that is already ready and whose head reports a running check with `uv run devops pr checks <n>`, run `uv run devops pr ready <n>`, and post one comment on #11211 that names the pull request, the exit status 8 and the check name the output printed; when no such pull request appears within 14 days, the comment says so.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
