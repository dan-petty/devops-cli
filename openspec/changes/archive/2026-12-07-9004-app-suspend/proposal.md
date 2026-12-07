# Proposal: #9004

## Why
`docs/CLUSTER.md` previously stated that only a person could suspend the Service GitHub App installation in the web interface, leaving stop-switch Step 1 waiting on a person while Steps 2 to 5 already have commands. GitHub REST provides `PUT /app/installations/{installation_id}/suspended` and `DELETE /app/installations/{installation_id}/suspended` authenticated by an App JWT.

## What Changes
- Export `service_app` from `src/devops_cli/github/hook_deliveries.py` so callers reuse the environment-or-keyring Service App resolver (`_service_app`).
- Add `src/devops_cli/github/app_suspension.py` providing `app_suspension_plan` (zero credentials, zero network requests) and `suspend_service_app` (`PUT` or `DELETE` via `GitHubSession.rest(..., token=partial(app_jwt, app))`, handling 204 and surfacing installation ID on 404).
- Add `devops gh app-suspend` and `devops gh app-unsuspend` CLI commands in `src/devops_cli/commands/gh.py` with `--owner` and `--dry-run`, plus help/message catalog entries and regenerated `docs/CLI_REFERENCE.md`.
- Update `docs/CLUSTER.md` Stop switch Step 1 to name `devops gh app-suspend`, `devops gh app-unsuspend`, the second-agent check, the limit, and web suspension by a person if the private key leaked.

## Capabilities
- `gh-app-suspension`: CLI commands `devops gh app-suspend` and `devops gh app-unsuspend` and updated stop-switch runbook instructions.

## Impact
Agents can execute stop-switch Step 1 and unsuspension under the Agent Steps control with second-agent verification, while retaining manual web suspension as the fallback when the private key is compromised.

## Feasibility
Confirmed against GitHub REST installation suspension endpoints, `app_jwt` (`src/devops_cli/github/app_installation.py`), `service_app` (`src/devops_cli/github/hook_deliveries.py`), `GitHubSession.rest`, and `docs/CLUSTER.md`.

## Existing Tool Considered
Uses existing project dependencies (`gidgethub` App JWT signing via `app_jwt` and `GitHubSession.rest`) and GitHub REST suspension endpoints. Estimated build cost: ~80k tokens and 2 hours for implementation, tests, and documentation.
