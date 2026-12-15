# Design

## Context

See `proposal.md` for the motivation. The current state that shapes the approach:

- Renovate auto-merges each client update, and the invariant test keeps it so. `.github/renovate.json:8` to `:11` holds `automerge: true`, `automergeType: "pr"` and `platformAutomerge: true`.
- The client pin is `playwright==1.66.0` in `pyproject.toml:96`. The server pin is the npm `playwright` in `k8s/bases/browser/package.json` of `dan-petty/infra`, and the running release is the infra tag in `k8s/research/kustomization.yaml` of `dan-petty/homelab`.
- `devops k8s browser-check --in-cluster` already runs the checks in the process and starts no Job: `src/devops_cli/commands/k8s/browser_check.py:143` calls `_check_server(in_cluster_server())`. A release mismatch raises `PageTextError` with the reason `the client and the server have different Playwright releases (HTTP 428)` (`src/devops_cli/ai/page_browser.py:43` to `:45` and `:192`), and `src/devops_cli/k8s/browser_check.py:169` to `:197` (the functions `_public_page`, `_internal_address` and `_socket`) each turn it into a failed row, so the command exits 1.
- NetworkPolicy `browser-check-client` selects the pods with the label `browser-client: "true"` for TCP 3000 of namespace `research` (`k8s/devops/networkpolicy-research.yaml:64` to `:80`). The CronJob pod needs that label.
- kube-state-metrics serves `kube_job_status_failed`, which is in `SERVED_SERIES` (`tests/prometheus/test_k8s_monitoring_alerting.py:428`). The rule `OpenRouterReconcileJobFailed` (`k8s/devops/monitoring/prometheus-rules-values.yaml:636`) is the existing shape over a Job name.
- The wrong guide text is in the bullet "The release." of the section "Browser server" of `docs/CLUSTER.md` (line 252 at this head). The alert tables are the table of the section "Alerts" of `docs/CLUSTER.md` and the Alerting table at `k8s/README.md:305`, and `test_every_active_product_alert_has_a_row_in_the_alerting_table` (`tests/prometheus/test_k8s_monitoring_alerting.py:957`) fails until the new row exists.

## Goals / Non-Goals

**Goals:**

- Detect a client and server release mismatch in both directions within 30 minutes of a sync, with no page fetch traffic.
- Fire one warning alert on the first failed check, and keep it quiet while the releases match.
- Correct the guide and add the alert to both alert tables.

**Non-Goals:**

- Prevent the mismatch. Option C of the issue (one source for both releases) changes `dan-petty/infra` and `dan-petty/homelab`, and the issue says to file it as a separate item.
- Add a required CI check on the client pin. Option B of the issue needs read access to `dan-petty/homelab`, which no workflow of this repository has, and it compares pins across files.
- Change the Playwright pins, the Renovate rules, or any path under `src/`.

## Decisions

### 1. A CronJob every 15 minutes in namespace `devops`

Add `k8s/devops/cronjob-browser-release-check.yaml` and list it in `k8s/devops/kustomization.yaml`. The CronJob copies the shape of `k8s/devops/cronjob-valkey-roadmap-check.yaml`:

- `metadata.name: browser-release-check`, labels `app.kubernetes.io/name: browser-release-check` and `app.kubernetes.io/part-of: devops-cli-stack`.
- `spec.schedule: "*/15 * * * *"`, `concurrencyPolicy: Forbid`.
- `jobTemplate.spec.backoffLimit: 0`, `ttlSecondsAfterFinished: 900`, `activeDeadlineSeconds: 900`.
- `jobTemplate.spec.template.metadata.labels` holds `app.kubernetes.io/name: browser-release-check`, `app.kubernetes.io/part-of: devops-cli-stack` and `browser-client: "true"`.
- `restartPolicy: Never`, `priorityClassName: batch`, `serviceAccountName: devops-cli`, `automountServiceAccountToken: false`, the restricted security context of the valkey check.
- The container `check` runs the image `ghcr.io/dan-petty/devops-cli/service:set-by-environment` with `args: ["k8s", "browser-check", "--in-cluster"]`, a read-only root, no capability, the `tmp`, `home` and `config` volumes of the valkey check, and requests of 50m CPU and 128Mi with limits of 500m and 512Mi.
- The kube-linter annotations of the valkey check for the TTL, the liveness probe and the readiness probe.

The Service image is the client that the Service uses. Argo CD Image Updater moves the image by name, so the CronJob runs the same client as the Service (the section "Service Image Updates" of `docs/CLUSTER.md`, lines 379 and 381 at this head). The 15-minute schedule meets the 30-minute detection criterion. `concurrencyPolicy: Forbid` and the 900 s deadline keep one check at a time.

### 2. Alert on the Job status of the CronJob

Add `BrowserReleaseCheckFailing` to the group `browser` of `k8s/devops/monitoring/prometheus-rules-values.yaml`:

```yaml
          - alert: BrowserReleaseCheckFailing
            expr: >-
              kube_job_status_failed{namespace="devops", job_name=~"browser-release-check-.+"} > 0
            for: 0m
            labels:
              severity: warning
            annotations:
              summary: "Browser release check Job {{ $labels.job_name }} failed"
              description: "The scheduled browser release check failed, so the Playwright client of the Service and the browser server may have different major or minor releases. Read the Job log with kubectl -n devops logs job/{{ $labels.job_name }}, then run devops k8s browser-check. HTTP 428 means that the releases differ (k8s/README.md, Alerting)."
```

The rule fires on the first failed Job. It needs no page fetch. A Job of another name does not match. A successful Job has `kube_job_status_failed` 0, so the rule stays quiet. The CronJob deletes a failed Job after 900 s, so the alert clears within about 15 minutes and a later failed Job fires it again.

Add the cases to `tests/fixtures/prometheus_rules/browser_tests.yaml`:

- A failed Job of `browser-release-check-29000000` with `kube_job_status_failed` 1 fires one alert with the Job name and `severity: warning`.
- A failed Job of `repos-drift-29000000` stays quiet.
- A `browser-release-check-29000000` Job with `kube_job_status_failed` 0 stays quiet.
- A failed Job series that ends shows the alert while the series holds 1 and no alert after it ends.

The fixture keeps the file's `rule_files: [browser.rules.yaml]` and `evaluation_interval: 1m`. The existing `RULE_GROUP_TESTS` entry for the group `browser` already runs the file.

### 3. The alert table row and the guide correction

Add the row to the Alerting table of `k8s/README.md` and to the Alerts table of the Browser server section of `docs/CLUSTER.md`. Replace the bullet "The release." of `docs/CLUSTER.md` (line 252 at this head) with text that names the two directions, the two pins, the Renovate auto-merge, CronJob `browser-release-check` and alert `BrowserReleaseCheckFailing`. The bullet must not hold `waits for a person` or `update the server first`.

### 4. No change under `src/`

The check, the error reason and the exit status already exist. The change adds no code, no option and no message. It deletes no code; it replaces the wrong guide bullet.

## Rejected alternatives

- **Option B: a required CI check on the client pin.** No workflow of this repository names the private repositories: `grep -rli 'dan-petty/homelab' .github/workflows | wc -l` gives 0 and the same for `dan-petty/infra` gives 0. The job needs a new cross-repository read credential. The check would also read and compare the two pins across files, which the owner rule in the issue and the repository rule against a test that holds a manifest value refuse. The issue makes B conditional on existing access.
- **Option C: one source for the two releases.** It moves the browser server out of the shared base `k8s/bases/browser` and changes `dan-petty/infra` and `dan-petty/homelab` (the first paragraph of the section "Browser server" of `docs/CLUSTER.md`, line 246 at this head, names the two repositories). The issue says to file it as a separate item, so this change does not do it.
- **An Argo CD PostSync hook only.** The hook of the `devops` Application runs on a sync of that application. The research stack that runs the server is in `dan-petty/homelab`, and this repository holds no environment tree for it. A server move would start no hook. The 15-minute CronJob also finds a server move, and a client move.
- **A Pushgateway or a custom exporter.** The cluster already exposes the Job status to Prometheus through kube-state-metrics, and the repository already has the rule shape (`k8s/devops/monitoring/prometheus-rules-values.yaml:636`). A Pushgateway adds a component and a shell wrapper for no new signal.
- **An alert on `PageTextFetchesFailing`.** It counts page fetches, so it fires only after the Service fetches a page. The issue records about 18 hours from the release difference to the first fetch, and 4 starts in 9 hours at the floor of 5 failed fetches. The issue also records that the alert has no defect, so this change leaves it as it is.

## Risks / Trade-offs

- **The alert clears while the mismatch continues.** The 900 s TTL deletes the failed Job, and the alert clears until the next scheduled Job fails again. Mitigation: the 15-minute schedule fails again within 15 minutes, and the alert is not a one-time latch. The review agent checks both states after the release.
- **A check that fails for another reason also fires the alert.** A down server, a network failure or a check timeout ends the Job failed. Mitigation: the description says the releases may differ and names the Job log and the check, so the reader sees the cause. `BrowserUnavailable` covers a server with no replica.
- **The CronJob image lags the Service.** If Image Updater has not moved the CronJob image, the check can use an older client and fire a false alert. Mitigation: the image name is the same `service:set-by-environment` that Image Updater patches for the Service, and the same mechanism already moves CronJob `devops-cli` (the section "Service Image Updates" of `docs/CLUSTER.md`, lines 379 and 381 at this head).
- **The check runs the full browser test every 15 minutes.** It loads a public page, probes the internal targets and opens loopback sockets. The load is small, one pod at a time, with the `batch` priority class. The browser server serves 4 clients (the bullet "The limits." of `docs/CLUSTER.md`, line 256 at this head).

## Migration Plan

Argo CD syncs the new CronJob and the new rule with the `devops` application. No data moves and no Secret changes. A rollback removes the CronJob and the rule; the page-fetch alert stays as it is.

## Open Questions

None. The issue records the live numbers; this checkout has no cluster, so the plan does not measure them again.
