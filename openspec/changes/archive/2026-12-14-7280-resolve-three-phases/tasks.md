# Tasks

## 1. Three-phase resolve runtime and CLI mode
- [x] 1.1 Add `src/devops_cli/roadmap/resolve_phases.py` (`prepare_resolve`, `agent_resolve`, `publish_resolve`, `resolve_effective_mode`).
- [x] 1.2 Wire `--phase`, `--work`, and `roadmap.resolve.mode` into `devops roadmap resolve` in `src/devops_cli/commands/roadmap_jobs.py`.
- [x] 1.3 Add unit tests in `tests/roadmap/test_roadmap_resolve_phases.py`.

## 2. Manifest and specs
- [x] 2.1 Update `k8s/devops/workflowtemplate-roadmap-resolve.yaml` to three containers (`prepare`, `agent`, `publish`) without `--plan`.
- [x] 2.2 Update `openspec/specs/roadmap-resolve-schedule/spec.md`, regenerate CLI docs, and run `kube-linter`, `kubeconform`, and `argo-lint`.
