# Proposal

## Why

`devops roadmap explain <number>` does not name `alternatives` in the line `Due jobs:` for an item whose check is old, or whose check read other ADRs. The round of the alternatives check takes the same item. `due_jobs` had its own rule, which compared only the hash of the text (#11798).

## What Changes

- The new module `src/devops_cli/roadmap/alternatives_due.py` holds the rule `check_is_due`. The round and `due_jobs` call it.
- `skip_class_of` moves to that module, because the rule needs it and `due.py` does not import the module of the check.
- `devops roadmap explain` gives the rule `roadmap.alternatives.recheck_days` and the hash of the ADRs. It reads the ADRs from its clone, at the commit of the default branch that it fetched.

The output of `devops roadmap explain` changes, so the change carries a spec delta.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:

- `roadmap-due-jobs` (`openspec/specs/roadmap-due-jobs/spec.md`): one ADDED requirement, "One rule says that the alternatives check is due".

## Impact

- Code: `src/devops_cli/roadmap/alternatives_due.py` (new), `alternatives.py`, `alternatives_phases.py`, `due.py`, `explain.py` and `adr.py` in the same folder.
- Tests: `tests/roadmap/test_roadmap_alternatives_due.py` (new), `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_due_jobs.py`.
- Document: the row `alternatives` of `docs/ROADMAP_WORKFLOW.md`.
- No round changes: the rule of the round is the one that stays.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

- The new test fails before the change for an old check, for other ADRs, and for a record that has a hash and no time of a check. The round takes an item with no time, so `due_jobs` does now too.
- The other two callers of `due_jobs` read only the jobs `stage` and `implement` (`throttle_waiting` in `explain.py` and `watch_row.py`), so they give no hash of the ADRs.
- A read of the 82 files of `docs/adr` from the clone took 2.6 seconds on a busy computer. `explain` makes this read only for an item with a check and with no skip class.

## Existing Tool Considered

None. The rule is a check of the roadmap Service on its own record.
