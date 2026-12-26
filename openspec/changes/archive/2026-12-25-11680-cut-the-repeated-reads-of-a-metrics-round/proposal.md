# Proposal

## Why

Issue #11680: after #11664 a round of the row `metrics` still sends three reads for each repository that seldom give a new answer: `.github/labels.yml`, `openspec/changes` and the visibility of the repository. With them, a repository gets 16 or 17 requests an hour with the status `none`, and the limit is fewer than 15 (`docs/CLUSTER.md`, step 12).

## What Changes

- The metrics row asks `read_inbox` for the counted kinds only. The call then sends no read that only another kind needs: the entries of `openspec/changes`, the check runs of the drafts and the newest commit of the labels file.
- The metrics row reads `.github/labels.yml` from the default branch of the clone that the rows share, while a fetch ended in it in the last 15 minutes. If not, or if the clone does not hold the file, it reads GitHub as before.
- `devops roadmap inbox` reads and shows the same as before.

The change fits one pull request with #11664, because both take away reads of the same round.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `metric-instruments`: the metrics row counts the inbox with no contents request while the clone is up to date.

## Impact

- `src/devops_cli/roadmap/inbox.py`, `src/devops_cli/roadmap/pull_labels.py`, `src/devops_cli/roadmap/run.py`, `src/devops_cli/config/constants.py`, `docs/roadmap/inbox.md` and the tests.
- The count of the labels can be 15 minutes old, which is the interval of the row.
- No new dependency, setting or message. The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

- `COUNTED_KINDS` does not hold `stale_change` or `draft`, so the row read `openspec/changes` and the check runs of the drafts, and used no line of them.
- On 2026-12-25 at 23:52 UTC, the clone of each of the 9 repositories on the claim `roadmap-service-home` had a `FETCH_HEAD` that was less than 3 minutes old. The CronWorkflow `roadmap-sweep` runs every 5 minutes, and its row `watch` needs the clone.
- With the two reads gone, 4 or 5 traffic reads and about 4 visibility reads stay in an hour, so the sum is about 9.

## Existing Tool Considered

`read_file_at_revision` of the project (`src/devops_cli/git/operations.py`) reads a file of a revision with git, and covers the need.
