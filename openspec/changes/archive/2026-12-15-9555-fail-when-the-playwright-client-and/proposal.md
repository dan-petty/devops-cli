# Proposal

## Why

Renovate auto-merges each update of the Playwright client pin (#9307), and the browser server release moves on its own in `dan-petty/infra` and `dan-petty/homelab`. A client minor update can therefore go live before the server has the same minor, and the server then answers HTTP 428 to each page fetch. On 2026-12-11 the Service ran the 1.66.0 client for about 18 hours before the first failed fetch, and the only alert counted failed fetches, so it fired at 23:09Z. No automatic step compares the two releases, in either direction (#9555).

## What Changes

- Add `k8s/devops/cronjob-browser-release-check.yaml`, a CronJob `browser-release-check` in namespace `devops`. It runs `devops k8s browser-check --in-cluster` every 15 minutes with the Service image, one Job at a time, with no retry, a 900 s deadline and a 900 s time to live. Its pod carries `browser-client: "true"`, so NetworkPolicy `browser-check-client` admits TCP 3000 of the browser server. List the file in `k8s/devops/kustomization.yaml`.
- Add alert `BrowserReleaseCheckFailing` to the group `browser` of `k8s/devops/monitoring/prometheus-rules-values.yaml`. It fires when `kube_job_status_failed{namespace="devops", job_name=~"browser-release-check-.+"}` is above 0, so it needs no page fetch and detects the mismatch in the two directions.
- Add the promtool cases of the alert to `tests/fixtures/prometheus_rules/browser_tests.yaml`: a failed Job fires, a Job of another name stays quiet, a Job with 0 failures stays quiet, and the alert clears after the failed Job series ends.
- Add the row of `BrowserReleaseCheckFailing` to the Alerting table of `k8s/README.md` and to the Alerts table of the Browser server section of `docs/CLUSTER.md`.
- Name the pod of the CronJob in the three texts that list the pods with the label `browser-client: "true"`: the Access bullet of the Browser server section of `docs/CLUSTER.md`, and the two comments of `k8s/devops/networkpolicy-research.yaml` (the header and the comment above `browser-check-client`). These are comment and document edits only, and no policy changes: the existing selector of `browser-check-client` already admits the new pod.
- Replace the bullet "The release." of the Browser server section of `docs/CLUSTER.md`. Renovate merges each client update, also a minor or major update (#9307). The client and the server must have the same major and minor release in the two directions, and each update of one of them gives HTTP 428 until the other one is live. The bullet names the new CronJob and its alert.
- The change carries a spec delta because the CronJob and the Prometheus alert are behavior that a consumer observes. It fits one pull request. It changes no dependency, no workflow, no `.github/renovate.json` rule and no path under `src/`.

## Capabilities

### New Capabilities

- `browser-release-check`: the scheduled in-cluster check that the Playwright client of the Service and the browser server have the same major and minor release, and the alert on a failed check. It combines the CronJob and its alert as `repos-drift-alerts` combines the nightly drift Job and its alerts. The existing `browser-alerts` capability keeps the page-fetch and Deployment alerts.

### Modified Capabilities

None.

## Impact

- `k8s/devops/cronjob-browser-release-check.yaml` (new) and `k8s/devops/kustomization.yaml`.
- `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- `tests/fixtures/prometheus_rules/browser_tests.yaml`.
- `k8s/README.md` and `docs/CLUSTER.md`.
- `k8s/devops/networkpolicy-research.yaml` (two comments only, no policy change).
- No code under `src/`, no dependency, no image pin, no workflow and no Renovate rule changes. `.github/renovate.json` keeps `automerge: true` and `platformAutomerge: true`.

## Feasibility

Confirmed in this checkout on 2026-12-13. The checkout has no cluster and no Prometheus, so the live numbers of the issue (the 428 lines, the fetch counter and the alert times) are the issue's own measurement and are not measured again here.

- The client pin moved by a minor: `grep '"playwright==' pyproject.toml` gives `1.66.0`, `git show v0.327.3:pyproject.toml | grep '"playwright=='` gives `1.65.3`, and `git show v0.327.4:pyproject.toml | grep '"playwright=='` gives `1.66.0`. So an image of an earlier release has another minor client.
- No automatic check compares the two releases: `grep -c -i playwright k8s/devops/monitoring/prometheus-rules-values.yaml` gives 0, and `grep -rl 'browser-release-check' k8s src docs tests` gives no path. The one workflow that names Playwright is a comment about the browser layout checks (`.github/workflows/ci.yml:172`), not a release check.
- The check already exists and fails on a release mismatch: `src/devops_cli/commands/k8s/browser_check.py:143` runs `_check_server(in_cluster_server())` in the in-cluster mode, and `src/devops_cli/ai/page_browser.py:43` to `:45` and `:192` give the reason `the client and the server have different Playwright releases (HTTP 428)`. `src/devops_cli/k8s/browser_check.py:169` to `:197` (the functions `_public_page`, `_internal_address` and `_socket`) each turn a `PageTextError` into a failed row, and the command exits 1.
- The cluster already serves the series that the alert reads: `kube_job_status_failed` is in `SERVED_SERIES` at `tests/prometheus/test_k8s_monitoring_alerting.py:428`, and the rule `OpenRouterReconcileJobFailed` at `k8s/devops/monitoring/prometheus-rules-values.yaml:636` uses the same shape over a Job name.
- The pod reaches the server with the label: NetworkPolicy `browser-check-client` at `k8s/devops/networkpolicy-research.yaml:64` to `:80` selects `browser-client: "true"` for TCP 3000 of namespace `research`. The CronJob shape that the change copies is `k8s/devops/cronjob-valkey-roadmap-check.yaml`.
- The wrong text is in the bullet "The release." of the section "Browser server" of `docs/CLUSTER.md` (line 252 at this head). The alert tables are the table of the section "Alerts" of `docs/CLUSTER.md` and the Alerting table at `k8s/README.md:305`. The test `test_every_active_product_alert_has_a_row_in_the_alerting_table` at `tests/prometheus/test_k8s_monitoring_alerting.py:957` fails until `k8s/README.md` holds the new row.
- The rule of Playwright is the issue's quote of `src/remote/playwrightServer.ts` in Playwright 1.66.0: it compares the first two parts of the client release with its own and refuses a difference. The client of this repository documents the same rule at `src/devops_cli/ai/page_browser.py:3`.

## Existing Tool Considered

Playwright (`https://github.com/microsoft/playwright`, Apache-2.0, maintained) is in use. The alternatives block of the issue (2026-12-12) records that no tool compares the two releases, because Playwright checks only at connect. This change adds no tool and no comparison code: it runs the existing `devops k8s browser-check` on a schedule and reads the Job status that kube-state-metrics already serves. The cost is one manifest, one rule, four promtool cases and two document rows, about 20,000 tokens and about one day to write, keep and fix. It deletes no internal code; it replaces the wrong bullet in `docs/CLUSTER.md`.
