# Design

## Decisions

### Remove the command, because the AnalysisTemplate of Argo Rollouts covers the need

The sources are the documents of Argo Rollouts ([analysis](https://argo-rollouts.readthedocs.io/en/stable/features/analysis/), [Prometheus](https://argo-rollouts.readthedocs.io/en/stable/analysis/prometheus/)) and `rollout/analysis.go` of `argoproj/argo-rollouts`, read on 2026-12-25.

| Need | `devops argo rollouts analyze` | AnalysisTemplate |
| :--- | :--- | :--- |
| Read a metric of Prometheus | One instant query of one fixed form on `http_requests_total` | Any PromQL query, instant or range, with arguments, headers and authentication |
| Compare it with a limit | One reading, `lte` | `successCondition` and `failureCondition` on each reading, with `interval`, `count` and `failureLimit` |
| Abort on a value past the limit | A patch from the machine of the person | A `Failed` run makes the controller abort the Rollout |
| `NaN` | An abort | The author decides. With `result[0] < 0.95` and `result[0] >= 0.95` as the two conditions, `NaN` matches neither, the run is `Inconclusive`, and the Rollout pauses for a person |
| No series | An abort | The author decides with `len(result) == 0`, as the section "Empty array" shows. With `len(result) > 0 &&` in front of the two conditions, the run is `Inconclusive` |
| Prometheus does not answer | An abort after one read with its retries | An `Error` reading. More than `consecutiveErrorLimit` of them in a row (default 4) end the run as `Error`, and the controller aborts. The author sets the limit |
| A trial that changes nothing | `--dry-run`, which measured nothing and printed `passed: true` | `dryRun`, which measures and does not change the Rollout |
| One check by hand | The command | `kubectl argo rollouts create analysisrun --from-file <template>` |
| Runs during each step of the canary | No | Yes: background, step, and before or after the promotion |

One point is not equal to the wish of the issue: with the default limits a Prometheus that stays down aborts the Rollout at the fifth failed reading in a row. This is a setting of the template (`consecutiveErrorLimit`), and the default already needs 5 failures where the command needed one.

`devops argo rollouts abort` stays for a person who decides to abort, and `devops prometheus query` reads one metric.

## Rejected alternatives

- **Keep the command and add a `no_data` result that never aborts.** This is the fallback of the issue for a tool that does not cover the need. The table shows that the tool covers it. The fix also keeps more than 300 lines of source and an MCP tool that lets an agent abort a workload on one reading, with no caller (`git grep` in `proposal.md`) and no Argo Rollouts in the project cluster (ADR 0068).
- **Keep the command and create an AnalysisRun from it.** `kubectl argo rollouts create analysisrun` does this already.
