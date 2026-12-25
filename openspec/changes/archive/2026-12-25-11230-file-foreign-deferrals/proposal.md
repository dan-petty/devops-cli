# Proposal: #11230

## Why

When refine files a deferred part in another repository, GitHub refuses the comment on the new issue with HTTP 403 (#11230). The refine pod mints its GitHub App token for the repository of the item only (`DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` in `k8s/devops/workflowtemplate-roadmap-refine.yaml`), and `_file_deferrals` in `src/devops_cli/roadmap/refine/refine.py` uses that token for the store of the other repository. GitHub still lets the token open an issue in a public repository. Refine then forgets the new issue and logs `result=ready success=true`, so the next round files the same part again. One item got 7 copies in this way.

## What Changes

- `token_repository_scope` in `src/devops_cli/core/process.py` makes each App token that is minted in its context name another repository than `service.github_app.token_repository`. Refine uses it for each read and write of a part in another repository.
- Refine writes the reference of a new issue in `refine.deferred` when the issue exists, before the comment and the Priority of that issue.
- Refine names a recorded issue to the model also when the issue holds no Priority yet. Before, such an issue had no title in the request.
- When a write of a part fails, the attempt fails: the check-in and the result line hold `error`, the unit exits 1, and the item keeps its body and its Status. `devops roadmap refine --confirm` writes the other items, names the item that it left and exits 1.

## Capabilities

- `roadmap-refine/deferred-parts`: the token of a part in another repository, the time of the record and the result of a failed write.
- `github-app-identity`: a scope that names the repository of the token.

## Impact

The refine pod can hold a second token. It names one repository of `service.repos` and has the permissions of the refine row: issues write, and no write of the contents. The App key of the pod could mint that token before this change also. No manifest changes. The change fits one pull request.

## Feasibility

- The Service log of 2026-12-23 in #11230 shows the order: the create succeeded at 23:32:40, and the comment failed at 23:32:43 with `GitHubScopeError ... (HTTP 403)`.
- A test with the settings of a refine pod gives the same log lines on the base: `Intake skipped #1: its writes failed ... HTTP 403` and then `job=refine ... result=ready success=true`.
- `_exchange` in `src/devops_cli/github/app_installation.py` sends `repositories` with one name, and the App has one installation for each owner (`service.github_app.installation_ids`), so the same key gives a token for each repository of `service.repos`.

## Existing Tool Considered

gidgethub signs the JWT and sends the exchange already, and `token_permissions_scope` already gives one context its own token. No open tool selects the repository of a token for a part of a process. The change adds one context manager beside `token_permissions_scope`: about 60 lines of code, 100k tokens and 3 hours with the checks. It deletes the branch of `_file_deferrals` that recorded the issues only after a failure.
