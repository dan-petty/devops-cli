# roadmap-finding-issues Specification

## Purpose

Manages recurring finding issues by body fingerprint markers so duplicate issues are avoided, changed findings update existing bodies, resolved findings close after two clean runs, and new filings respect per-repository caps and dry-run/plan contracts.

## Requirements

### Requirement: Same findings file no second issue
The module SHALL file one issue for a finding group and SHALL send no create and no edit on a later run with the same findings hash.

#### Scenario: Two runs with the same findings
- **WHEN** the reconciliation runs twice with the same finding group and findings hash
- **THEN** the first run creates 1 issue and the second run sends 0 creates and 0 edits

### Requirement: A changed finding edits the body one time
The module SHALL edit the body of an open issue one time when the findings hash of its group changes.

#### Scenario: A finding changes between two runs
- **WHEN** the group findings hash differs from the hash stored in its open issue marker
- **THEN** the run sends 1 body edit with the updated checklist and new findings hash

### Requirement: One clean run records the miss
The module SHALL increment the miss count in an open issue marker when one run sees no findings for that group without closing the issue.

#### Scenario: First clean run with misses at 0
- **WHEN** a run observes no finding for an open marked issue whose marker has `misses=0`
- **THEN** the run edits the body to set `misses=1` and leaves the issue open

### Requirement: Two clean runs close the issue
The module SHALL close an open finding issue as completed after two consecutive clean runs report no findings for its group.

#### Scenario: Second clean run with misses at 1
- **WHEN** a run observes no finding for an open marked issue whose marker has `misses=1`
- **THEN** the run posts one comment naming the commit read and closes the issue as completed

### Requirement: Not-planned issue handling
The module MUST keep an issue closed as `not_planned` closed when its findings hash matches and SHALL update its body without reopening when its findings hash changes.

#### Scenario: Not-planned issue with matching or changed findings
- **WHEN** a `not_planned` issue matches the group key with the same or a changed findings hash
- **THEN** unchanged findings send 0 edits and changed findings send 1 body edit with 0 state changes

### Requirement: Per-repository filing and finding caps
The module SHALL read hard per-repository caps from `roadmap.finding_issues` (`issue_limit` default 3, `weekly_issue_limit` default 10, `findings_limit` default 20), SHALL file at most `min(issue_limit, max(0, weekly_issue_limit - created_last_7_days))` new issues per run with no bonus for completed issues, and SHALL include at most `findings_limit` findings per issue, ordering new groups worst-first (`pages_faults`, `links`, `missing_functionality`, `stale_docs`, `lint`, `style`).

#### Scenario: Caps leave overflow groups and findings in the plan
- **WHEN** a run sees 0 finding issues created in the last 7 days, 1 job finding issue older than 7 days closed as completed after `last_run`, 10 new groups, or a group with 25 findings
- **THEN** the run cap stays `issue_limit` (3 by default, never receiving a bonus), each issue carries at most `findings_limit` (20 by default) findings, and overflow groups and findings stay in the plan

### Requirement: Intake filing with hidden marker and paced session
The module SHALL read marked issues in one search through the paced GitHub session and file new issues through `intake_candidate` with `filed_by="agent"` and a hidden HTML comment marker containing job, check, key hash, findings hash, and miss count.

#### Scenario: New group files through intake with marker
- **WHEN** a new group is filed using a declared title scope (`docs(docs)`, `feat(<area>)`, or `ci(docs)`)
- **THEN** one search runs, `intake_candidate` receives a `Filer.AGENT` candidate with the hidden marker, and no bare `gh` process runs

### Requirement: Dry-run and plan mode safety
The module SHALL send 0 GitHub requests under `--dry-run` and 0 write requests in `--plan` mode while returning planned create, edit, and close operations.

#### Scenario: Dry-run and plan modes make no unexpected mutations
- **WHEN** the command or module runs with `dry_run=True` or in `plan` mode
- **THEN** `--dry-run` sends 0 requests and `--plan` sends 0 writes while reporting planned creates, edits, and closes

### Requirement: A finding title takes its scope from the labels file in each form
The title of a finding issue SHALL take its declared scopes from `.github/labels.yml` of the checkout with the reader that intake uses, so the list form and the `labels` mapping form give the same scopes. With no labels file, only the scopes `docs` and `ci` SHALL be declared. A labels file that is no list of label specs SHALL raise a `ValidationError` that names the file.

#### Scenario: A labels file in the list form
- **WHEN** the labels file of the checkout is a list that holds `scope/roadmap` and a `feat` group of the area `roadmap` renders its title
- **THEN** the title is `feat(roadmap): <summary>`

#### Scenario: A labels file in the mapping form
- **WHEN** the labels file of the checkout holds `scope/roadmap` under `labels` and a `feat` group of the area `roadmap` renders its title
- **THEN** the title is `feat(roadmap): <summary>`

#### Scenario: A labels file that is no label list
- **WHEN** the labels file of the checkout is empty, is not YAML, or holds no list of label specs, and a finding group renders its title
- **THEN** a `ValidationError` names `.github/labels.yml`, and a command stops with that error
