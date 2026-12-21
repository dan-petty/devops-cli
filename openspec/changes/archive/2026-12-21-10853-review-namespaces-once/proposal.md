# Proposal: #10853

## Why

The catalog pinned facts to the namespace `devops`. The rows facts `prometheus.restarts`, `prometheus.oom_kills_devops` and `prometheus.argo_workflows_memory` gave `error` in the reports of other repositories. The Service facts showed the data of the devops-cli stack in each report.

## What Changes

- The review resolves its namespaces once, before the first fact. Each fact and the row check of each `rows` fact use that one result.
- The Service facts, `prometheus.restarts`, `prometheus.oom_kills_devops`, `prometheus.argo_workflows_memory` and the profiler facts read `{namespaces}`. A fact on a fixed namespace adds `{namespaces}` next to it.
- The SRE capacity and saturation read the namespaces of the review.
- The loader refuses a `rows` fact that scopes its workloads with a fixed namespace alone.
- A test names each shipped fact that keeps a fixed namespace, and the reason.

## Capabilities

- `roadmap-project-review`
- `roadmap-project-review-namespaces` (new)

## Impact

Only the review of the repository that owns the namespace of the Service reads the Service facts. Other reviews skip them with a reason. The runner facts keep the namespace `devops` until #10855 scopes them by the Job labels.

## Feasibility

`catalog.yaml` held 33 queries on `namespace="devops"`. `dispatch.py` started the row check with the empty setting. The W50 reports of 7 repositories showed the three `error` facts.

## Existing Tool Considered

PromQL accepts two matchers on one label, so `{namespace=~"{namespaces}", namespace="argo-workflows"}` is an intersection. The change needs no new condition kind.
