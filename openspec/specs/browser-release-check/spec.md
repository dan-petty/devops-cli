# browser-release-check Specification

## Purpose

The scheduled in-cluster check that the Playwright client of the Service and the browser server have the same major and minor release, and the alert on a failed check. A difference in either direction makes the server answer HTTP 428 to each page fetch, and the page-fetch alert can wait hours for traffic.

## Requirements

### Requirement: The release check runs on a schedule

CronJob `browser-release-check` in namespace `devops` SHALL run `devops k8s browser-check --in-cluster` every 15 minutes in the Service image, so that its Playwright client is the client of the Service. It SHALL run one Job at a time, with `backoffLimit: 0`, `activeDeadlineSeconds: 900` and `ttlSecondsAfterFinished: 900`.

#### Scenario: The manifest is in the render and passes the validators

- **WHEN** `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` run
- **THEN** both commands pass with CronJob `browser-release-check` in the render of `k8s/devops`

#### Scenario: A release mismatch fails the Job

- **WHEN** a Job of the CronJob runs while the client and the server have a different major or minor release
- **THEN** the server answers HTTP 428, the check exits 1, and the Job ends failed

### Requirement: The release check pod reaches the browser server

The pod of CronJob `browser-release-check` SHALL carry the label `browser-client: "true"`, which NetworkPolicy `browser-check-client` selects for TCP 3000 of the browser Service, and SHALL mount no ServiceAccount token.

#### Scenario: The pod label is in the render

- **WHEN** `uv run devops k8s lint k8s/devops` runs
- **THEN** it passes with the pod template of the CronJob in the render of `k8s/devops`

### Requirement: A failed check fires the alert

Alert `BrowserReleaseCheckFailing` in the rule group `browser` of `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL fire with warning severity when `kube_job_status_failed{namespace="devops", job_name=~"browser-release-check-.+"}` is above 0. Its summary SHALL name the failed Job, and its description SHALL name the log of the Job, the command `devops k8s browser-check` and HTTP 428 as the release mismatch. It MUST NOT fire for a Job of another name or for a Job with 0 failures.

#### Scenario: A failed Job fires

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a failed Job of CronJob `browser-release-check`
- **THEN** the case shows one `BrowserReleaseCheckFailing` alert with the Job name and the severity `warning`

#### Scenario: Another Job and a successful Job stay quiet

- **WHEN** the same promtool run evaluates a failed Job of another name and a `browser-release-check` Job with 0 failures
- **THEN** the case shows no `BrowserReleaseCheckFailing` alert

#### Scenario: The alert clears

- **WHEN** the promtool case holds a failed Job series that ends, and the run evaluates the rule after the series ends
- **THEN** the alert fires while the series holds 1 and shows no alert after the series ends

### Requirement: The Alerting table of the cluster README names the alert

The Alerting table of `k8s/README.md` SHALL hold a row for `BrowserReleaseCheckFailing`, with the severity, the wait and the first step of the runbook.

#### Scenario: The alerting table test passes

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py::test_every_active_product_alert_has_a_row_in_the_alerting_table` runs
- **THEN** the test passes

### Requirement: The guide names the check and the alert

The Browser server section of `docs/CLUSTER.md` SHALL name CronJob `browser-release-check` and alert `BrowserReleaseCheckFailing`, and its Alerts table SHALL hold a row for the alert. The section MUST NOT say that a client update waits for a person or that an update of the server first prevents the gap.

#### Scenario: The old text is gone

- **WHEN** `rg -n 'waits for a person|update the server first' docs/CLUSTER.md` runs
- **THEN** the command exits 1 and finds no line

#### Scenario: The new names are in the guide

- **WHEN** `rg -n 'browser-release-check|BrowserReleaseCheckFailing' docs/CLUSTER.md` runs
- **THEN** the command finds the CronJob name in the release bullet and the alert name in the release bullet and in the Alerts table
