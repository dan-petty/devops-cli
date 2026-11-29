# Design

## Decisions
1. **Wait then read via `gh pr checks` without `--required`**: In a confirmed run, `template_row` runs `gh pr checks <number> --repo <repo> --watch --interval 15` with `timeout=_CHECKS_WAIT_SECONDS` (`900.0`). On exit code `124`, it returns `RowState.WAITING` without reaching Row 11's merge. Otherwise, it reads all checks using `read_pr_checks(number, repo)` (omitting `--required` so newly onboarded repos without an existing ruleset still surface failed checks and `SUCCESS`/`SKIPPED` names).
2. **Route Row 11 merge through `RUN pull-merge`**: Replace `pull-auto-merge` in `ROUTES` with `Route("pull-merge", 11, "RUN", "gh pr merge {pull}", RouteOwner.PERSON_LOGIN, ...)`. Calling `writer.run("pull-merge", ..., target=f"gh pr merge {ctx.template_pull}")` ensures `--plan` records `RUN gh pr merge <number>` while executing `gh pr merge <n> --repo <repo> --auto --squash --match-head-commit <head>` only when `--confirm` is active. Keep `pull-ready` (`markPullRequestReadyForReview`).
3. **Retain `push_during_checks` testability**: Keep the Row 11 pre-merge SHA verification against `pull["head"]["sha"]` vs `ctx.template_head` so a push arriving after check read leaves Row 11 `WAITING` without calling `gh pr merge`.

## Rejected alternatives
- **Using `--required` on `gh pr checks`**: Returns exit 1 (`no required checks reported`) before Row 10 creates a ruleset and hides failures on unrequired checks (`AGENTS.md` Rule 5).
- **Skipping `--auto` on `gh pr merge`**: Would merge immediately rather than delegating required-check enforcement to GitHub.
- **Keeping a REST/GraphQL fallback**: Duplicates `gh` and violates #7512's deletion criteria.
