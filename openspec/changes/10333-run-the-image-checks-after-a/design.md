# Design

## Context

See `proposal.md` for motivation. `devops pr update-branch --dispatch-ci` calls `_dispatch_ci_for_head` (`src/devops_cli/commands/pr.py:2186`), which polls the head SHA after `PUT .../update-branch`, then runs `build_dispatch_ci_cmd` (`src/devops_cli/github/branch_update.py:43`) once. The dry-run path calls `plan_update_single_pr` (`src/devops_cli/github/branch_update.py:68`), which lists the same requests as `PlannedRequest` values. `.github/workflows/image.yml` starts only on `pull_request` paths at `.github/workflows/image.yml:11-29`; its `workflow_dispatch` trigger at `:30` has no path filter. A dispatch therefore runs the image jobs on every head unless the command checks the paths filter first.

## Goals / Non-Goals

**Goals:**

- Read the `on.pull_request.paths` filter of `.github/workflows/image.yml` in the target repository at the updated head SHA.
- Dispatch `image.yml` once after a successful `ci.yml` dispatch when a changed file of the pull request matches that filter.
- Keep the dry-run plan in step with the real requests.

**Non-Goals:**

- Change `.github/workflows/image.yml`, `ci.yml` or any workflow trigger.
- Change the required checks of the repository.
- Dispatch `image.yml` for a head that changes no image input or lives in a fork.

## Decisions

### Read the filter from the target repository at the updated head

The check uses the GitHub session's typed client: `get_file_at(target_repo, ".github/workflows/image.yml", head_sha)` (`src/devops_cli/github/client.py:769`) returns the file text or `None` for a 404, and `get_pull_files(target_repo, number)` (`:657`) returns `PullRequestFilePatch` items with `filename`. The path is `f"{CONST_GITHUB_WORKFLOWS_DIR}{CONST_IMAGE_WORKFLOW_FILE}"` using `CONST_GITHUB_WORKFLOWS_DIR` (`src/devops_cli/config/constants.py:4461`) and the new `CONST_IMAGE_WORKFLOW_FILE = "image.yml"` next to `CONST_CI_WORKFLOW_FILE` (`:1715`).

Parse the text with `yaml.safe_load`. Accept the `on` key or the boolean `True` key that PyYAML gives an unquoted `on:` (`src/devops_cli/roadmap/steps/pages_health.py:254-269` shows the same pattern). Read `pull_request.paths`; accept only a list and keep the non-empty strings. A `None` text, a YAML error, a non-mapping or an absent paths list gives an empty tuple, so the check returns false and the command sends no image dispatch.

Match each changed path with `PurePosixPath(path).full_match(pattern)` (Python 3.15; the pattern is also used at `src/devops_cli/roadmap/steps/docs_audit.py:187`). This matches literal paths, `*` within one segment, `**` across segments, `?` for one character and `[]` ranges. It does not model GitHub's `?` and `+` repeat quantifiers or a leading `!` negation. `.github/workflows/image.yml` uses literal paths and `**` only (`yq -r '.on.pull_request.paths[]' .github/workflows/image.yml` gives 18 entries, none with `!` or `+`).

A read error from the session (not a 404) propagates to the caller. The command prints the error with a new message key `update_dispatch_image_unread` in `src/devops_cli/lang/en/messages.py` near `update_dispatch_ci_failed` (`:2130`) and returns `(False, error)`, so the CLI exits 1.

### Dispatch once, after the CI dispatch

Add `build_dispatch_image_cmd(owner_repo, head_ref)` next to `build_dispatch_ci_cmd`. Both call a private `_build_dispatch_workflow_cmd(owner_repo, workflow_file, head_ref)` that builds `[CONST_GH_CLI, "api", "-X", "POST", f"repos/{owner_repo}/actions/workflows/{workflow_file}/dispatches", "-f", f"ref={head_ref}"]`. The existing `build_dispatch_ci_cmd` output stays the same (`tests/commands/test_pr_update.py:381`).

In `_dispatch_ci_for_head` (`src/devops_cli/commands/pr.py:2186`), keep the fork check, the head poll and the `ci.yml` dispatch. After the `ci.yml` dispatch returns 0, read the image inputs with the latest head SHA from the poll. When the check is true, run `build_dispatch_image_cmd(target_repo, head_ref)` once. On success print `MESSAGES.pr.update_dispatch_ci_success` with `workflow=CONST_IMAGE_WORKFLOW_FILE`; on failure print `MESSAGES.pr.update_dispatch_ci_failed` with that workflow and the parsed error and return `(False, error_msg)`. When the check is false or the workflow is absent, return `(True, "dispatched")` with no image dispatch. When the head is unchanged, in a fork or the `ci.yml` dispatch fails, the existing early return runs, so no image read and no image dispatch happen.

### Dry-run plan holds the reads and the conditional image dispatch

In `plan_update_single_pr` (`src/devops_cli/github/branch_update.py:68`), the `dispatch_ci` block appends, after the existing `ci.yml` POST:

1. a GET of `repos/<target_repo>/contents/.github/workflows/image.yml?ref=<head-sha>` with condition `"the head changed, lives in this repository, and the ci.yml dispatch succeeded"`;
2. a GET of `repos/<target_repo>/pulls/<number>/files?per_page=<DEFAULT_GH_REST_PER_PAGE>` with the same condition;
3. a POST of `repos/<target_repo>/actions/workflows/image.yml/dispatches` with argv `build_dispatch_image_cmd(target_repo, "<branch>")` and condition `"the head changed, lives in this repository, and changes an image input"`.

The reads have no `argv` because the session sends them, as `plan_pr_merge` does (`src/devops_cli/github/pr_merge.py:157-171`). Import `DEFAULT_GH_REST_PER_PAGE` from `src/devops_cli/config/defaults.py:867`.

### Help text and messages

Change `update_dispatch_ci` (`src/devops_cli/lang/en/help.py:1408`) to state that the option also dispatches `image.yml` when the head changes an image input. Regenerate `docs/commands/pr.md` and `docs/commands/gh.md` with `uv run devops docs generate`.

## Rejected alternatives

- **Keep a static list of image inputs in `branch_update.py`.** Rejected because `.github/workflows/image.yml:11-29` already owns the allow-list, and a second list drifts from it. The hook `image-scan-paths` (`.pre-commit-config.yaml:479`) keeps only the two workflow lists equal; it does not check Python code.
- **Dispatch `image.yml` for every updated head.** Rejected because the `workflow_dispatch` trigger at `.github/workflows/image.yml:30` has no path filter, so every update would start the image jobs and violate the acceptance that a head with no image input change gets no image run.
- **Add the image dispatch only to `plan_update_single_pr`.** Rejected because `plan_update_single_pr` only renders the dry-run plan (`src/devops_cli/commands/pr.py:2252`); the real run calls `_dispatch_ci_for_head` (`:2300`), which would still dispatch only `ci.yml`.
- **Call the image dispatch from `update_pr` with no builder and no plan entry.** Rejected because `--dry-run` would not show the request and the dispatch would not follow the builder pattern of `build_dispatch_ci_cmd` (`src/devops_cli/github/branch_update.py:43`).

## Risks / Trade-offs

- **Two extra REST reads after each updated head** → The reads run only with `--dispatch-ci`, only when the head changed and lives in the target repository, and only after the `ci.yml` dispatch succeeds. A missing `image.yml` costs one read and sends no image dispatch.
- **GitHub filter syntax wider than `PurePosixPath.full_match`** → `.github/workflows/image.yml` uses literal paths and `**` only; a target repository with `!`, `+` or repeat `?` patterns gets a best-effort match. The filter is read at the head, so a change to the workflow in the pull request is used.
- **A read failure exits 1 after the branch update and the `ci.yml` dispatch** → The error names the pull request and the cause, as a failed `ci.yml` dispatch does. A rerun sees no failed required check and does not update the branch again.
- **The image check reads the pull request files, not a local diff** → `get_pull_files` returns the files of the pull request against its base, which is the set that GitHub matches against `on.pull_request.paths` for the `pull_request` event.
