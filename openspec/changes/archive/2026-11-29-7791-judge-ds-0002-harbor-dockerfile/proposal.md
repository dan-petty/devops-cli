# Proposal: #7791

## Why

Trivy reports `DS-0002` at `HIGH` severity on `src/devops_cli/roadmap/implement/harbor/Dockerfile` (code-scanning alert `1274`, #7791) because the Dockerfile has no non-root `USER` instruction. Harbor evaluation task containers require root at container build and runtime: `implement_eval_harbor.py` appends `WORKDIR /app && RUN git clone ... /app` and writes `/logs/reward.txt`, and Harbor agent installers (`harbor.bridges.acp`, `harbor.agents.installed.base`, `harbor.agents.terminus_2.tmux_session`) run `apt-get update && apt-get install -y` without `sudo`. Under `SECURITY.md` ("Judging a Trivy-config Alert"), when a fix breaks the runtime workload, an agent adds a 3-day entry to `.trivyignore.yaml`. Closes #7791.

## What Changes

- Add one `misconfigurations` entry to `.trivyignore.yaml` for rule `DS-0002` and path `src/devops_cli/roadmap/implement/harbor/Dockerfile`.
- Set `statement` to `Harbor task base image runs apt-get and /app setup as root (#7791)`.
- Set `expired_at` to `2026-12-02` (3 days from `2026-11-29`, per `SECURITY.md`).
- No consumer-observable command, option, or spec requirement changes (`skip_specs: true`).

## Capabilities

None (`skip_specs: true`). The change modifies no runtime Python behavior.

## Impact

- `trivy config --ignorefile .trivyignore.yaml` and `devops scan report --scanner trivy-config` suppress `DS-0002` on `src/devops_cli/roadmap/implement/harbor/Dockerfile` until `2026-12-02`.
- Closes code-scanning alert `1274` on `main` after merge when `Security Scan` runs.
- Fits in one pull request.

## Feasibility

- `trivy config --ignorefile .trivyignore.yaml --severity HIGH --format json src/devops_cli/roadmap/implement/harbor/Dockerfile` on `origin/main` reports `DS-0002 (HIGH): Image user should not be 'root'`.
- `devops gh api /repos/dan-petty/devops-cli/code-scanning/alerts/1274` reports `state: "open"`, `rule: "DS-0002"`.
- `.venv/lib/python3.14/site-packages/harbor/` installers execute `apt-get` without `sudo`, and `implement_eval_harbor.py:73-80` clones into `/app`.

## Existing Tool Considered

Aqua Trivy (`trivy config`), run by `devops scan report` (`TrivyConfigScanner` in `src/devops_cli/security/trivy.py:223-248`) and the CI `Security Scan` workflow, covers `DS-0002` detection and `.trivyignore.yaml` suppression. No custom code is built.
