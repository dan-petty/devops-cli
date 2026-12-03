---
status: accepted
date: 2026-12-03
decision-makers: [owner]
issue: 5246
tracker: 5233
supersedes: ["0021"]
amends: ["0023", "0025"]
body-hash: 6259237a8a781f97e0ab38c8170fe23bdf1369b101e3e0f6dc016266c02141ef
---

# Job limits are settings with soft caps and hard ceilings

## Context and Problem Statement

ADR 0021, ADR 0023 and ADR 0025 write the caps of the roadmap jobs as numbers in the text of the record. A change of a number then needs a new record or a release. On 2026-11-11 the owner asked to loosen the caps, and to extend a soft cap while a run makes progress. On 2026-11-13 the owner asked to double each limit of a job under 80 % success and to try values until one works. #5440 then made the attempt limits settings with a ceiling. This record, ADR 0047 and ADR 0049 supersede ADR 0021 together. This record keeps the rules of the limits and of the row modes.

## Decision Drivers

- A person or an agent changes a count with no release and with no edit of a record.
- A spend ceiling and a count of new issues stop a flood, so no run raises them.
- An inner limit stops before the limit around it, with its own message.
- A new row shows its plan before it writes to GitHub.

## Considered Options

- **Settings with soft caps and hard ceilings, and a RowMode for each row**: chosen.
- **Caps as numbers in the records and as constants**: rejected, because each change then needs a release, and an accepted record does not change.
- **A progress extension for each cap**: rejected, because a USD ceiling and a weekly count of new issues stop an intake flood.
- **"The first runs only plan" as a count of runs**: rejected, because a count of runs gives no stop switch and no way back to `plan`.
- **Three batch issues a week for the drift of the documents**: rejected, because one issue for each fingerprint closes by itself after clean runs (#5151).

## Decision Outcome

Chosen option: "Settings with soft caps and hard ceilings, and a RowMode for each row", because a setting changes with no release, and a hard ceiling keeps the spend and the count of new issues bounded.

### Limits

- Each count, time and token limit of a roadmap job is a setting of its job section, `roadmap.<row>.*`, with `_` in place of each `-` of the row name. Its default is the value of today. A count changes by the eval band of its job ([job success](../roadmap/job-success.md)).
- A soft cap can get a bounded extension while the run makes progress (#4843). The settings load refuses a value above 4 times the default (`CONST_ROADMAP_LIMIT_CEILING_FACTOR`).
- USD ceilings stay hard, and so do the caps on new issues and on other weekly output counts. No progress extension applies to them, and no run raises its own ceiling. A change of a USD ceiling is a pull request that gives the spend for each success and the eval band of the job. The merge of a person accepts it.
- Each inner limit is shorter than the limit of the call around it, so the inner limit stops first. The settings load refuses an inner limit above its outer limit. The deadline of a Job is the sum of its step limits plus at least 300 s, because the start of a pod takes up to 108 s.

### Row modes

- Each row has the mode `off`, `plan` or `on` (`RowMode`) in `roadmap.<row>.mode`. Mode `off` is the stop switch. Mode `plan` writes the plan to the log and nothing to GitHub. RowMode plan replaces "the first runs only plan".
- A new row starts in mode `plan`. A row that replaces a live row starts in mode `on`, so that the work of the live row does not stop.
- An agent reads the plan log of 30 or more runs against the eval bands. When the planned actions reach band 80 or better, the agent proposes mode `on` in a pull request that gives n and the interval. The merge of a person sets the mode.

### The brain and the drift lane (amends ADR 0023 sections 1, 3 and 4, and ADR 0025 section 3)

- The USD ceilings of ADR 0023, 0.10 USD for a daily run and 0.50 USD for a weekly run, are settings and stay hard.
- The counts of ADR 0023, 5 area checks a week, 2 proposals a week and 2 insight issues a week, are settings and stay hard, because they are weekly output counts.
- RowMode plan replaces "the first 2 weekly runs only plan".
- The drift lane of ADR 0025 files one issue for each fingerprint: one check class on one page. A run edits the open issue and closes it after 2 clean runs. A run files at most 3 new issues for each repository, with at most 20 findings each. These caps are settings and stay hard. The lane starts in RowMode plan.

### Consequences

- Good, because a count changes with no release, and the ceiling bounds each change.
- Good, because no record holds a value that a setting holds, so a new value changes no record.
- Bad, because the settings load must know each pair of an inner and an outer limit, and a new pair needs its own check.

### Confirmation

`tests/config/test_roadmap_job_limit_settings.py` refuses a value above its ceiling and an inner limit above its outer limit. Each settings load runs the same checks on the defaults. `tests/roadmap/test_roadmap_limit_classes.py` gives each limit its class. `tests/invariants/test_adr_records.py` keeps the links of this record.

## More Information

- The settings: [the configuration reference](../CONFIGURATION.md), the sections `roadmap.*`.
- The specs: `openspec/specs/roadmap-job-limits/spec.md` and `openspec/specs/roadmap-service-limits/spec.md`.
- The progress-aware caps: #4843. The drift lane: #5151.

## Status History

2026-12-03: Supersedes ADR 0021 together with ADR 0047 and ADR 0049, and amends ADR 0023 sections 1, 3 and 4 and ADR 0025 section 3 (#5246).
