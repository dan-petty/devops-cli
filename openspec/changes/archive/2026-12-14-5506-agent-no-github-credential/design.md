# Design

## Decisions
- **Three-container init/main pod order**: `workflowtemplate-roadmap-alternatives.yaml` runs `initContainers: [prepare, agent]` then `container: publish`, matching `cronjob-runner.yaml` and `workflowtemplate-stage.yaml` (ADR 0061).
- **Credential-free agent phase**: `agent_alternatives` calls `require_agent_no_github_credentials` before reading inputs or calling any model, instantiates `AlternativesTools(store=None)`, omits `github_repository`, and writes `out/result.json` + `out/summary.json`. `publish_alternatives` hydrates public `github.com/<owner>/<repo>` facts via `store.repository_facts` when needed before `validate_reply`.
- **Capped safe-outputs writer**: `CappedAlternativesPublisher` validates every `WriteProposal` against `expected_item`, `DECLARED_ALTERNATIVES_WRITE_KINDS` (`update_body`, `comment`, `record_failure`), and per-kind caps, logging one line with `kind`, `cap`, and `count` whenever a kind exceeds its cap.
- **ValidatingAdmissionPolicy enforcement**: `roadmap-service-jobs` adds `argoproj.io/v1alpha1 workflowtemplates` (`roadmap-*`) to `matchConstraints` and `matchConditions`, checking both `initContainers` named `agent` and step templates named `agent` for no `envFrom` and only `DEVOPS_CLI_AI_API_KEY` from `devops-jobs-llm-key` (`api-key`).

## Rejected alternatives
- **Loopback credential proxy**: Deleted in `#8071`; owner decision of 2026-11-20 (`#2695`) keeps the scoped model key directly on `agent`.
- **Single container with token file**: Left the GitHub installation token readable to a prompt-injected model agent.
- **Custom admission webhook**: Kubernetes `ValidatingAdmissionPolicy` runs in-process in the API server with no extra service.
