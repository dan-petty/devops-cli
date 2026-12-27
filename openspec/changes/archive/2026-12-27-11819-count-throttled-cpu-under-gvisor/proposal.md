# Proposal

## Why

The project review does not see the throttled CPU of a pod under gVisor (#11819). There the kernel counts the CPU periods of the pod only: the counter of each container stays at 1 to 4. The query of `prometheus.cpu_throttling` reads the containers only (`container!=""`), so such a pod has no row. The agent pods move to gVisor with #11325, and then the review would show no throttling for them.

## What Changes

- The fact also reads the series of the pod (`container=""`), for each pod whose containers count no periods.
- Such pods have one row for each value of the label `app.kubernetes.io/component`. A pod with no such label has a row with its own name. The label of the row is `workload`.
- The page names such a row `<namespace>/<workload>`, and the two summary texts say "containers or pods".
- The base of the fact stays: it reads the series of the containers and of the pods.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `roadmap-project-review/facts`: one ADDED requirement, "The CPU throttling fact counts a pod under gVisor".

## Impact

- Code: `src/devops_cli/roadmap/project_review/catalog.yaml`, `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/summaries.py`.
- Tests: `tests/roadmap/project_review/test_review_cpu_throttling.py`, new.
- The series of the pod exist since 2026-12-26. An older part of the window adds no such row.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

Read on the live Prometheus 3.17.0 on 2026-12-27, range 7 days, with the query before and after the change:

| Namespaces | Limit | Rows before | Rows after |
| :--- | :--- | ---: | ---: |
| `research` | none | 1 | 2, the pod `browser` is new with 0.017 |
| `arc-runners` | none | 1, with the ratio 0 | 2, the component `runner` is new with 0.145 |
| `devops` | 0.25 | 5 | the same 5 |

The base counts the same number of series before and after. The query finds the 20 pods under gVisor that have an increase and no other pod, and none of the 20 has a throttled period on a container. It answers in less than 2 s.

## Existing Tool Considered

The query language of Prometheus covers the need, and `kube_pod_labels` of kube-state-metrics gives the component. The change adds no code beyond the label of the row.
