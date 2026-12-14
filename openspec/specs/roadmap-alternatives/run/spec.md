# roadmap-alternatives/run Specification

## Purpose
One alternatives round and its record: the dry run, the plan, the rate limit, the written checks, and the counters of the round.

## Requirements

### Requirement: A dry run makes no request
`devops roadmap alternatives --dry-run` SHALL make no request, and SHALL print the requests a run makes, with the exact `gh` command of each GitHub request, the URL of the request of the first configured search provider and the URL of each deps.dev package request and version request.

#### Scenario: A dry run
- **WHEN** the command `devops roadmap alternatives --dry-run` runs
- **THEN** it exits 0 after it makes no GitHub, model, search or deps.dev request, and its output lists `api.deps.dev/v3/systems/<system>/packages/<package>` and `api.deps.dev/v3/systems/<system>/packages/<package>/versions/<version>`

### Requirement: Each written check counts once by its verdict
The job SHALL add 1 to the counter `devops_cli_roadmap_alternatives_total` with the attribute `verdict` for each check it writes, and SHALL count no plan that it does not write, no check it skips and no failed check.

#### Scenario: Two written checks
- **WHEN** a run writes one `covers` check and one `none` check
- **THEN** the counter has one point with `verdict` `covers` and one with `verdict` `none`

#### Scenario: A plan that is not applied
- **WHEN** a run only plans a check and does not apply it
- **THEN** the counter has no point

#### Scenario: A check skipped because the body changed
- **WHEN** a person edits the body between the read and the write of a check
- **THEN** the job writes no check and counts none

### Requirement: A round records the coverage of the check
The Service row SHALL record, once in each round and before the round writes, the gauge `devops_cli_roadmap_alternatives_unchecked_items` and the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds`, with the attribute `repo`. The first counts the items that the check can take (open, Status New or Ready, trusted author) with no check, also one in the retry delay. The second is the age of the oldest check of these items. No other path SHALL record them.

#### Scenario: Six items with no check
- **WHEN** a round finds 10 items that the check can take, 4 of them with a check, and one of the other 6 failed 1 day ago
- **THEN** the gauge `devops_cli_roadmap_alternatives_unchecked_items` records 6 for the repository

#### Scenario: An item that the check cannot take
- **WHEN** an item with no check is In Progress, and another with no check is from an author with no write access
- **THEN** the gauge does not count either of them

#### Scenario: The oldest check is 72 hours old
- **WHEN** the oldest check of the items was written 72 hours before the round
- **THEN** the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds` records 259200

#### Scenario: No item has a check
- **WHEN** no item that the check can take has a check
- **THEN** the gauge of the unchecked items records the count, and the gauge of the age records no point

#### Scenario: A round with nothing to check
- **WHEN** every item that the check can take has a current check
- **THEN** the row records the unchecked gauge 0 and the age gauge, and the model gets no request

#### Scenario: A path that is not the Service row
- **WHEN** the command runs with `--item 7`, with no `--confirm`, with `--confirm`, or on a repository where the check is off
- **THEN** neither gauge has a point

### Requirement: Each written check observes its searches
For each check that it writes, the job SHALL observe the histogram `devops_cli_roadmap_alternatives_searches` once, with the attribute `verdict` and the number of searches that a provider answered for the check. A skip-class check SHALL observe 0. The job SHALL observe nothing for a failed check, for a check skipped because a person changed the body, and for a plan that it does not apply.

#### Scenario: A check that searched three times
- **WHEN** the job writes a check with the verdict `none` after 3 answered searches
- **THEN** the histogram has the point `{verdict="none"}` with the value 3

#### Scenario: A skip-class check
- **WHEN** the job writes the check of an item titled `docs(roadmap): a change`
- **THEN** the histogram has the point `{verdict="not-applicable"}` with the value 0

#### Scenario: A check that is not written
- **WHEN** a check fails, a person changes the body between the read and the write, or a run only plans
- **THEN** the histogram has no point for that item

### Requirement: An alternatives round writes each check when the check is done
An alternatives round SHALL write the body block, the record and the comment of check N before check N+1 starts. A kill of the worker SHALL lose at most the check in progress.

#### Scenario: Kill in item 3 of 5
- **WHEN** a round selects 5 items and the model call of the third item raises a `BaseException` that no handler catches
- **THEN** checks 1 and 2 have their body block, record and comment, and the other items have none

### Requirement: A rate limit ends an alternatives round and keeps the written checks
An alternatives round SHALL end when a write fails with a GitHub rate limit. It SHALL keep the checks that it wrote and SHALL NOT check the items after the failed one.

#### Scenario: Rate limit in check 2
- **WHEN** the write of the body of item 2 of 5 fails with a rate-limit error
- **THEN** the round raises the error, item 1 keeps its written check, and the model gets no request for items 3, 4 and 5

### Requirement: An alternatives plan writes nothing
`devops roadmap alternatives --plan` SHALL make no write to the roadmap store.

#### Scenario: Plan only
- **WHEN** the command runs with `--plan` on 3 items that have no check
- **THEN** the store receives no write

### Requirement: A check records the canonical id of its tool and the hash of its ADRs
A written check SHALL record `alternatives.tool_id` and `alternatives.adr_hash`. The id SHALL be `github.com/<owner>/<name>` in lower case for the GitHub project of the tool, which a PyPI tool takes from the source URL of its PyPI record, else `pkg:pypi/<name>` with the canonical name of `packaging`, else the tool URL. The hash SHALL cover the ADR entries that the model saw.

#### Scenario: A PyPI package with a source
- **WHEN** the PyPI record of `pydantic-ai-slim` names the `Source` `https://github.com/Pydantic/Pydantic-AI`
- **THEN** the id of the tool is `github.com/pydantic/pydantic-ai`

#### Scenario: A PyPI package with no GitHub source
- **WHEN** the tool is `https://pypi.org/project/Markdown_It.py` and its record names no GitHub project
- **THEN** the id of the tool is `pkg:pypi/markdown-it-py`

#### Scenario: The census
- **WHEN** a test maps the 88 tool strings of the 330 blocks of the census
- **THEN** they give at most 81 ids

#### Scenario: The record
- **WHEN** a run with `--confirm` writes a check of `https://pypi.org/project/gidgethub`, whose source is `gidgethub/gidgethub`
- **THEN** the job record holds the id `github.com/gidgethub/gidgethub` and the hash of the ADRs that the model saw

### Requirement: Service row submits one alternatives Workflow per selected item
The Service `alternatives` row SHALL submit one `roadmap-alternatives` Workflow per selected item without waiting, named from repository, row, item and body hash. It SHALL delete an ended Workflow of that name first, recover from 409, make no model call in the Service pod, and keep coverage gauges and `brain-sync`.

#### Scenario: Two due items are submitted without waiting
- **WHEN** `_run_alternatives_adapter` runs for a repository with 2 due items, a fake Workflow client, a fake model and a fake brain sync
- **THEN** the row creates 2 Workflows from template `roadmap-alternatives`, deletes any ended Workflow of the same name first, recovers from a 409 on a repeat create, makes no model call, makes no wait call, emits the coverage gauges and calls `sync_alternatives_round` once

### Requirement: One-item alternatives pod execution with `--job-item`
`devops roadmap alternatives --job-item <n>` SHALL check item `<n>` only when `select_items` returns it with round limits and no `item_number`, SHALL shallow-clone HEAD when `--source` is omitted, SHALL read the brain digest before its model call, SHALL count requests in shared request windows, and SHALL use only `ServiceRow.ALTERNATIVES` token permissions. `--item <n>` SHALL still force a check of a current item.

#### Scenario: Pod checks a due item and skips a current item
- **WHEN** `devops roadmap alternatives --job-item <n> --confirm` runs with no `--source`
- **THEN** if `<n>` is in the round selection, it clones with depth 1, reads deployed inventory paths, reads the brain digest before its model call, records requests in the shared request windows, requests only `ServiceRow.ALTERNATIVES` token permissions, and writes one record, verdict block and comment; if `<n>` is current and not selected, it writes nothing
