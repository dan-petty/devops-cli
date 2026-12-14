# Design: Resolve three-phase credential isolation (#7280)

## Decisions

1. **Container sequence**: Use `initContainers: [prepare, agent]` and main `container: publish` sharing `emptyDir` `run` (`/run/roadmap`) and private `emptyDir` `state` (`/run/roadmap/state`, mounted only in `prepare` and read-only in `publish`), matching `workflowtemplate-roadmap-alternatives.yaml` and `ValidatingAdmissionPolicy/roadmap-service-jobs`.
2. **Agent isolation**: `agent` receives only `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (`key: api-key`), mounts no `state/` volume, and fails immediately via `require_agent_no_github_credentials` if any GitHub credential env var is present.
3. **Publish validation and caps**: `publish` reads `state/state.json` and `out/result.json` with `read_run_file`, validates against `ResolveAgentResult` (embedding `AnswerReply` from `resolve_answer.py`), enforces `live_run_problem()` in mode `on`, and refuses writes targeting items outside the unit, undeclared write kinds, or writes exceeding per-kind caps.
4. **Mode handling**: `roadmap.resolve.mode` defaults to `plan`; `off` exits 0 without answering; `--plan` overrides `on` to `plan`.
