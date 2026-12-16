# Proposal: #10333

## Why

`devops pr update-branch --dispatch-ci` dispatches only `.github/workflows/ci.yml` (`build_dispatch_ci_cmd` at `src/devops_cli/github/branch_update.py:43`). Commit `42fcd9cc1` (pull request #10229, closed and merged) moved the image checks to `.github/workflows/image.yml`, which runs on a `pull_request` path filter. A head that the command updates gets no `Service Image` job and no `Runner Image` job because the `workflow_dispatch` event of the command ignores that filter. Issue #10333 asks the command to dispatch `image.yml` when the updated head changes an image input.

## What Changes

- Add `CONST_IMAGE_WORKFLOW_FILE` and a `build_dispatch_image_cmd` builder next to the `ci.yml` builder in `src/devops_cli/github/branch_update.py`.
- Add a path-filter helper in `src/devops_cli/github/branch_update.py` that reads `.github/workflows/image.yml` at the updated head SHA through the GitHub session, reads the changed files of the pull request, and returns true when a changed path matches an `on.pull_request.paths` pattern.
- In `_dispatch_ci_for_head` (`src/devops_cli/commands/pr.py:2186`), dispatch `image.yml` once after the `ci.yml` dispatch when the updated head lives in the target repository and changes an image input. Send no `image.yml` dispatch when no changed path matches, when the file or its paths list is absent, or when the head is a fork or unchanged. On a read failure, print the error and exit 1.
- Add the reads of `image.yml` and the pull request files and the conditional `image.yml` dispatch to `plan_update_single_pr` (`src/devops_cli/github/branch_update.py:68`) for `--dry-run`.
- Update the `--dispatch-ci` help text and add a read-failure message under `src/devops_cli/lang/en/`, and regenerate `docs/commands/pr.md` and `docs/commands/gh.md` with `uv run devops docs generate`.
- The change alters the behavior of `devops pr update-branch --dispatch-ci`, which a consumer observes, so it carries a spec delta (`pr-update`). `skip_specs` stays false.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pr-update`: `devops pr update-branch --dispatch-ci` detects image inputs with the `on.pull_request.paths` filter of `.github/workflows/image.yml`, dispatches `image.yml` once when the updated head changes an image input, and includes the reads and the conditional dispatch in the dry-run plan.

## Impact

- `src/devops_cli/github/branch_update.py`: path-filter helper, `image.yml` dispatch builder, and `plan_update_single_pr`.
- `src/devops_cli/commands/pr.py`: `_dispatch_ci_for_head`.
- `src/devops_cli/config/constants.py`: `CONST_IMAGE_WORKFLOW_FILE`.
- `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`: flag help and read-failure message.
- `tests/commands/test_pr_update.py`: detection, dispatch, no-dispatch, single-dispatch, read-failure and dry-run plan tests.
- `docs/commands/pr.md` and `docs/commands/gh.md`: generated from the help text.
- No new dependency, setting, workflow, manifest or network egress. The command adds two REST reads (the workflow file and the pull request files) after an updated head in the target repository.

## Feasibility

**Premise verdict:** holds

- The command exists as `devops pr update-branch`, and `pr update` exits 2 as an unknown command (`openspec/specs/pr-update/spec.md:9`, `tests/commands/test_pr_update.py:241`). The issue body names `devops pr update --dispatch-ci`; the `--dispatch-ci` option is on `update-branch` (`src/devops_cli/commands/pr.py:2303`, `:2318`).
- `build_dispatch_ci_cmd` (`src/devops_cli/github/branch_update.py:43-49`) sends only `repos/<owner>/<repo>/actions/workflows/ci.yml/dispatches`, and `_dispatch_ci_for_head` (`src/devops_cli/commands/pr.py:2186-2233`) calls only that builder. `plan_update_single_pr` (`src/devops_cli/github/branch_update.py:104-120`) lists only the `ci.yml` dispatch.
- Commit `42fcd9cc1` (pull request #10229, closed and merged) moved the image checks to `.github/workflows/image.yml`. `git log --oneline -- .github/workflows/image.yml` shows `42fcd9cc1 refactor(docker): move image checks to a path-filtered workflow (#10229)`.
- `.github/workflows/image.yml:11-29` holds `on.pull_request.paths` with 18 entries (`yq -r '.on.pull_request.paths[]' .github/workflows/image.yml | wc -l` prints `18`), including `Dockerfile`, `src/**` and `pyproject.toml`. The `workflow_dispatch:` trigger at `:30` has no path filter, so a dispatch starts the jobs on every updated head unless the command checks the filter first.
- `.github/workflows/update-prs.yml` is absent from this checkout (`ls .github/workflows/update-prs.yml` fails; the last commit that touched it is `fe6047c8d`). The command is still the mechanism that dispatches `ci.yml` after a branch update.
- The GitHub session reads a file at a commit with `GitHubClient.get_file_at` (`src/devops_cli/github/client.py:769`) and the changed files of a pull request with `GitHubClient.get_pull_files` (`:657`). `tests/support/fakes/github.py` fakes both routes at the HTTP edge.
- `.github/workflows/image-scan-pr.yml` mirrors the paths of `image.yml`, and the hook `image-scan-paths` (`.pre-commit-config.yaml:479`) keeps both lists equal.

## Existing Tool Considered

The alternatives check of 2026-12-16 in the issue body records verdict `none`. The searches found no open tool that dispatches a target repository's `image.yml` after a branch update or checks changed image inputs before dispatch. The change adds one path-filter helper, one dispatch builder and the two call sites. Cost: about 10,000 tokens to build, keep and fix, and 1 hour of elapsed time. The change deletes no internal code.
