# Tasks

- [x] Add `DEFAULT_ROADMAP_SPLIT_MODE` and `RoadmapSplitConfig` (`roadmap.split.mode`).
- [x] Update `split_cmd` to honor `roadmap.split.mode` and `--plan` override.
- [x] Remove `--plan` from `k8s/devops/workflowtemplate-roadmap-split.yaml` and add `roadmap.split.mode: plan` to `k8s/devops/configmap.yaml`.
- [x] Update `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, and regenerate `docs/ENV_VARS.md`.
- [x] Add settings, fake-GitHub command, and manifest tests, and verify all checks pass.
