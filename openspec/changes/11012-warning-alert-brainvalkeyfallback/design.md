# Design

## Context

See `proposal.md` - Why for the cause. The pieces it rests on:

- The alert: `k8s/devops/monitoring/prometheus-rules-values.yaml:1433-1449`, group `project-brain`. Numerator: `sum by (store) ( (last_over_time(devops_cli_brain_reads_total{job=~"roadmap-service|roadmap-.+",result="fallback"}[1h]) unless last_over_time(...[1h] offset 1h)) or increase(...[1h]) )`. Denominator: the same shape over every `result`. Fires when the share is above `0.1` for `for: 30m`.
- The counter: `count_read` (`src/devops_cli/valkey/tiered.py`) adds `devops_cli_brain_reads_total{store,result}` for one read of a brain store, with `result` in `memory`, `local`, `shared`, `source`, `fallback`, `private`, `unknown` (`docs/TELEMETRY.md:261`).
- The issue store's own two writers of the counter: `TieredMapping.__getitem__` (`src/devops_cli/valkey/tiered.py:141-158`) and `brain_issues._refusal` (`src/devops_cli/roadmap/stores/brain_issues.py:305-358`), whose result `cached_issue` and `remember_issue` count (`:372-377`).
- The cache tier of one process: `shared_cache_tier()` gives the `ValkeyCacheTier` of the settings, `install_shared_cache_tier(None)` turns it off, and `shared_cache_tier_failed()` tells that the tier could not be built (`src/devops_cli/valkey/cache.py:400-420`).
- The pods whose `job` label matches the selector of the alert. k8s-monitoring names that label after the pod (`k8s/devops/monitoring/prometheus-rules-values.yaml:23-25`), so each WorkflowTemplate and CronJob that sets `OTEL_SERVICE_NAME: roadmap-<name>` runs pods that match `job=~"roadmap-.+"`. The census probe line:

  ```
  for f in k8s/devops/workflowtemplate-*.yaml k8s/devops/cronjob-*.yaml; do svc=$(grep -A1 "name: OTEL_SERVICE_NAME" "$f" | grep "value:" | sed 's/.*value: *//' | sort -u | tr '\n' ','); case "$svc" in roadmap-*) grep -q "DEVOPS_CLI_VALKEY_PASSWORD" "$f" || echo "NO-PW $(basename $f) ($svc)";; esac; done
  ```

  count 5: `workflowtemplate-roadmap-docs.yaml` (`roadmap-docs`), `workflowtemplate-roadmap-metrics.yaml` (`roadmap-metrics`), `workflowtemplate-roadmap-sweep.yaml` (`roadmap-sweep`), `workflowtemplate-roadmap-usage-errors.yaml` (`roadmap-usage-errors`), `cronjob-roadmap-incident.yaml` (`roadmap-incident`).

## Goals / Non-Goals

**Goals:**

- The issue reads of the `roadmap-sweep` pod authenticate to valkey-devops, so they count `shared` on a hit and `source` on a miss, and the alert `BrainValkeyFallback` for store `issue` has no fallback share to fire on while valkey-devops is healthy.
- `devops_cli_brain_reads_total{store="issue",result="fallback"}` counts a read only when the shared tier failed to build or its breaker is open, as `docs/TELEMETRY.md:261` states.

**Non-Goals:**

- Change the alert `BrainValkeyFallback`, its 10% threshold, its `for: 30m` or its selector.
- Change the ACL users of valkey-devops, their key patterns, or the network policies.
- Raise the request count, the row cadence or the schedule of the sweep.
- Change how a brain read behaves when Valkey does not answer: the read still goes to GitHub with no error.

## Decisions

### Decision 1: Give the two brain-reading pods the password of `valkey.username`

`k8s/devops/workflowtemplate-roadmap-sweep.yaml` and `k8s/devops/workflowtemplate-roadmap-metrics.yaml` gain one `env` entry beside the other `devops-cli` key of the pod (`workflowtemplate-roadmap-sweep.yaml:77-81`), the shape #10168 (merged) gave `k8s/devops/workflowtemplate-roadmap-split.yaml`:

```yaml
- name: DEVOPS_CLI_VALKEY_PASSWORD
  valueFrom:
    secretKeyRef:
      name: devops-cli
      key: VALKEY_SWEEP_PASSWORD
      optional: true
```

The ConfigMap already sets `valkey.username: sweep` (`k8s/devops/configmap.yaml:149`), so the tier sends the `sweep` password of valkey-devops, which holds the `valkey:roadmap:*` patterns. The admission policy `roadmap-service-jobs` admits that key, on a Job and on a WorkflowTemplate (`k8s/devops/roadmap-service/admissionpolicy.yaml:340-347`, `:45-54`). `optional: true` keeps the pod schedulable before `devops k8s push-secrets` has written the Secret key, as the split template does. Validity: `uv run devops k8s lint k8s/devops` and the pre-commit hooks of the cluster manifests.

The five members of the census, each decided:

| Pod | Decision | Reason |
| :--- | :--- | :--- |
| `roadmap-sweep` (`k8s/devops/workflowtemplate-roadmap-sweep.yaml`) | given the password | Reads store `issue`: the sweep runs `SWEEP_ROWS` (`src/devops_cli/roadmap/sweep.py:65-69`), whose `open` row calls `write_status` (`src/devops_cli/roadmap/steps/open.py:312`) and so `store.issue(number, fresh=True)` (`src/devops_cli/roadmap/status_sync.py:333`) for every item it touches. |
| `roadmap-metrics` (`k8s/devops/workflowtemplate-roadmap-metrics.yaml`) | given the password | Reads the listing and label changes (`src/devops_cli/github/metrics.py:639`, `:700`), which count `fallback` on store `snapshot` for the same cause. |
| `roadmap-docs` (`k8s/devops/workflowtemplate-roadmap-docs.yaml`) | allowlisted, no edit | `devops roadmap step docs-audit` reads files and GitHub through the client (`src/devops_cli/roadmap/steps/docs_audit.py:814`) and reads no entry of the brain. |
| `roadmap-usage-errors` (`k8s/devops/workflowtemplate-roadmap-usage-errors.yaml`) | allowlisted, no edit | `run_usage_errors` reads Loki and GitHub through the client (`src/devops_cli/roadmap/steps/usage_errors.py:248`) and passes no listing to its reconciler (`:254`), so it reads no entry of the brain. |
| `roadmap-incident` (`k8s/devops/cronjob-roadmap-incident.yaml`) | allowlisted, no edit | The incident job reads and writes issues through the GitHub client (`src/devops_cli/roadmap/incident.py:179`, `:1209`) and the CronJob states that the pod holds no key of the cache Valkey (`k8s/devops/cronjob-roadmap-incident.yaml:17-20`). |

### Decision 2: One rule for the read result of a shared tier that does not answer

Add to `src/devops_cli/valkey/tiered.py`:

```python
def shared_tier_down() -> bool:
    """Whether the shared tier of the process failed to build or its breaker is open."""
    tier = shared_cache_tier()
    return shared_cache_tier_failed() if tier is None else tier.is_open
```

`TieredMapping.__getitem__` calls it at `:156` for its `down` in place of the expression it holds today, unchanged in behavior. `brain_issues._refusal` calls it at `:341-342`:

```python
else:
    return (BrainRead.FALLBACK if shared_tier_down() else BrainRead.SOURCE), BrainWrite.SKIPPED
```

So an issue read counts `fallback` when the shared tier exists and its breaker is open, or the tier could not be built, and `source` when the process holds no shared tier because `valkey.url` is unset or `install_shared_cache_tier(None)` turned it off. One case keeps the current reading: the tier exists, the command failed and the breaker does not open, a reply error that `exclude=[ValkeyCommandError]` keeps out of the breaker (`src/devops_cli/valkey/cache.py:107-113`). `tier.is_open` is false there and the read counts `source`, which is what `TieredMapping.__getitem__` counts for the same failure today.

The visibility read stays where it is: `_refusal` reads the visibility of GitHub only after `_tier_answers()`, so a process that holds no shared tier still sends no GitHub visibility read, and the write of an issue counts `skipped` as it does now.

### Decision 3: Pin the alert's numerator and its `for` with promtool

Two cases in `tests/fixtures/prometheus_rules/project_brain_tests.yaml`, in group `project-brain`, beside the existing case at `:148`:

1. A store whose hour holds only `result="source"` and `result="shared"` series, with `result="source"` above 10% of the reads: no `BrainValkeyFallback`. This is the case the issue asks for; it passes because the numerator holds only `result="fallback"`.
2. A `result="fallback"` series that starts 10 minutes before `eval_time`: no `BrainValkeyFallback`, because `for: 30m` has not elapsed.

`tests/prometheus/test_k8s_monitoring_alerting.py` builds the rules file of the fixture from `k8s/devops/monitoring/prometheus-rules-values.yaml` and runs `promtool test rules`, so the two cases run under `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`. The fixture holds the alert group's cases only, so the group's case budget stays well below the 1000 rounds it allows.

### Decision 4: The alert rule stays as it is

The numerator of the rule holds `result="fallback"` and nothing else, and the denominator holds every result with `> 0` on the store. A read that finds no key with a working tier counts `source` and dilutes the share rather than raising it. Changing the numerator would hide the share that the alert exists to report, and would leave the false `fallback` samples in the counter for the dashboard and for `BrainValkeyFallback`'s runbook.

## Rejected alternatives

- **Make the alert ignore a cache miss** (the Proposed design of the issue). A miss with a working tier is `source` already (`src/devops_cli/valkey/tiered.py:156-157`), and the numerator of the rule holds only `result="fallback"`, so no filter on the rule separates a miss from an error: the read that counts `fallback` in this incident is a read whose tier did not authenticate.
- **Raise the 10% threshold or the `for: 30m`.** The incident is a real false `fallback`, not a threshold too low: every issue read of the sweep pod counted as a fallback. A higher threshold also hides a real Valkey failure.
- **Turn the cache tier off in the sweep pod** (`install_shared_cache_tier(None)`), as the agent phase does. The sweep is a trusted pod of the Service with the App key and the `sweep` ACL user, and it reads the issues of every repository every five minutes; #10168 (merged) gave `roadmap-split` its credential for the same reason. Its cache tier is meant to be used.
- **Give `DEVOPS_CLI_VALKEY_PASSWORD` to every pod of the perimeter.** Three of the five members of the census read no entry of the brain and one of them holds no key of the cache Valkey by design. The credential follows the read of the brain, not the namespace.

## Risks / Trade-offs

- The two pods now authenticate to valkey-devops as the `sweep` ACL user that the ConfigMap already names (`k8s/devops/configmap.yaml:149`). That user holds the `valkey:roadmap:*` patterns that the issue reads use, so the change adds no ACL pattern. The pod label `valkey-client: "true"` already admitted the pods to the cache port.
- The change does not lower the count of `fallback` samples for the three allowlisted pods if one of them later reads the brain. The open question below records that.
- `shared_tier_down()` makes one extra call of `shared_cache_tier()` in `_refusal` where the code holds the tier already. The call is a module lookup of the installed tier, with no I/O.

## Open Questions

- Should the other pods of the `roadmap-` jobs that hold no key of the cache Valkey (`roadmap-docs`, `roadmap-usage-errors`, `roadmap-incident`) keep their cache tier as configured? A future read of the brain in one of them would count `fallback` for a tier that never had a credential. A guard over the set of pods that mount `devops-cli-config`, or a tier that falls back to `source` when the process holds no password, would settle it; both widen this change and are left for a follow-up.
- The alert says `store issue` in the incident and would also fire for store `snapshot` from the same cause before this change. No separate issue is open for store `snapshot` in the snapshot of this run.
