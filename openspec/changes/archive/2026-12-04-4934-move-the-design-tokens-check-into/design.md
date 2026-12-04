# Design

## Decisions

- **Start the new workflow on pull_request only, with types opened, synchronize and reopened, branches main and the native paths filter.**: The issue scopes the item to the pull request trigger, and image-pins.yml uses the same event types as ci.yml.
- **List `.github/workflows/design-tokens.yml` in the paths filter in place of `.github/workflows/ci.yml`.**: A change to ci.yml alone must not start the check, and a change to the new workflow must test itself.
- **Keep the job name `Design Tokens`, the runner `ubuntu-26.04`, the job limit of 5 minutes and every step limit.**: The name shows on each pull request, and the limits come from measured run times.
- **Give the new workflow `permissions: {}` at the top and `contents: read` in the job, and drop `pull-requests: read`.**: Only the paths-filter step read the pull request API, and image-pins.yml uses the same form.
- **Copy a concurrency group of `github.workflow` and `github.ref` with `cancel-in-progress: true`, and the `DO_NOT_TRACK` and `UV_MANAGED_PYTHON` variables.**: A new push cancels the older run, and uv runs only its own CPython as in the other workflows.
- **Keep the condition that skips a release pull request of this repository on the job, and remove only the event test.**: The rule of docs/SDLC.md says that each job that no rule of main reads skips a branch that starts with release-please--.
- **Add no contract test for the new workflow.**: The searches show that the tables named in the issue do not exist at this commit, and the project forbids a test that asserts a value of a workflow file.

## Rejected alternatives

- **Keep the dorny/paths-filter step in ci.yml or move it into the new workflow.**: `.github/workflows/ci.yml:868:uses: dorny/paths-filter` runs after the job took a runner, which is the cost that #4934 removes; docs/SDLC.md:225 says that a filter in a step starts a runner on each push.
- **Update JOB_LIMIT_MINUTES, PATH_CHECKS and a parity allowlist as the issue lists.**: search_code for JOB_LIMIT_MINUTES returned `No match.` at this commit, so no such edit exists to make.
- **Keep pull-requests: read in the new workflow.**: Only the dorny/paths-filter step at .github/workflows/ci.yml:868 needed it, as the comment on the permission says; the new workflow has no such step.
- **Rename the check.**: The issue says: Keep the job name and its limits; the fixture tests/fixtures/github/check_runs_pr_5357_head.json:313 shows the check name Design Tokens.

## Unchanged references

- `src/devops_cli/roadmap/runner_tools.py` (quoted text): It says that only the Design Tokens job runs Style Dictionary. This stays true after the move.
- `tests/fixtures/github/check_runs_pr_5357_head.json` (snapshot file): It records the check name Design Tokens, which the move keeps.
