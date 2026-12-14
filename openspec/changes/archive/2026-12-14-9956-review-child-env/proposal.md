# Proposal: #9956

## Why

The `project-review` CronWorkflow has never succeeded: 0 succeeded and 83 failed, last at 2026-12-14T15:07Z (#9956). #9926 fixed the start of the review child (#9923). The child now starts and stops at its first GitHub call: `GitHub is not authenticated: gh auth token printed no token`.

`_run_review_subprocess` in `src/devops_cli/roadmap/project_review/due.py` starts the child with `run_subprocess` and the default `isolate_env=True`. `build_subprocess_env` then drops each credential of the pod: the GitHub App key (`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`), the model key, the state store password and the object store keys. Without the App key, `acts_as_github_app()` is false, and the child asks gh for a token. The pod has no gh login.

## What Changes

- `_run_review_subprocess` starts the child with `isolate_env=False`, so the child gets the environment of the parent. A comment gives the reason.
- The requirement "Review child start" also requires that the child gets each credential of the parent.

## Capabilities

- Modified: `roadmap-project-review-schedule`.

## Impact

- The next `project-review` run after the release can read GitHub, call the model and write to the stores.
- No module of the clone loads into the child, because `-P` keeps the clone off `sys.path` (#9923). The review ran the `openspec` program that the clone commits, next to these credentials. #9966 removes that path, so this change merges after #9966.
- The pod sets `DEVOPS_CLI_CONFIG`, so the child reads no config file of the clone. Without that variable, the child walks up from the clone for a config file, with or without isolation. #9959 tracks that gap.
- The change fits one pull request: one source line, one test and one spec delta.

## Feasibility

- The log of the `run-due` step of Workflow `project-review-1797260820` (image `service:v0.347.1`) ends with the error above.
- `k8s/devops/workflowtemplate-project-review.yaml` gives the step `DEVOPS_CLI_AI_API_KEY`, `DEVOPS_CLI_ROADMAP_STATE_PASSWORD`, `DEVOPS_CLI_STORE_ACCESS_KEY_ID`, `DEVOPS_CLI_STORE_SECRET_ACCESS_KEY` and the Secret `devops-cli`, which holds the App key.
- The new test doubles the child with `popen_answering`, so the real process runner builds the environment of the child. On main, that environment held none of the five credentials. With the fix, it holds all five.
- Two other child devops processes that need the settings of the parent start with `isolate_env=False`: `_run_child` of `src/devops_cli/ai/mcp/dispatcher.py` and `src/devops_cli/github/onboard/service_rows.py:405`.

## Existing Tool Considered

The process runner of devops-cli (`run_subprocess`, `isolate_env`). No tool to add, and the change deletes no internal code.
