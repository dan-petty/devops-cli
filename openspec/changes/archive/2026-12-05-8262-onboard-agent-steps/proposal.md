# Proposal: #8262

## Why
`devops repos onboard` ends its report and onboarding issue with `Person steps`, listing steps that `SECURITY.md` (Agent Steps) delegates to agents (#8262): the cluster services entry (`cluster_row`), deploy commands and rendered `devops-cli-config-overrides` updates (`service_row`), and `copier` installation (`baseline.py`).

## What Changes
- Add a frozen `AgentStep` dataclass and `Row.agent_steps` / `OnboardReport.agent_steps` in `src/devops_cli/github/onboard/model.py`.
- Move the services entry, deploy steps, overrides file updates, and `copier` install (naming the devtools image) from `PersonStep` to `AgentStep`, each naming its action, command when present, limit, and review by a second agent (and never naming a merge).
- Keep the App install, token scope, App webhook URL, paid plan for rulesets, and template pull request merge under `PersonStep`.
- Render `Agent steps` before `Person steps` in `src/devops_cli/github/onboard/run.py` and `src/devops_cli/github/onboard/service_onboard.py`, and update `docs/repos/onboard.md`.
- Split `openspec/specs/repos-onboard/spec.md` into `repos-onboard/cli` and `repos-onboard/service` so each stays within the 80-requirement limit.

## Capabilities
### Modified Capabilities
- `repos-onboard/cli`: Separate `Agent steps` from `Person steps` and place `Agent steps` first.

## Impact
- `src/devops_cli/github/onboard/model.py`, `baseline.py`, `service_rows.py`, `run.py`, `service_onboard.py`
- `docs/repos/onboard.md`
- `tests/github/onboard/test_onboard_rows.py`, `tests/github/onboard/test_service_onboard.py`, `tests/commands/test_repos_onboard.py`

## Feasibility
Confirmed in `src/devops_cli/github/onboard/model.py`, `service_rows.py`, `baseline.py`, `run.py`, `service_onboard.py`, and `docs/repos/onboard.md`.

## Existing Tool Considered
Alternates check of 2026-12-03 recorded `none`: the change edits the dataclasses, row builders, and report renderers of `devops repos onboard` (estimated cost: ~30k tokens / ~1 day).
