# Design

## Decisions

- The label values come in as two placeholders, `{owner_label}` and `{repo_label}`, from `RepoRef`, the same values that the read of the namespace labels uses. PromQL cannot match a selector against an `owner/name` string.
- Each runner fact takes `max by (namespace, job_name)` or `max by (namespace, pod)` of both sides, so a second scraper does not break the join.
- `prometheus.runner_cpu_max` joins inside the subquery, so each step joins the pods that are alive at that step.
- `prometheus.runner_jobs_started` uses the base `kube_job_labels{label_roadmap_devops_cli_repo!=""}`. A repository with no Job gets a true 0, and a lost label allowlist gives `skipped`, not a false 0.
- The CLI spend and the tool calls keep their metrics. Their definitions, summaries and labels say `of all repositories`.

## Rejected alternatives

- Keep `namespace="devops"` and the name slug: the namespace holds the Jobs of all repositories, and a name slug does not tell two owners apart.
- Add a repo label to `devops_cli_ai_spend_usd_total`: the CLI emits it where no repository is known, and each label adds series under the series budget.
- Report the spend with `repo="None"` as a fact of its own: it shows the same spend in every report.
