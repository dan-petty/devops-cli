# Spec Delta

## MODIFIED Requirements

### Requirement: The planner tools have their own alert group
The rule group `roadmap-service-tools` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceToolUnused` and `RoadmapToolErrorsRise`. The selectors of `RoadmapServiceToolUnused` SHALL match the job `roadmap-service` and each `roadmap-` Job, with `job=~"roadmap-service|roadmap-.+"`. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `RoadmapServiceToolUnused` matches `roadmap-service` and each `roadmap-` Job

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the description points to the section, and the section names the alert

### Requirement: A tool that no run called in 7 days warns
`RoadmapServiceToolUnused` SHALL fire, by `tool` and `toolset`, when the calls of the tool in 7 days, of all outcomes and of all rows, are 0, the series of the tool has a sample in the 7 days before that window, and a Job of the job `roadmap-service` or of a `roadmap-` Job made runs with the same `toolset` in the 7 days. The summary SHALL name the tool and the toolset.

#### Scenario: A tool is not called while runs happen
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for `repo_map`, a counter that grows for `read_file`, and a histogram of calls per run that grows, all of the same `toolset`
- **THEN** the alert fires for `repo_map` and not for `read_file`

#### Scenario: One row calls the tool and another row does not
- **WHEN** `promtool test rules` evaluates `write_file` with calls of the row `stage` and no call of the row `fix_checks`
- **THEN** the alert stays quiet

#### Scenario: No row calls the tool
- **WHEN** `promtool test rules` evaluates `write_file` with no call of the rows `stage` and `fix_checks`, and runs of both rows
- **THEN** one alert fires, with no `row` label

#### Scenario: No run happened
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool and a histogram of calls per run that does not grow
- **THEN** the alert stays quiet

#### Scenario: A series that starts in the 7 days
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 and starts 90 hours before the evaluation, and a histogram that grows
- **THEN** the alert stays quiet for that tool

#### Scenario: A tool with calls of one outcome
- **WHEN** `promtool test rules` evaluates a counter at 0 with `outcome` `ok` and a counter that grows with `outcome` `error`, for one tool
- **THEN** the alert stays quiet for that tool

#### Scenario: The same tool in the row implement
- **WHEN** `promtool test rules` evaluates the series of a tool and of its runs with `row` `implement`, and the tool has no call
- **THEN** the alert fires with no `row` label

#### Scenario: No run series exists
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool, and no series of calls per run exists
- **THEN** the alert stays quiet

#### Scenario: A tool of another toolset
- **WHEN** `promtool test rules` evaluates a counter at 0 for a tool of the toolset `extended`, and runs of the toolset `base` only
- **THEN** the alert stays quiet for that tool

#### Scenario: A series of another job
- **WHEN** `promtool test rules` evaluates the same series with `job="devops-cli"`
- **THEN** the alert stays quiet

#### Scenario: A tool of the implement and fix-checks Jobs
- **WHEN** `promtool test rules` evaluates a counter that stays at 0 for one tool and a histogram of calls per run that grows, with `job="roadmap-implement"` and then with `job="roadmap-fix-checks"`
- **THEN** the alert fires for each of the two Jobs

#### Scenario: A call of an alternatives Job
- **WHEN** `promtool test rules` evaluates a counter at 0 of the job `roadmap-service` and a counter of the job `roadmap-alternatives` that grows, for one tool
- **THEN** the alert stays quiet for that tool
