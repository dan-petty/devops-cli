# research-sweep Specification

## Purpose
How `devops research sweep` runs its deterministic rule first for actionable pin findings and then runs the research judge on new unfiled findings and release records, with a digest of every finding and judged record, a gauge of open findings by severity, and an alert rule for critical findings.

## Requirements

### Requirement: Actionable finding files one intake candidate
The sweep SHALL file exactly one intake candidate for each finding with severity critical or high that no issue body carries a marker for. The candidate SHALL end with the marker line `research-finding: <source id>`.

#### Scenario: First sweep of an actionable finding
- **WHEN** the sweep runs with `--confirm` on a high-severity finding and no issue body holds its marker
- **THEN** intake files one issue whose body holds the advisory ids and URLs and ends with the marker of the finding

#### Scenario: Plan without confirm
- **WHEN** the sweep runs without `--confirm` on an actionable finding
- **THEN** intake decides the candidate and no issue is written

### Requirement: Second sweep skips a filed finding
The sweep SHALL file no candidate for a finding whose marker an issue body already holds, open or closed.

#### Scenario: Second sweep of the same finding
- **WHEN** the sweep runs again on the same finding and the issue search returns its marker
- **THEN** the sweep files no candidate, calls no model, and prints one digest line that says the finding was filed before in that issue

### Requirement: Non-actionable finding stays in the digest
The sweep SHALL print a digest line and file no candidate for a finding whose severity is lower than high.

#### Scenario: Low-severity finding
- **WHEN** the sweep runs on a low-severity finding
- **THEN** the sweep prints one digest line that says the finding is not actionable and makes no intake call

### Requirement: Dry run makes no request
The sweep SHALL make no external request with `--dry-run`, and SHALL return a report of the same type as a real run with the list of requests that a real run makes.

#### Scenario: Dry run
- **WHEN** the sweep runs with `--dry-run`
- **THEN** no OSV, GitHub search, intake, metric or alert request leaves the process, and the report lists the OSV requests, the issue search and the requests of intake

### Requirement: Candidate body has public advisory data only
The sweep MUST put the advisory ids and their URLs in the candidate body, MUST NOT put a path of the inventory, a private host name or a private address there, and SHALL stop before any request when a candidate looks like it holds a secret.

#### Scenario: Finding with a private inventory path
- **WHEN** the sweep builds the candidate of a finding whose inventory file path holds a private host name and address
- **THEN** the title and the body hold the advisory id, its aliases and their URLs, and neither the host name nor the address

#### Scenario: Candidate that looks like a secret
- **WHEN** the summary of an advisory holds a token
- **THEN** the sweep raises a security error and sends no request

### Requirement: Intake keeps its duplicate flag
The sweep SHALL never drop a candidate and SHALL never close an issue. A candidate that intake skips SHALL stay in the digest with the reason, and a possible duplicate that intake flags SHALL stay in the entry.

#### Scenario: Intake skips a candidate
- **WHEN** intake skips the candidate of a finding
- **THEN** the digest line of the finding says that intake skipped it and gives the reason, and no issue is closed

### Requirement: Digest reports each finding
The sweep SHALL print a digest with one line for each finding that names its result, and a summary line.

#### Scenario: Digest with one filed and one skipped finding
- **WHEN** the sweep handles one actionable finding and one non-actionable finding
- **THEN** the digest has one line for each finding, and each line names its result

### Requirement: Gauge of open findings by severity
The sweep SHALL set the gauge `devops_cli_research_open_findings` with one value for each severity of the scale, with zero for a severity without a finding, and SHALL set no value when a lookup got no answer.

#### Scenario: Findings of two severities
- **WHEN** the sweep ends with one critical and one low finding
- **THEN** the gauge has the value 1 for critical and for low, and 0 for high, medium and info

### Requirement: Alert on critical findings
The alert rule `ResearchCriticalFindings` SHALL fire at severity critical when the last value of the critical gauge in the last 7 days is above zero, and SHALL stay quiet after a sweep set zero.

#### Scenario: Critical finding, then a clean sweep
- **WHEN** the gauge has the value 2 and a later sweep sets 0
- **THEN** the rule fires before the later sweep and is quiet after it

### Requirement: Sweep reads mapped inventory and watch list
`devops research sweep` SHALL build its inventory with `mapped_inventory`, read `.devops/research-watch.toml`, pass `watch` to `sweep_dry_run` for `--dry-run` and to `find_advisories` for real runs, and pass the findings through `run_sweep` to `record_open_findings`.

#### Scenario: Sweep checks mapped watch entries and records critical findings
- **WHEN** `devops research sweep` runs on a repository with a `[[watch]]` entry carrying an `osv_ecosystem` and `osv_name` or a `repo`
- **THEN** `find_advisories` receives the mapped inventory and parsed `WatchList`, and `record_open_findings` records the severities from `run_sweep`

#### Scenario: Sweep dry run lists OSV and GitHub requests for the watch list
- **WHEN** `devops research sweep --dry-run` runs on a repository with a `[[watch]]` entry carrying `osv_ecosystem`, `osv_name`, and `repo`
- **THEN** the dry-run requests list both `api.osv.dev/v1/querybatch` and the repository `security-advisories` endpoint

### Requirement: Candidate limit for one run
The sweep SHALL file at most `research.max_candidates_per_sweep` candidates in one run, with default 10, prioritizing critical findings before high findings and then by advisory id, and SHALL leave the other actionable findings for the next run with their number in the digest.

#### Scenario: More actionable findings than the limit
- **WHEN** `uv run pytest tests/research/test_sweep.py -k max_candidates` runs with 12 new actionable findings and the default setting
- **THEN** the test passes with 10 intake calls (critical before high, then by advisory id) and a digest line that gives 2 findings left, and the same test fails on the base revision

### Requirement: CronJob manifest joins the devops stack
The devops product base SHALL hold `k8s/devops/cronjob-research-sweep.yaml` (`CronJob` `research-sweep`, schedule `0 */6 * * *`, `concurrencyPolicy: Forbid`, no `suspend: true`), named by `k8s/devops/kustomization.yaml`, so `devops k8s deploy-stack` applies it in the build of the product base before the Helm step.

#### Scenario: Hooks, kustomize, and deploy-stack validate the CronJob
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml`, `uv run pre-commit run kube-linter --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml` and `uv run devops kustomize build k8s/devops` run on the branch
- **THEN** both hooks exit 0, and `kustomize build` renders `CronJob` `research-sweep` with schedule `0 */6 * * *` and `concurrencyPolicy: Forbid` without `suspend: true`

### Requirement: CronJob pod runs confirmed sweep with scoped Secret keys
The `research-sweep` pod MUST clone `dan-petty/devops-cli` into `/work/repos` via an init container, run `devops research sweep --root /work/repos/dan-petty/devops-cli --confirm`, set `OTEL_SERVICE_NAME=research-sweep`, and read `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` via `secretKeyRef` without `envFrom` or `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`.

#### Scenario: Kustomize build shows pod command, telemetry name, and Secret keys
- **WHEN** `uv run devops kustomize build k8s/devops` runs on the branch
- **THEN** the output holds `--root /work/repos/dan-petty/devops-cli --confirm`, the `repos clone` init container, the `work` `emptyDir`, `OTEL_SERVICE_NAME` set to `research-sweep`, and both `secretKeyRef` keys without `envFrom` or `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK`

### Requirement: Alert when the research sweep schedule stopped
The rule `ResearchSweepNotRunning` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL fire at severity `warning` when `devops_cli_research_open_findings{job="research-sweep"}` had a sample in the last 7 days and none in the last day, and SHALL stay quiet before the first run or when a sample is within 1 day.

#### Scenario: Promtool verifies firing and quiet states
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k "research or promtool"` runs the cases in `tests/fixtures/prometheus_rules/research_tests.yaml`
- **THEN** `ResearchSweepNotRunning` fires at severity `warning` when the sample is two days old and stays quiet when a sample is one hour old or absent

### Requirement: CronJob pod runs as a user above 10000
The `research-sweep` pod SHALL run as user ID and group ID 10001 with `fsGroup` 10001, so that the IaC scan of the repository reports no KSV-0020 and no KSV-0021 for `k8s/devops/cronjob-research-sweep.yaml` and `.trivyignore.yaml` holds no entry of those rules for it. The service image SHALL start the clone and the sweep as that user with a read-only root filesystem and no capability.

#### Scenario: The IaC scan reports no user ID finding
- **WHEN** `trivy config --ignorefile /dev/null --format json -q k8s/devops/cronjob-research-sweep.yaml` runs on the branch
- **THEN** the report holds no finding of KSV-0020 and no finding of KSV-0021

#### Scenario: The pod steps run as user 10001
- **WHEN** `podman run --user 10001:10001 --read-only --cap-drop ALL` starts the service image with `/tmp`, `/home/devops` and `/work` as writable `tmpfs` volumes and runs `repos clone` and then `research sweep --root /work/repos/dan-petty/devops-cli`
- **THEN** both commands exit 0

### Requirement: Rule first
The research sweep SHALL send each actionable finding that no issue carries to intake before it calls the judge.

#### Scenario: Actionable finding with no issue
- **WHEN** the collectors return one actionable finding that no issue carries and no other new record
- **THEN** intake records one candidate and the judge model records zero calls

### Requirement: Second sweep on the same records
The research sweep SHALL make no judge call when no record is new.

#### Scenario: Second sweep on the same records
- **WHEN** a second sweep runs on the same records with the cache Valkey available
- **THEN** the judge model records zero calls

### Requirement: Changed text
The research sweep SHALL judge a record again when its id is known and its text changed.

#### Scenario: Changed text for a known id
- **WHEN** the collectors return a record whose id the sweep judged before with different text
- **THEN** the judge model records one call for that record

### Requirement: Judge new records
The research sweep SHALL give each new record that the rule does not file to `judge_records`.

#### Scenario: New records under the limit
- **WHEN** the collectors return N new records, N is less than `research.judge.record_limit`, and the rule files none
- **THEN** the judge model records N calls

### Requirement: Record limit
The research sweep SHALL stop the judge at `research.judge.record_limit` records in one sweep and SHALL report each record that it did not read.

#### Scenario: New records over the limit
- **WHEN** the collectors return more new records than `research.judge.record_limit`
- **THEN** the judge model records exactly `research.judge.record_limit` calls and the digest names the count of unread records and `research.judge.record_limit`

### Requirement: Sweep corpus
The research sweep SHALL give `judge_records` a read-only corpus that holds the records of the run, the component inventory and the code search of the RAG index.

#### Scenario: Judge reads the corpus
- **WHEN** the judge asks the sweep corpus for a record of the run and for a component pin
- **THEN** the corpus returns the record from the run data and the pin from the inventory

### Requirement: Citation check accepts
The research sweep SHALL send a judged `yes` finding that passes the citation check to intake through the same intake call that files the candidates of the rule.

#### Scenario: Judged yes with a valid citation
- **WHEN** the judge marks a finding `yes` and the finding cites a record of the run
- **THEN** intake records one candidate and the digest gives its issue number

### Requirement: Citation check drops
The research sweep SHALL send no judged finding to intake when the citation check does not find its cited record in the corpus.

#### Scenario: Judged yes with an unknown citation
- **WHEN** the judge marks a finding `yes` and the finding cites an id outside the corpus
- **THEN** intake records no candidate and the report counts the drop

### Requirement: Daily token limit
The research sweep SHALL count the judge tokens of all runs of one day against `research.judge.daily_token_limit`.

#### Scenario: Second sweep on the same day
- **WHEN** a second sweep runs on the same day after the first sweep spent tokens, and the cache Valkey holds the count of the first sweep
- **THEN** the sweep stops at `research.judge.daily_token_limit` and the count includes the tokens of the first sweep

### Requirement: Cache failure
The research sweep SHALL finish and judge no more than `research.judge.record_limit` records when it cannot read the cache Valkey.

#### Scenario: Cache Valkey unavailable
- **WHEN** the cache Valkey fails on each read and the collectors return new records
- **THEN** the sweep finishes with no error and the judge model records no more than `research.judge.record_limit` calls

### Requirement: Judged record expiry
The research sweep SHALL store each judged record in the cache Valkey with an expiry of 30 days.

#### Scenario: Expiry of a judged record
- **WHEN** a sweep stores a judged record in the cache Valkey
- **THEN** the cache holds the key with a TTL of 30 days

### Requirement: Cache key prefix
The research sweep SHALL store the judged record keys under `valkey:threat_intel:research:v1` and no other prefix.

#### Scenario: Key prefix on write
- **WHEN** a sweep stores a judged record in the cache Valkey
- **THEN** the cache receives keys under `valkey:threat_intel:research:v1` and no other prefix

### Requirement: Digest line
The research sweep digest SHALL give one line for each judged record with its record id, its verdict, its reason and its issue number when intake filed one.

#### Scenario: Judged record digest
- **WHEN** the judge returns a verdict for a record and intake files a candidate
- **THEN** the digest holds one line with the record id, the verdict, the reason and the issue number

### Requirement: Shared candidate limit
The research sweep SHALL count each judged `yes` finding against `research.max_candidates_per_sweep` with the rule candidates of the same run.

#### Scenario: Candidate limit with rule and judged candidates
- **WHEN** `research.max_candidates_per_sweep` is 2, the rule files two candidates, and the judge marks one finding `yes`
- **THEN** intake records the two rule candidates and the report defers the judged finding

### Requirement: Deferred judged finding
The research sweep SHALL not store a judged `yes` finding that the candidate limit defers as judged.

#### Scenario: Next run after a deferred judged finding
- **WHEN** a judged `yes` finding is deferred by the candidate limit and a next sweep runs on the same record
- **THEN** the judge model records one call for that record and the finding can file

### Requirement: CronJob keys and egress
The `research-sweep` CronJob SHALL keep the existing cache Valkey password and SHALL add the read-only Qdrant API key, and SHALL use the existing default egress.

#### Scenario: CronJob manifest validation
- **WHEN** `kubeconform` and `kube-linter` validate `k8s/devops/cronjob-research-sweep.yaml`
- **THEN** both commands exit 0

### Requirement: Pending an agent after the release
After the release, an agent SHALL read the logs of two runs of CronJob `research-sweep` to prove the judge step runs and then skips judged records.

#### Scenario: Two scheduled runs after the release
- **WHEN** the release is live and two runs of CronJob `research-sweep` have completed, and the agent runs `kubectl logs job/<job-name> -n devops` for each run within 24 hours of the release
- **THEN** the logs of the first run hold judge digest lines with record ids and the logs of the second run hold no judge line for a record id that the first run judged

### Requirement: The sweep corpus logs a failed RAG search and answers no hit
The code search of the sweep corpus SHALL log a failed RAG search at the warning level, with the error. It SHALL answer no hit, and a failed search SHALL NOT stop the sweep.

#### Scenario: The index is missing
- **WHEN** the code search of the sweep corpus runs on a store with no `devops_rag`
- **THEN** it returns no hit, and the log holds a warning at the warning level that names the missing collection

#### Scenario: Qdrant fails the search
- **WHEN** Qdrant fails the search of a collection that exists
- **THEN** the code search returns no hit, and the log holds a warning at the warning level that names the error
