# Tasks

## 1. Detect image inputs with the image workflow filter

Kind: behavior. Reads: `src/devops_cli/github/branch_update.py`, `src/devops_cli/github/client.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/steps/pages_health.py`, `tests/commands/test_pr_update.py`, `tests/support/fakes/github.py`. Changes: `tests/commands/test_pr_update.py`, `src/devops_cli/github/branch_update.py`, `src/devops_cli/config/constants.py`.

- [ ] 1.1 Write the failing tests first in `tests/commands/test_pr_update.py`. Test `build_dispatch_image_cmd`; `image_input_paths` with the `on` key, with the boolean `True` key that PyYAML gives an unquoted `on:`, with no paths list and with an empty list; `path_matches_image_input` for `Dockerfile`, for `src/app/main.py` against `src/**` and for `CONTRIBUTING.md` against the image filter; and `head_changes_image_input` with `route_file(api, "owner/repo", ".github/workflows/image.yml", "new", <yaml text>)` and `api.route("GET", "/repos/owner/repo/pulls/42/files?per_page=100", github_json([...]))` for a `Dockerfile` change, a `CONTRIBUTING.md` change, an absent `image.yml`, and a failed read of `image.yml` that raises `GitHubOperationError`. On the base these tests fail because the helpers do not exist.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "image"` fails on the base
- [ ] 1.2 Add `CONST_IMAGE_WORKFLOW_FILE = "image.yml"` next to `CONST_CI_WORKFLOW_FILE` in `src/devops_cli/config/constants.py`. In `src/devops_cli/github/branch_update.py`, add `_build_dispatch_workflow_cmd`, `build_dispatch_image_cmd`, `image_input_paths`, `path_matches_image_input` and `head_changes_image_input`. `image_input_paths` parses the text with `yaml.safe_load`, accepts the `on` key or the `True` key, reads `pull_request.paths` as a list and keeps the non-empty strings; a `None` text, a YAML error, a non-mapping or an absent list gives an empty tuple. `path_matches_image_input` uses `PurePosixPath(path).full_match(pattern)`. `head_changes_image_input` reads `.github/workflows/image.yml` at the head SHA with `get_github_session().client.get_file_at(target_repo, f"{CONST_GITHUB_WORKFLOWS_DIR}{CONST_IMAGE_WORKFLOW_FILE}", head_sha)` and the changed files with `get_pull_files(target_repo, number)`, and returns false when the file or the paths list is absent. Keep the output of `build_dispatch_ci_cmd` unchanged.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "image or dispatch"`
  - Verification: `$ uv run ruff check src/devops_cli/github/branch_update.py src/devops_cli/config/constants.py && uv run mypy src/devops_cli/github/branch_update.py`

## 2. Dispatch image.yml once after the CI dispatch

Kind: behavior. Reads: `src/devops_cli/commands/pr.py`, `src/devops_cli/github/branch_update.py`, `src/devops_cli/lang/en/messages.py`, `tests/commands/test_pr_update.py`, `tests/support/fakes/github.py`. Changes: `tests/commands/test_pr_update.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 2.1 Write the failing tests first in `tests/commands/test_pr_update.py`. With `--dispatch-ci` and an updated head: a `Dockerfile` change records one `ci.yml` POST and one `image.yml` POST with `ref=feat/my-branch`, and exits 0; a `CONTRIBUTING.md`-only change records one `ci.yml` POST and no `image.yml` POST; a head that changes `Dockerfile` and `pyproject.toml` records exactly one `image.yml` POST; a failed read of `image.yml` prints the error, records no `image.yml` POST and exits 1; the existing fork and unchanged-head tests assert no `image.yml` POST. Route the image reads with `route_file(api, "owner/repo", ".github/workflows/image.yml", "new", <yaml text>)` and `api.route("GET", "/repos/owner/repo/pulls/42/files?per_page=100", github_json([...]))`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "dispatch_ci"` fails on the base
- [ ] 2.2 In `src/devops_cli/commands/pr.py`, after the `ci.yml` dispatch succeeds in `_dispatch_ci_for_head`, read the latest head SHA from the poll and call `head_changes_image_input(target_repo, number, head_sha)`. Catch `GitHubOperationError`, print `MESSAGES.pr.update_dispatch_image_unread` and return `(False, str(exc))`. When the check is true, run `build_dispatch_image_cmd(target_repo, head_ref)` once, print `MESSAGES.pr.update_dispatch_ci_success` with `workflow=CONST_IMAGE_WORKFLOW_FILE` on success, and print `MESSAGES.pr.update_dispatch_ci_failed` with that workflow and the parsed error and return `(False, error_msg)` on failure. When the check is false, return `(True, "dispatched")`. Add `update_dispatch_image_unread` in `src/devops_cli/lang/en/messages.py` near `update_dispatch_ci_failed`. Keep the fork, unchanged-head and failed-CI early returns, so they send no image read and no image dispatch. Regenerate the documents with `uv run devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "dispatch_ci or dispatch_failed or fork or unchanged"`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run ruff check src/devops_cli/commands/pr.py src/devops_cli/lang/en/messages.py && uv run mypy src/devops_cli/commands/pr.py`

## 3. List the image reads and dispatch in the dry-run plan

Kind: behavior. Reads: `src/devops_cli/github/branch_update.py`, `tests/commands/test_pr_update.py`. Changes: `tests/commands/test_pr_update.py`, `src/devops_cli/github/branch_update.py`.

- [ ] 3.1 Write the failing test in `tests/commands/test_pr_update.py` for `plan_update_single_pr(42, "owner/repo", dispatch_ci=True)`. Assert the list holds the `ci.yml` POST, then a GET of `repos/owner/repo/contents/.github/workflows/image.yml?ref=<head-sha>`, then a GET of `repos/owner/repo/pulls/42/files?per_page=100`, then a POST of `repos/owner/repo/actions/workflows/image.yml/dispatches` with argv `build_dispatch_image_cmd("owner/repo", "<branch>")` and condition `the head changed, lives in this repository, and changes an image input`. On the base the list holds only the `ci.yml` requests, so the test fails.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "dry_run_plan"` fails on the base
- [ ] 3.2 Add the two reads and the conditional image POST to the `dispatch_ci` block of `plan_update_single_pr` in `src/devops_cli/github/branch_update.py`, using `CONST_IMAGE_WORKFLOW_FILE`, `CONST_GITHUB_WORKFLOWS_DIR` and `DEFAULT_GH_REST_PER_PAGE`. Give the two reads the condition `the head changed, lives in this repository, and the ci.yml dispatch succeeded` and no argv, as `plan_pr_merge` does for session reads.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py -k "dry_run"`

## 4. Update the help text and the generated documents

Kind: documents. Reads: `src/devops_cli/lang/en/help.py`, `docs/commands/pr.md`, `docs/commands/gh.md`. Changes: `src/devops_cli/lang/en/help.py`, `docs/commands/pr.md`, `docs/commands/gh.md`.

- [ ] 4.1 Change `update_dispatch_ci` in `src/devops_cli/lang/en/help.py` to state that `--dispatch-ci` dispatches `ci.yml` and dispatches `image.yml` when the head changes an image input. Run `uv run devops docs generate` and commit the regenerated `docs/commands/pr.md` and `docs/commands/gh.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr_update.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10333-run-the-image-checks-after-a` after every task is ticked and the checks pass.
- Pending an agent: after the release that includes this fix is published, within 30 days of the release, run `uv run devops pr update-branch --dispatch-ci <number> --repo dan-petty/devops-cli` on an open pull request in dan-petty/devops-cli that changes `Dockerfile` and has a failed required check. Read the check runs of the new head and post one comment on #10333 that names the new head, the one `image.yml` run, and its `Service Image` and `Runner Image` jobs.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
