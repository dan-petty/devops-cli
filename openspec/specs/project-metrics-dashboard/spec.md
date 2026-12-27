# project-metrics-dashboard Specification

## Purpose
How the Project & Engineering Velocity dashboard (`k8s/devops/dashboards/project-metrics.json`) reads the project metrics that the roadmap Service sends as snapshots, and how devops-cli names its gauges and counters so that each consumer reads them by their kind.

## Requirements

### Requirement: A dashboard reads each series through the function of its kind
Each query of the project dashboard (`k8s/devops/dashboards/project-metrics.json`) SHALL read a gauge through `last_over_time(`, a counter through `rate(` or `increase(`, and a histogram through one of these.

#### Scenario: A gauge read with no range
- **WHEN** a panel of the project dashboard reads a gauge as a plain selector, or through `max(` or `sum(` with no range function
- **THEN** `jq -r '.. | .expr? // empty' k8s/devops/dashboards/project-metrics.json | grep -oE '(last_over_time\()?devops_cli_[a-z_]+'` prints the gauge with no `last_over_time(` before it

### Requirement: A gauge panel shows the latest value in the time range
Each gauge panel of the project dashboard, other than the upstream status panels, SHALL read `last_over_time(<metric>[1h])`, grouped by the labels of the panel, and SHALL add no `or vector(0)`, so a panel with no value in the time range shows no data instead of 0.

#### Scenario: The commits of each release
- **WHEN** the panel "Commits & pull requests per release" reads the project gauges
- **THEN** its queries are `topk(10, sum by (release) (last_over_time(devops_cli_project_commits{job="$job",repo="$repo",release=~"$release"}[1h])))` and `topk(10, sum by (release) (last_over_time(devops_cli_project_prs{job="$job",repo="$repo",release=~"$release"}[1h])))`

### Requirement: Only a counter name ends in `_total`
Each counter that devops-cli sends SHALL have a name that ends in `_total`, and no gauge or histogram SHALL.

#### Scenario: The project gauges
- **WHEN** devops-cli sends the project snapshot
- **THEN** the gauges are `devops_cli_project_commits`, `devops_cli_project_prs`, `devops_cli_project_items`, `devops_cli_project_traffic_views`, `devops_cli_project_traffic_views_uniques`, `devops_cli_project_traffic_clones`, `devops_cli_project_traffic_clones_uniques`, `devops_cli_project_traffic_referrers`, `devops_cli_project_traffic_paths` and `devops_cli_project_stars`

### Requirement: A label set that has no items is sent as 0 once
After a snapshot of a repository, `emit_project_metrics_telemetry` SHALL send the value 0, with the `repo` of that repository, for each label set that the last snapshot of the same repository in the same process sent and the new snapshot does not hold. It SHALL send that 0 once, and SHALL send no 0 for a label set of another repository.

#### Scenario: The last item of a label set closes
- **WHEN** a snapshot holds one open item of type `bug`, and the next snapshot of the same repository holds that item as closed
- **THEN** the next snapshot sends 0 for the open set and 1 for the closed set, and the snapshot after it sends neither the 0 nor the open set

#### Scenario: A snapshot of a second repository
- **WHEN** a snapshot of `Example/One` holds one open item of type `bug`, and the next snapshot in the process is of `Example/Two` with one closed item of type `feature`
- **THEN** the snapshot of `Example/Two` sends only its closed set with `repo=example/two`, and no point with the value 0

#### Scenario: A label set leaves one of two repositories
- **WHEN** snapshots of `Example/One` and `Example/Two` each hold one open item of type `bug`, and the next snapshot of `Example/One` holds that item as closed
- **THEN** that snapshot sends 0 for the open set and 1 for the closed set, both with `repo=example/one`, and sends no point with `repo=example/two`

### Requirement: A gauge reaches Prometheus through one path
Each gauge that devops-cli sends SHALL reach Prometheus through one path: through OTLP export, or through a Prometheus scrape endpoint, and never through both. No gauge sent over OTLP SHALL be registered or recorded in an in-memory Prometheus metrics registry or exposed by a Prometheus scrape endpoint.

#### Scenario: Two paths send the same gauge name
- **WHEN** an instrument sent over OTLP as a gauge has the same name as a gauge recorded in an in-memory Prometheus registry or exposed by a Prometheus scrape endpoint
- **THEN** the answer of `/metrics` has a line `# TYPE <name> gauge` with a name that `INSTRUMENTS` holds as a gauge

### Requirement: The panels that read the items gauge group them by release
The panels "Items by release" and "Items by state" SHALL group `devops_cli_project_items` only by labels that the gauge sends, with the `job`, `repo` and (for releases) `release` filters over `[1h]`. The description of each panel and of the instrument SHALL name the labels.

#### Scenario: A panel groups by a label that the gauge does not send
- **WHEN** a query of the project dashboard groups `devops_cli_project_items` by a label that the gauge does not send, such as `assignee`
- **THEN** the result of Prometheus has no such label, so the panel does not tell the groups apart

#### Scenario: The items of each release
- **WHEN** the panel "Items by release" reads the items gauge
- **THEN** its query is `sum by (release, state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo",release=~"$release"}[1h])) and on (release) topk(10, sum by (release) (last_over_time(devops_cli_project_commits{job="$job",repo="$repo",release=~"$release"}[1h])))`

#### Scenario: The items of each state
- **WHEN** the panel "Items by state" reads the items gauge
- **THEN** its queries read `sum by (state) (last_over_time(devops_cli_project_items{job="$job",repo="$repo"}[1h]))`

### Requirement: The items gauge counts the Items of the repository by release
`devops_cli_project_items` SHALL count the Items of the repository, open and closed, with the labels `release`, `state`, `type` and `priority`. The `release` label SHALL be the first `v*` tag whose commits close the Item with a closing keyword, and empty for an open Item or a closed Item that no release holds. The `type` label SHALL be the `type/*` label of the issue without its prefix, empty when the issue has none, and the `priority` label SHALL be the Item's Priority.

#### Scenario: An open Item
- **WHEN** the repository holds two open issues with `type/bug` and `priority/p1-high`
- **THEN** the report has one item count with `release` empty, `state` `open`, `type` `bug`, `priority` `P1-High` and a count of 2

#### Scenario: A closed Item that a release closed
- **WHEN** a commit in the range of the tag `v0.2.24` has the footer `Closes #2`, and issue 2 is a closed Item
- **THEN** the report counts issue 2 with `release` `v0.2.24` and `state` `closed`

#### Scenario: An issue closed again in a later release
- **WHEN** a commit of `v0.1.0` has `Closes #4`, and a commit of `v0.2.0` has `fixes #4`
- **THEN** the release of issue 4 is `v0.1.0`

#### Scenario: A pull request or an issue that is not an Item
- **WHEN** the repository has a pull request with `priority/p1-high`, and an issue with no `priority/*` label
- **THEN** the report counts neither

#### Scenario: The issues cannot be read
- **WHEN** the read of the issues fails
- **THEN** the collection of the report raises the failure and returns no report

### Requirement: The Service collects repository traffic
A process that acts as the GitHub App or as a person SHALL send one request to each of the four repository traffic endpoints (`traffic/views`, `traffic/clones`, `traffic/popular/referrers` and `traffic/popular/paths`) when it collects the project metrics, and the report SHALL have `traffic_collected` true. A report whose traffic GitHub refused SHALL have `traffic_collected` false.

#### Scenario: A run from a workstation
- **WHEN** `get_repository_traffic_metrics` runs in a process that does not act as the App
- **THEN** it sends one request to each of the four traffic paths and the report has `traffic_collected` true

#### Scenario: A collection under the App
- **WHEN** the metrics job runs in a process that acts as the GitHub App, and GitHub is faked at the `gh` edge
- **THEN** it sends one request to each of the four traffic paths, and it sends `devops_cli_project_traffic_views` with the label `repo` of the repository

#### Scenario: The command prints the report of the App
- **WHEN** `devops gh metrics` prints a report whose `traffic_collected` is false
- **THEN** its traffic line says "not collected" and shows no count of views or clones

### Requirement: A report without traffic sends no traffic gauge
`emit_project_metrics_telemetry` SHALL send none of the six `devops_cli_project_traffic_*` gauges for a report whose `traffic_collected` is false, and SHALL still send `devops_cli_project_stars`.

#### Scenario: A round of the metrics row under the App
- **WHEN** the metrics row runs in a process that acts as the GitHub App, and GitHub, faked at the `gh` edge, refuses the traffic paths with 403 "Resource not accessible by integration"
- **THEN** the row sends no `devops_cli_project_traffic_*` point and sends `devops_cli_project_stars`

### Requirement: A path that the token cannot read is not asked again
The project metrics collector SHALL NOT send a GitHub path again in the same process after GitHub answered that path with HTTP 403 and the message "Resource not accessible by integration". After such a traffic refusal it SHALL send no traffic request for that repository and SHALL log one warning that names the repository and `administration: read`. Another repository and any other failure SHALL NOT set the guard. A new process SHALL start with no refused path.

#### Scenario: Two collections after a refusal
- **WHEN** GitHub answers each traffic path of `example/repo` with 403 "Resource not accessible by integration", and the collector reads the traffic of `example/repo` twice
- **THEN** each of the four traffic paths is requested once, and one warning names `example/repo` and `administration: read`

#### Scenario: Another repository
- **WHEN** the path of `example/one` was refused and the collector reads the traffic of `example/two`
- **THEN** the path `repos/example/two/traffic/views` is requested

#### Scenario: A failure that is not a refusal by the token
- **WHEN** GitHub answers a traffic path with a 502 or with a 403 of another message, such as "Must have push access", and the collector reads the traffic again
- **THEN** the path is requested again

### Requirement: The metrics row sends the age of the oldest item in each state
In each round, the metrics row SHALL send, for its repository, two gauges for each pair of a Status value and a `plan` flag. The gauges are `devops_cli_roadmap_item_age_seconds` and `devops_cli_roadmap_oldest_item_number`, with the labels `repo`, `state` and `plan`. The age is the clock minus the time of the `labeled` event of the oldest open Item of the pair. A pair with no Item sends 0 for both gauges.

#### Scenario: The age comes from the label event and the clock
- **WHEN** an open Item got the label `status/ready` at time T, and the clock reads T plus 3600 seconds
- **THEN** the point with `state` `ready` has the age 3600 and the number of that Item

#### Scenario: The oldest Item of a pair
- **WHEN** two open Items got `status/ready` at T and at T plus 600 seconds, and the clock reads T plus 3600 seconds
- **THEN** the age of the pair is 3600 and its number is the number of the first Item

#### Scenario: A label that a person removed and added again
- **WHEN** an Item got `status/ready` at T, lost it at T plus 100 seconds, and got it again at T plus 200 seconds
- **THEN** the age counts from T plus 200 seconds

#### Scenario: The plan flag
- **WHEN** the job record of a Ready Item holds `stage.pr`, and the job record of another Ready Item holds none
- **THEN** the first sends `plan` `true` and the second sends `plan` `false`

#### Scenario: A pair with no Item
- **WHEN** no open Item is Blocked
- **THEN** the round sends the age 0 and the number 0 for `state` `blocked`, for both values of `plan`

### Requirement: The metrics row sends the age of the oldest claim
`devops_cli_roadmap_claim_age_seconds` SHALL carry the label `repo`. Its value SHALL be the clock minus the time of the `labeled` event of the current `owner/*` label. The labeled Item is the open Item whose claim is oldest. The value SHALL be 0 when no open Item holds a claim.

#### Scenario: Two claims
- **WHEN** an Item got `owner/agent` at T and another got `owner/service` at T plus 600 seconds, and the clock reads T plus 3600 seconds
- **THEN** the claim age is 3600

### Requirement: The label events of an Item are read when its updated_at moves
The metrics row SHALL read the label changes of an open Item when the record file of its repository holds no entry for the Item at its current `updated_at`. It SHALL send no request to the events of an Item whose entry holds that value, also in a process that did not write the file.

#### Scenario: Two rounds with no change
- **WHEN** two rounds run over the same Items and labels
- **THEN** the second round sends no request to the events of an issue

#### Scenario: A Status that changed
- **WHEN** a person changes the Status label of one Item between two rounds
- **THEN** the second round reads the events of that issue only, and the age counts from the new event

#### Scenario: A new process with a kept record
- **WHEN** a new process reads the record file and lists an open Item at the updated_at the file holds
- **THEN** the process sends no request to the events of that issue

### Requirement: A failed read of the label events keeps the other metrics
When the read of the label changes of an Item fails, `collect_project_metrics_report` SHALL log a warning. It SHALL return the other sections of the report whole, and no age. The row SHALL send no age point in that round.

#### Scenario: GitHub answers HTTP 500 for an events listing
- **WHEN** GitHub answers HTTP 500 for `issues/<number>/events`
- **THEN** the round sends the item counts and the releases, no age point, and the log holds a warning that names the repository

### Requirement: A run from a person's login sends no age
`devops gh metrics --emit-telemetry` SHALL send none of the three roadmap age gauges, and SHALL send no request to the events of an issue.

#### Scenario: The command emits the report
- **WHEN** `devops gh metrics --emit-telemetry` runs and GitHub is faked at the `gh` edge
- **THEN** no age point is sent and no request path ends in `/events`

### Requirement: The dashboard shows the age of the oldest item in each state
The project dashboard SHALL hold the timeseries panel "Oldest item age by phase" in the row of the items panels, with the unit `s`. Its queries SHALL read `max by (state, plan) (last_over_time(devops_cli_roadmap_item_age_seconds{job="$job",repo="$repo"}[1h]))`. The panel "Inbox items by kind" SHALL fill the right half of the same row.

#### Scenario: The queries of the panel
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Oldest item age by phase" uses `max by (state, plan) (last_over_time(devops_cli_roadmap_item_age_seconds{job="$job",repo="$repo"}[1h]))` with zero overlaps and zero lint errors

### Requirement: Each project series carries the repository of its snapshot
Each point of a `devops_cli_project_*` instrument SHALL carry the label `repo`, the casefolded `owner/name` of the report that holds the value, so the snapshots of two repositories never share a series. The description of each such instrument SHALL name `repo`.

#### Scenario: Two repositories in one process
- **WHEN** a test emits the report of `Example/One` with 2 stars and then the report of `Example/Two` with 7 stars, in one process
- **THEN** each `devops_cli_project_*` instrument has points with `repo=example/one` and points with `repo=example/two`, and the stars points are 2 for `example/one` and 7 for `example/two`

#### Scenario: A reader of the instruments
- **WHEN** a test reads the description of each `devops_cli_project_*` instrument of `INSTRUMENTS`
- **THEN** each description names `repo`, and the description of `devops_cli_project_items` also names `release`, `state`, `type` and `priority`

### Requirement: A snapshot for telemetry holds the whole repository
`devops gh metrics --emit-telemetry` SHALL exit with an error that names the refused option when `--milestone` is given or `--limit` is not its default of 10. It SHALL refuse before any request and send no point. With no `--limit` or with `--limit 10`, it SHALL send the snapshot.

#### Scenario: A filtered snapshot
- **WHEN** a test runs `devops gh metrics --emit-telemetry --milestone 2026-11` and `devops gh metrics --emit-telemetry --limit 5`
- **THEN** each run exits non-zero, its output names the refused option, no `gh` or `git` program runs, and no `devops_cli_project_*` point is sent

#### Scenario: The default limit
- **WHEN** a test runs `devops gh metrics --repo example/repo --emit-telemetry` with no `--limit`, and with `--limit 10`
- **THEN** each run exits 0 and sends the stars point with `repo=example/repo`

### Requirement: An upstream status panel shows the status of the last hour
The panels "GitHub published service status" and "Cloudflare published service status" SHALL read `last_over_time(devops_cli_upstream_service_status{job="$job",service="<service>"}[1h])` as an instant query, with no `max(`, so each shows the last status sent in the last hour, and no data when none was sent in it.

#### Scenario: An old outage and a new status
- **WHEN** an old series of `github` with the label `indicator="major"` ends, and the series of `github` holds 0 at the time of the read
- **THEN** the panel "GitHub published service status" shows 0

#### Scenario: No status in the last hour
- **WHEN** the last status of `github` was sent more than one hour before the read
- **THEN** the panel "GitHub published service status" shows no data

### Requirement: The dashboard shows the count of each inbox kind
The project dashboard SHALL hold the bar gauge panel "Inbox items by kind" in the right half of the row of the panel "Oldest item age by phase", with unit `short` and query `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items{job="$job",repo="$repo"}[1h]))`. The panel SHALL pass the dashboard lint of the repository.

#### Scenario: The panel query
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/project-metrics.json` runs
- **THEN** panel "Inbox items by kind" is a `bargauge` querying `sum by (kind) (last_over_time(devops_cli_roadmap_inbox_items{job="$job",repo="$repo"}[1h]))` with legend `{{kind}}` and unit `short`, with no overlap and zero lint errors

### Requirement: Store-derived taxonomy
The metrics collector SHALL derive taxonomy counts from the open Items that the roadmap store holds.

#### Scenario: No second open issue listing
- **WHEN** One metrics round runs for a repository with a roadmap store.
- **THEN** The collector sends no request to `repos/<repo>/issues?state=open` and the taxonomy counts match the labels of the open Items in the store.

### Requirement: Session-based workflow run read
The metrics collector SHALL read workflow runs through the GitHub session that sends conditional requests.

#### Scenario: Workflow runs use the session
- **WHEN** The metrics collector reads workflow runs for a repository.
- **THEN** The read goes through the session and makes no uncached `gh api repos/<repo>/actions/runs` call.

### Requirement: Session-based milestone read
The metrics collector SHALL read milestones through the GitHub session that sends conditional requests.

#### Scenario: Milestones use the session
- **WHEN** The metrics collector reads milestones for a repository.
- **THEN** The read goes through the session and makes no uncached `gh api repos/<repo>/milestones` call.

### Requirement: The row keeps the label times of each open Item
The metrics row SHALL write to the record file of its repository the `updated_at` and the label times of each open Item: the times it read in the round and the entry that the file holds for an open Item the round did not read. It SHALL remove from that file the entry of each Item that the open item list of the round does not hold.

#### Scenario: A round writes what it read
- **WHEN** a round reads the label events of an open Item and the round completes
- **THEN** the record file of the repository holds that Item's updated_at and its label times under its issue number

#### Scenario: A deferred Item keeps its entry
- **WHEN** a round leaves an open Item unread because it reached the cap
- **THEN** the file that the round writes still holds that Item's earlier entry at its older updated_at

#### Scenario: A closed Item leaves the record
- **WHEN** an Item in the record file is not in the open item list of the round
- **THEN** the file that the round writes holds no entry for that Item

### Requirement: The row reads the label events of at most 20 Items in one round
The metrics row SHALL read the label changes of at most 20 Items in one round. It SHALL read the Items in the order of their entry, oldest first: an Item that the record file does not hold first, then an Item whose `updated_at` moved, the oldest `updated_at` in its entry first. An Item that the round does not read keeps the label times of its entry, or waits for a later round when it has no entry. So Items that move in each round do not keep another Item out of the reads.

#### Scenario: More changed Items than the cap
- **WHEN** more open Items hold an updated_at other than the one the file holds than the cap in one round
- **THEN** the round reads the label events of exactly 20 Items and the rest wait for later rounds

#### Scenario: The oldest entry comes first
- **WHEN** a round starts with an Item that the file does not hold and two moved Items whose entries hold different updated_at values
- **THEN** the round reads the Item with no entry first, then the moved Item with the older updated_at, then the other moved Item

#### Scenario: Items that move in each round do not keep an Item out
- **WHEN** 21 Items that the file holds move before each round, and one more Item has no entry
- **THEN** two rounds read the label events of all 22 Items

### Requirement: A failed write of the record keeps the round
When the record file of the metrics row cannot be written, the row SHALL log one error that names the file and SHALL send the ages and the other metrics of the round. The next round SHALL write the file again.

#### Scenario: The write fails
- **WHEN** the record file of the row cannot be written
- **THEN** the round sends its ages and logs one error that names the file, and the next round writes the file again

### Requirement: GitHub data source panels read releases, CI runs, and forks directly
Panels 2, 3, 4, and 5 SHALL query `Releases`, panels 10 and 11 SHALL query `Workflow_Runs` with `options.workflow` set to `$workflow` and `timeFrom` of 7 days or less, the `workflow` variable SHALL query `Workflows`, panel 18 SHALL query `Repositories` for forks alongside `devops_cli_project_stars`, and hidden `owner` and `repository` query variables SHALL derive from `$repo`.

#### Scenario: Dashboard lint and removed gauge grep
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs and `git grep` searches `src`, `k8s`, `docs`, `openspec/specs`, and `tests/fixtures/dashboard_queries` for the four removed metrics
- **THEN** dashboard lint exits 0 with 0 errors and `git grep` finds no match

### Requirement: Metrics collection flags skip workflow runs and milestones for the Service row
`collect_project_metrics_report` MUST accept `workflow_runs` and `milestones` flags defaulting to `True`, and `_run_metrics_adapter` MUST pass both as `False`.

#### Scenario: Service row skips unused GitHub reads while CLI keeps them
- **WHEN** `_run_metrics_adapter` runs and when `collect_project_metrics_report` is called with default flags
- **THEN** `_run_metrics_adapter` sends no request to `actions/runs` or `milestones`, and default `collect_project_metrics_report` calls request both

### Requirement: The drift check fails on a mismatch
The docs consistency test SHALL fail when a panel title or concrete query in `openspec/specs/project-metrics-dashboard/spec.md` is absent from `k8s/devops/dashboards/project-metrics.json`.

#### Scenario: A missing panel query
- **WHEN** a test fixture removes a dashboard query or panel title that the spec names
- **THEN** `tests/docs/test_project_metrics_dashboard_spec.py` detects the mismatch and names the missing query or title

### Requirement: The repository and its traffic are read once an hour
`get_repository_traffic_metrics` SHALL read `repos/<repo>` and the four traffic endpoints of a repository at most once in each hour of a process, and a call inside that hour SHALL give the values of the last read. The processes that send the ACL user `sweep` SHALL share that read through `valkey-devops`. A read with a failure that is not a refusal by the token MUST NOT be held. The report SHALL carry the GitHub id of the repository, or 0 when that read gave no answer.

#### Scenario: Two rounds of one repository in one hour
- **WHEN** `uv run pytest tests/github/test_github_metrics.py` runs 2 rounds of `get_repository_traffic_metrics` for the same repository within 1 hour
- **THEN** the test counts 1 read of `repos/<repo>` and 1 read of each traffic endpoint, and the second report equals the first

#### Scenario: Two pods in one hour
- **WHEN** two processes that send the ACL user `sweep` each run `devops roadmap metrics` within 1 hour
- **THEN** the second sends no request for the repository or its traffic, and sends the same gauge values

#### Scenario: The shared cache does not answer
- **WHEN** `devops roadmap metrics` runs while `valkey-devops` does not answer
- **THEN** the round reads the repository and its traffic from GitHub and sends the gauges

#### Scenario: Another ACL user
- **WHEN** a process that does not send the ACL user `sweep` reads the traffic
- **THEN** it holds the read in its memory and sends no traffic key to `valkey-devops`

#### Scenario: A round after the hour
- **WHEN** a round runs more than 1 hour after the first
- **THEN** the repository and the four traffic endpoints are read again

#### Scenario: A failed read of the repository
- **WHEN** the read of `repos/<repo>` fails
- **THEN** the report has `repo_id` 0 and the next round reads the repository again

### Requirement: A metrics round reads git in bounded calls
`get_release_cadence_metrics` SHALL read git only for the newest `limit` tags, and `get_item_releases` SHALL read the history with one `git log`. `collect_project_metrics_report` SHALL list the tags once for both. A tag that the history does not carry SHALL release no issue.

#### Scenario: Thirty tags with a limit of ten
- **WHEN** `get_release_cadence_metrics` runs on 30 tags with `limit=10`
- **THEN** it makes at most 21 git calls and returns the 10 newest releases with the dates, intervals and counts of a walk over every tag

#### Scenario: One pass over the history
- **WHEN** `get_item_releases` runs on a history with 2 tags and 3 closing commits
- **THEN** it makes one `git log` call, and each issue gets the first tag that holds its commit

#### Scenario: A tag outside the history
- **WHEN** a `v*` tag is in the tag list and no commit of the history carries it
- **THEN** the tag releases no issue and no error is raised

#### Scenario: A branch that a merge brings in after a tag
- **WHEN** a commit of a side branch closes an issue, and the merge of the branch comes after the tag `v1` and before the tag `v2`
- **THEN** the issue belongs to `v2`, and a tag on a branch that `HEAD` does not reach still gets its own issues

#### Scenario: One report
- **WHEN** `collect_project_metrics_report` runs on a repository with tags
- **THEN** the report lists the tags once

### Requirement: The metrics row counts parked items apart from stalled items

The metrics row SHALL count an open Ready or Planned item that neither the stage filter nor the implement row filter selects as parked, and SHALL count it as not stalled. The implement row filter SHALL include the effort set `roadmap.implement.effort`: an item of another or no effort is parked when the stage filter does not select it. It SHALL send `devops_cli_roadmap_parked_items` with the labels `repo` and `phase`, and SHALL send 0 once when the phase empties. No alert SHALL read the gauge.

#### Scenario: A Ready feature with bug-only row filters
- **WHEN** the stage and implement filters take only `type/bug` and `type/security`, and a Ready `type/feature` item is older than the stall limit
- **THEN** the parked count of `ready` is 1 and its stalled count is 0, and the gauge sends 1 for `repo` and `ready`

#### Scenario: A Ready bug with bug-only row filters
- **WHEN** the same filters run, and a Ready `type/bug` item is older than the stall limit
- **THEN** the stalled count of `ready` is 1 and its parked count is 0

#### Scenario: A Planned feature with bug-only row filters
- **WHEN** the same filters run, and a Planned `type/feature` item is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with a high effort
- **WHEN** the filters take `type/bug` and `type/security`, the implement effort set is `low` and `medium`, and a Planned `type/bug` item with `effort/high` is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with no effort label
- **WHEN** the same filters and effort set run, and a Planned `type/bug` item with no `effort/*` label is older than the stall limit
- **THEN** the parked count of `planned` is 1 and its stalled count is 0

#### Scenario: A Planned bug with a low effort
- **WHEN** the same filters and effort set run, and a Planned `type/bug` item with `effort/low` is older than the stall limit
- **THEN** the stalled count of `planned` is 1 and its parked count is 0

#### Scenario: A Ready bug with a high effort
- **WHEN** the same filters and effort set run, and a Ready `type/bug` item with `effort/high` is older than the stall limit
- **THEN** the stalled count of `ready` is 1 and its parked count is 0

#### Scenario: A phase that empties
- **WHEN** a phase holds a parked item in one round and holds no item in the next round
- **THEN** the gauge sends 0 once for that `repo` and `phase`, and sends no later sample

### Requirement: The upstream status panels filter only labels the metric carries

Panels 22 and 23 of `k8s/devops/dashboards/project-metrics.json` SHALL select `devops_cli_upstream_service_status` with `job` and `service` only, and with no `repo` matcher.

#### Scenario: The upstream status cases match the changed panel expressions

- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs with the first group of `tests/fixtures/dashboard_queries/project-metrics.yaml` changed to input series with no `repo` label
- **THEN** the test passes, and each expected sample of the GitHub and Cloudflare cases carries `job` and `service` with no `repo`

#### Scenario: The live lint reports no absent label on the panels

- **WHEN** `uv run devops grafana dashboards lint --live k8s/devops/dashboards/project-metrics.json` runs against a Prometheus that returns `job` and `service` for `devops_cli_upstream_service_status`
- **THEN** the lint reports no finding for panels 22 and 23

### Requirement: The metrics row omits an item that waits behind a throttle
`get_item_age_metrics` SHALL not count an open item as stalled when its due stage or implement selection leaves it out only because the run limit or `roadmap.stage.planned_limit` holds. The metrics row SHALL pass the clone of the repository to that check. The metric SHALL still count an item that the due job leaves out because a rule fails or whose unit failed.

#### Scenario: Ready items behind and outside the stage limit
- **WHEN** the metrics row runs for a repository with one old Ready item behind the stage run limit and one old Ready item that the stage selection leaves out because a rule fails
- **THEN** the stalled count of `ready` is 1 and `devops_cli_roadmap_stalled_items` sends 1 for `ready`

#### Scenario: Planned item behind the implement limit
- **WHEN** the metrics row runs for a repository with one old Planned item behind the implement run limit
- **THEN** the stalled count of `planned` is 0 and `devops_cli_roadmap_stalled_items` sends 0 for `planned`

### Requirement: The metrics row omits an item with an open dependency
`get_item_age_metrics` SHALL not count an open item as stalled when its Dependencies section or quoted dependency title names an open issue, by the same rule as `is_stalled`. `devops_cli_roadmap_stalled_items` SHALL equal the count of items for which `is_stalled` returns true.

#### Scenario: A stalled item and an item with an open dependency
- **WHEN** the metrics row reads one old open item with no open dependency and one old open item whose Dependencies section names an open issue
- **THEN** the stalled count of the phase is 1 and `devops_cli_roadmap_stalled_items` sends 1 for that phase

### Requirement: The stalled gauge holds its last value when a round reads no phase metrics
When the metrics row reads no item phase metrics for a repository, it SHALL send no `devops_cli_roadmap_stalled_items` sample and SHALL keep the value of the last successful round. It SHALL send 0 for a phase only when a successful read finds that the phase has no open item.

#### Scenario: A failed item-age read after a successful round
- **WHEN** one metrics round sends a stalled count of 1 for phase `ready`, the next round cannot read the label events or selection of the repository, and the following round succeeds again
- **THEN** the second round sends no stalled sample for `ready`, and the gauge keeps the value 1 until the third round sends its count

#### Scenario: A phase empties on a successful read
- **WHEN** a successful round reads an open item in phase `ready` and the next successful round reads no open item in that phase
- **THEN** the second round sends `devops_cli_roadmap_stalled_items` 0 for `ready` once
