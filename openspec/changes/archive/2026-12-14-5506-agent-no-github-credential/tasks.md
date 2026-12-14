# Tasks

## 1. Phase handlers and safe-outputs publisher

- [x] 1.1 Write failing tests for prepare, agent credential guard, agent output, publish validation, item/kind scoping, and per-kind caps
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_prepare.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/test_roadmap_alternatives_publish.py`
- [x] 1.2 Implement `alternatives_phases.py`, `require_agent_no_github_credentials`, credential-free `AlternativesTools`, and CLI `--phase`/`--work` options
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_prepare.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/test_roadmap_alternatives_publish.py`

## 2. Manifests, admission policy, and documents

- [x] 2.1 Update `k8s/devops/workflowtemplate-roadmap-alternatives.yaml` and `k8s/devops/roadmap-service/admissionpolicy.yaml`, and add CEL policy tests
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pytest tests/k8s/test_devops_jobs_llm_key.py`
- [x] 2.2 Refresh documentation (`docs/roadmap/alternatives.md`, `docs/CLUSTER.md`, and generated CLI docs)
  - Verification: `$ uv run devops docs check`
