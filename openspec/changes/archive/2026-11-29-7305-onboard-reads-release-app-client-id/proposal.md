# Proposal: #7305

## Why
When `github.release_app_client_id` is unset locally, row 5 of `devops repos onboard` always prints a person step asking for the client ID even though GitHub already holds non-secret `RELEASE_APP_CLIENT_ID` in the `release` environment of `github.template_repository`. Additionally, `devops repos onboard --all` repeats once-only person steps under every repository report (#7305).

## What Changes
- Fall back in `_variable_changes` (`src/devops_cli/github/onboard/settings_rows.py`) to reading `GET /repos/{template}/environments/release/variables/RELEASE_APP_CLIENT_ID` from `settings.github.template_repository` when `github.release_app_client_id` is unset, naming the source repository on row 5 (`reason`) and adding the read to `READS`.
- Mark `RELEASE_APP_CLIENT_ID` and `RELEASE_APP_PRIVATE_KEY` person steps as `once_only=True` (`PersonStep`), and state in the private key step that one `devops config set github.release_app_private_key --from-file <file>` serves each later repository.
- When onboarding more than one repository (`devops repos onboard --all`), omit once-only steps from per-repository reports and print each once-only step once after the last report with the count of waiting repositories (`render_once_only_steps`).

## Capabilities
- `repos-onboard`: read `RELEASE_APP_CLIENT_ID` from `github.template_repository` when unset and render once-only person steps once per multi-repository run.

## Impact
- `src/devops_cli/github/onboard/model.py`, `settings_rows.py`, `routes.py`, `run.py`
- `src/devops_cli/commands/repos.py`
- `tests/github/onboard/test_onboard_rows.py`, `tests/commands/test_repos_onboard.py`

## Feasibility
Confirmed against `src/devops_cli/github/onboard/settings_rows.py`, `run.py`, and `commands/repos.py`.

## Existing Tool Considered
The GitHub REST API for environment variables is already used through `GitHubSession` (gidgethub) in `settings_rows.py`. Reading the non-secret variable from `github.template_repository` and consolidating once-only steps requires only small project changes with no new dependency.
