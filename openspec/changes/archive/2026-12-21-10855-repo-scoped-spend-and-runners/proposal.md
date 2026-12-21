# Proposal: #10855

## Why

The report of each repository showed the gateway spend and the runner Jobs and pods of all repositories. `prometheus.gateway_spend` summed `litellm_spend_metric_total` over all repositories, although the metric has a `repo` label. The runner facts read every Job and pod in namespace `devops`, although the Service puts the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` on them. The CLI spend and the tool calls have no repo label, and the report did not say so.

## What Changes

- The placeholders `{owner_label}` and `{repo_label}` replace `{name_slug}`.
- The four runner facts join `kube_job_labels` or `kube_pod_labels` on the labels of the repository, and name no fixed namespace. They are no longer exceptions in the catalog test.
- `prometheus.gateway_spend` reads `repo="{repo}"`. Its definition says that the spend with no repository is not in the value.
- The definitions of `prometheus.cli_spend`, `prometheus.spend_by_row`, `prometheus.spend_by_model` and `prometheus.tool_calls` say `of all repositories`, and so do their summaries and the label of `prometheus.cli_spend`.

## Capabilities

- `roadmap-project-review`
- `roadmap-project-review-namespaces`

## Impact

The gateway spend of devops-cli goes from about 46.5 to 27.0 USD for 7 days. The runner facts skip a window that starts before the label series start: 2026-12-03T18:19:00Z for Jobs and 2026-12-08T22:50:00Z for pods. The implement runs moved to Argo Workflow pods, so the runner facts stay low or skipped until #10906 adapts them.

## Feasibility

Live on 2026-12-21: `kube_job_labels` and `kube_pod_labels` hold `label_roadmap_devops_cli_owner` and `label_roadmap_devops_cli_repo`. The join gives 2 implement Jobs of `dan-petty/devops-cli` in 7 days, the same as the old name query. `sum by (repo) (increase(litellm_spend_metric_total[7d]))` gives devops-cli 27.00 and `None` 6.59. `devops_cli_ai_spend_usd_total` and `devops_cli_roadmap_tool_calls_total` have no `repo` label.

## Existing Tool Considered

PromQL label matchers and an `and on (namespace, job_name)` join with `kube_job_labels` of kube-state-metrics. The change adds no code path and no metric label.
