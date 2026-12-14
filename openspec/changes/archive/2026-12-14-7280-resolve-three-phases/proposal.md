# Proposal: Run the resolve unit in prepare, agent and publish phases (#7280)

## Why

The scheduled `roadmap-resolve` WorkflowTemplate runs a model agent over issue text inside a container that also reads a GitHub token and Valkey credentials, and hardcodes `--plan` instead of reading `roadmap.resolve.mode`. Splitting `roadmap-resolve` into `prepare`, `agent`, and `publish` (following ADR 0061 and `#5506`) isolates GitHub and Valkey credentials away from the model container and activates `roadmap.resolve.mode` (default `plan`).

## What Changes

- Add `src/devops_cli/roadmap/resolve_phases.py` implementing `prepare_resolve`, `agent_resolve` (enforcing `require_agent_no_github_credentials`), and `publish_resolve` (typed answer validation, gold-set gate in `on`, and capped per-kind writes limited to unit items).
- Add `--phase` and `--work` to `devops roadmap resolve` and read `roadmap.resolve.mode` (`off`, `plan`, `on`; `--plan` overrides to `plan`).
- Update `k8s/devops/workflowtemplate-roadmap-resolve.yaml` to run `initContainers: [prepare, agent]` and `container: publish` over a shared `emptyDir` with no `--plan` flag and only `DEVOPS_CLI_AI_API_KEY` in `agent`.
- Update `openspec/specs/roadmap-resolve-schedule/spec.md` for the three-phase layout and credential boundary.
