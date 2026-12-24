# Design

## Context

See `proposal.md` - Why. The current state that shapes the approach:

- `_get_repo_prs` (`src/devops_cli/commands/gh.py:262-271`) calls `run_gh(audit_labels_args(...), check=False, quiet=True)`. It returns `[]` unless the exit status is 0, stdout is non-empty and JSON decodes; it does not check that the decoded value is a list.
- `_fetch_merged_prs_payload` (`src/devops_cli/commands/pr.py:2321-2331`) calls `run_gh(merged_prs_payload_args(...), check=False)`. It returns `[]` on a non-zero exit, empty stdout, JSON decode failure, or JSON that is not a list.
- `audit_labels` (`src/devops_cli/commands/gh.py:405-429`) turns an empty finding list into the compliance line and exit 0 at `gh.py:424-426`.
- `_audit_all_defect_prs` (`src/devops_cli/commands/pr.py:2446-2468`) turns an empty audit list into the no-defect line and exit 0 at `pr.py:2464-2466`, before any `--fail-on-missing` check.
- `GitHubUnreadError` is the project error for a GitHub answer that could not be read, including a body that does not decode (`src/devops_cli/exceptions/git.py:221-241`).
- `DevOpsCLIError.__init__` masks the message with `mask_secrets` (`src/devops_cli/exceptions/base.py:50-63`) and bounds detail strings (`base.py:23-29`, `:60-63`).
- The exit seam prints `exc.message` with `safe=True` and exits with `exc.exit_code` (`src/devops_cli/core/cli.py:593-604`; `src/devops_cli/main.py:143-161`, `:444-446`).
- `src/devops_cli/commands/pr.py:39` already imports `GitHubUnreadError`; `src/devops_cli/commands/gh.py:55` imports `GitHubOperationError` and `GitHubRateLimitError` and needs `GitHubUnreadError` added.

Sample source: `gh pr list --json number,title,labels` returns a JSON array of objects, as documented at https://cli.github.com/manual/gh_pr_list; the first tests answer a valid JSON list and a failed process.

## Goals / Non-Goals

**Goals:**

- Both named pull-request readers raise `GitHubUnreadError` for a failed request, invalid JSON, or non-list JSON and return only a list on success.
- Both commands exit 1 with GitHub's masked error text on a failed read.
- A valid empty JSON list `[]` still passes both commands.

**Non-Goals:**

- `_get_repo_labels` (`src/devops_cli/commands/gh.py:225-234`) and `_fetch_pr_view_payload` (`src/devops_cli/commands/pr.py:2305-2319`) keep their current behavior; the issue names only the two pull-request list readers.
- No change to dry-run plans, the `--pr` single-pull-request audit, or the arguments of `gh pr list`.

## Decisions

### Each reader raises `GitHubUnreadError` and the exit seam reports it

Each helper raises `GitHubUnreadError` with an operation name, a message that names the audit, and a reason. `_get_repo_prs` uses operation `"gh_label_audit_pull_request_list"` and message `GitHub gave no readable pull-request list for the label audit: <reason>`. `_fetch_merged_prs_payload` uses operation `"gh_pr_hardening_report_pull_request_list"` and message `GitHub gave no readable pull-request list for the hardening report: <reason>`.

The reason is:

- for a non-zero exit: `res.stderr.strip()` when it is non-empty, else `gh exited with status <returncode>`;
- for exit 0 with empty or non-JSON stdout, or a decoded value that is not a list: `the answer is not a JSON list`.

Pass `{"stderr": res.stderr}` in `details`. Do not slice details by hand: `DevOpsCLIError` masks and bounds each detail string (`src/devops_cli/exceptions/base.py:23-29`, `:60-63`). The error constructor masks the full message with `mask_secrets` (`base.py:56-58`), so token-shaped text in GitHub stderr reaches the terminal only in masked form. The helper does not print and the command does not catch the error; the exit seam prints the message once and exits with `GitHubUnreadError.exit_code` 1 (`src/devops_cli/core/cli.py:600-604`).

A command invoked through its app or through `devops` reaches the same exit seam (`src/devops_cli/core/cli.py:593-604`); the label audit tests invoke `gh_app` directly (`tests/commands/test_github_milestones.py:97`) and the hardening report tests invoke `devops` (`tests/commands/test_pr_hardening_report.py:137`).

### Accept only a JSON list, including `[]`

Both functions require exit status 0, non-empty stdout, a successful `json.loads`, and `isinstance(data, list)`. A valid empty list `[]` returns `[]`; `audit_repository_labels([])` finds no findings so `audit_labels` prints its compliance line (`src/devops_cli/commands/gh.py:424-426`), and `_audit_all_defect_prs([])` prints its no-defect line before the `--fail-on-missing` check (`src/devops_cli/commands/pr.py:2464-2466`). Invalid JSON, empty stdout, and JSON of another type raise the same `GitHubUnreadError` as a failed request.

`_get_repo_prs` imports `cast` and returns `cast(list[dict[str, Any]], data)` after the type check; `_fetch_merged_prs_payload` already returns `cast(list[dict[str, Any]], data)` at `src/devops_cli/commands/pr.py:2329`.

## Rejected alternatives

- **Keep returning `[]` and signal failure through a separate flag or sentinel to each command.** The issue acceptance requires both functions to raise a project error, and the command-error-exit spec requires command modules not to report a `DevOpsCLIError` themselves (`openspec/specs/command-error-exit/spec.md`, requirement "Every command passes through the exit seam"); the exit seam at `src/devops_cli/core/cli.py:593-604` already handles a raised `DevOpsCLIError`.
- **Raise `GitHubOperationError` instead of `GitHubUnreadError`.** `GitHubUnreadError` is defined for an answer that could not be read, including a body that does not decode (`src/devops_cli/exceptions/git.py:221-226`), and existing GitHub readers use it for an unreadable answer (`src/devops_cli/roadmap/pr_verdict.py:379-390`).
- **Catch `GitHubUnreadError` in each command, print the error, and raise `typer.Exit(1)`.** The command-error-exit spec forbids command modules from reporting a `DevOpsCLIError` themselves, and the one exit seam already prints the masked message and uses the error's exit code (`src/devops_cli/core/cli.py:593-604`).
- **Treat empty stdout with exit 0 as an empty list.** The issue acceptance requires a project error when the answer is not a JSON list; only the valid JSON list `[]` is an empty result. The current code collapses empty stdout and invalid JSON into `[]` at `src/devops_cli/commands/gh.py:267-271`.

## Risks / Trade-offs

- A `gh` answer with exit 0 and no stdout now fails instead of passing. Mitigation: the contract accepts only a JSON list, and the tests cover `[]` as the valid empty answer.
- The error message quotes GitHub stderr, which can hold a credential. Mitigation: `DevOpsCLIError.__init__` masks the message with `mask_secrets` (`src/devops_cli/exceptions/base.py:56-58`), the exit seam prints with `safe=True` (`src/devops_cli/core/cli.py:600-604`), and tests assert that the raw token-shaped value is absent and its masked form is present.
- The message can be long when GitHub prints a multi-line error. Mitigation: the reason uses the stripped stderr text, and `details` holds the raw stderr under the base class's length bound (`src/devops_cli/exceptions/base.py:23-29`).
