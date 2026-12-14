# Proposal: Add the split row mode setting

Closes #8629.

## Problem

ADR 0021 rule 5 gives each roadmap row a `roadmap.<row>.mode` setting with values `off`, `plan` and `on`, starting in `plan`. The `split` row had no setting in `RoadmapConfig`, no `split` key in `k8s/devops/configmap.yaml`, and hardcoded `--plan` in `k8s/devops/workflowtemplate-roadmap-split.yaml`. No ConfigMap edit could switch the row.

## Solution

- Add `DEFAULT_ROADMAP_SPLIT_MODE: RowMode = "plan"` in `src/devops_cli/config/defaults.py`.
- Add `RoadmapSplitConfig` (`mode: RowMode = "plan"`) and `RoadmapConfig.split` in `src/devops_cli/config/settings.py`.
- Update `devops roadmap split` in `src/devops_cli/commands/roadmap_jobs.py` to read `roadmap.split.mode` when `--plan` is absent (`off` exits 0 with a message and sends no request; `plan` sends no write request; `on` writes; `--plan` overrides every value).
- Remove `--plan` from `k8s/devops/workflowtemplate-roadmap-split.yaml` and add `roadmap.split.mode: plan` to `k8s/devops/configmap.yaml`.
- Update `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md`, and regenerate `docs/ENV_VARS.md`.

## Existing Tool Considered

The alternatives check of 2026-12-13 returned `none` and named no tool. No open tool covers one enum field in the in-repo settings model, the split command gate and the ConfigMap default.
