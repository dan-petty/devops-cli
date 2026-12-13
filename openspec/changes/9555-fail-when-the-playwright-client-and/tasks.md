# Tasks

## 1. The scheduled check (manifest)

- [ ] 1.1 Add `k8s/devops/cronjob-browser-release-check.yaml` with the CronJob shape of design.md: schedule `*/15 * * * *`, `concurrencyPolicy: Forbid`, `backoffLimit: 0`, `ttlSecondsAfterFinished: 900`, `activeDeadlineSeconds: 900`, the Service image `ghcr.io/dan-petty/devops-cli/service:set-by-environment`, the args `["k8s", "browser-check", "--in-cluster"]`, the pod label `browser-client: "true"`, no ServiceAccount token, `priorityClassName: batch`, and the kube-linter annotations of `k8s/devops/cronjob-valkey-roadmap-check.yaml`. List the file in `k8s/devops/kustomization.yaml` with the other CronJob files.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. The release check alert (behavior)

- [ ] 2.1 Add the four cases of design.md to `tests/fixtures/prometheus_rules/browser_tests.yaml`: a failed `browser-release-check-29000000` Job with `kube_job_status_failed` 1 fires one `BrowserReleaseCheckFailing` alert with the Job name and `severity: warning`; a failed `repos-drift-29000000` Job stays quiet; a `browser-release-check-29000000` Job with 0 failures stays quiet; and a failed Job series that ends shows the alert while the series holds 1 and no alert after it ends. Use the summary and description of design.md exactly. The new cases fail until task 2.2 adds the rule, so run the verification of task 2.2.
- [ ] 2.2 Add `BrowserReleaseCheckFailing` to the group `browser` of `k8s/devops/monitoring/prometheus-rules-values.yaml` with the expression, `for: 0m`, the `warning` severity and the annotations of design.md. Extend the comment above the group to name the scheduled release check and its Job status. Add the row of `BrowserReleaseCheckFailing` to the Alerting table of `k8s/README.md` after the row of `BrowserUnavailable`: a Job of CronJob `browser-release-check` failed, the Playwright client of the Service and the browser server may have different major or minor releases, `—` in the For column (the rule has `for: 0m`), `warning`, and the first step reads `kubectl -n devops logs job/{{ $labels.job_name }}` and runs `devops k8s browser-check`. The test of the Alerting table fails without this row.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. The documents (documents)

- [ ] 3.1 Add the row of `BrowserReleaseCheckFailing` to the Alerts table of the Browser server section of `docs/CLUSTER.md`, and name the scheduled check and its alert in the sentence above the table.
  - Verification: `$ rg -n 'BrowserReleaseCheckFailing' docs/CLUSTER.md`
- [ ] 3.2 Replace the bullet "The release." of the Browser server section of `docs/CLUSTER.md` with the corrected text: the client and the server must have the same major and minor release of Playwright, the rule applies in the two directions, the two pins are the client in `pyproject.toml` and the server in `k8s/bases/browser` of `dan-petty/infra`, Renovate merges each client update also when it is a minor or major update (#9307), each update of one of them gives HTTP 428 until the other one is live, and CronJob `browser-release-check` runs `devops k8s browser-check --in-cluster` every 15 minutes with alert `BrowserReleaseCheckFailing`. Do not write `waits for a person` or `update the server first`.
  - Verification: `$ ! rg -n 'waits for a person|update the server first' docs/CLUSTER.md`
  - Verification: `$ rg -n 'browser-release-check|BrowserReleaseCheckFailing' docs/CLUSTER.md`
- [ ] 3.3 Name the new pod in the three texts that list the pods with the label `browser-client: "true"`. In the Access bullet of the Browser server section of `docs/CLUSTER.md`, add the pod of CronJob `browser-release-check` to the sentence that starts "The pods of `roadmap-service`". In `k8s/devops/networkpolicy-research.yaml`, add the same pod to the comment on lines 1-7 (the pods that call the browser server, and the pods that get neither port) and to the comment on lines 56-59 (the pods that the egress policy `browser-check-client` selects). Change comments only: no policy, selector or rule changes. The CronJob pod gets TCP 3000 through the existing selector of `browser-check-client`, so the new pod needs no new policy.
  - Verification: `$ rg -n 'browser-release-check' docs/CLUSTER.md k8s/devops/networkpolicy-research.yaml`
  - Verification: `$ git diff origin/main...HEAD -- k8s/devops/networkpolicy-research.yaml` shows comment lines only.
- [ ] 3.4 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 9555-fail-when-the-playwright-client-and --strict`

## 4. Integration checks

- [ ] 4.1 Run the Renovate auto-merge invariant test on the unchanged `.github/renovate.json`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_workflow_contracts.py::test_renovate_config_enables_automerge_without_approval_gates`
- [ ] 4.2 Confirm that the change adds no test that holds a Playwright release or compares the client and server pins across files: `git diff origin/main...HEAD -- tests` shows only the new promtool cases in `tests/fixtures/prometheus_rules/browser_tests.yaml`, and no test reads `pyproject.toml` or a server manifest for a Playwright release.
  - Verification: `$ git diff origin/main...HEAD -- tests`
- [ ] 4.3 Run the full static gate.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request: `uv run devops openspec archive 9555-fail-when-the-playwright-client-and`.
- Pending an agent: from 1 hour after the release to the end of the Prometheus retention window, run `kubectl -n devops get jobs -l app.kubernetes.io/name=browser-release-check` and `uv run devops prometheus query 'ALERTS{alertname="BrowserReleaseCheckFailing"}'`, then make the extra Job with `kubectl -n devops create job browser-release-check-mismatch --from=cronjob/browser-release-check --dry-run=client -o json | jq '.spec.template.spec.containers[0].image = "ghcr.io/dan-petty/devops-cli/service:v0.327.3"' | kubectl -n devops apply -f -` (`kubectl create job` does not accept `--from` and `--image` together; the client of that release is Playwright 1.65.3: `git show v0.327.3:pyproject.toml | grep '"playwright=='`), wait up to 30 minutes, and run the query again. Post in one comment the latest scheduled Job with `COMPLETIONS 1/1` and no alert before the extra Job, and `BrowserReleaseCheckFailing` firing for Job `browser-release-check-mismatch` after it. Then delete the extra Job: `kubectl -n devops delete job browser-release-check-mismatch`.
