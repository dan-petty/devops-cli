# Proposal: #12357

## Why

An open item whose title has no Conventional Commit type never gets a plan. Intake gives the item its `type/*` and `scope/*` labels, refine sets it Ready, and the stage job leaves it out in each sweep with the message `The title has no Conventional Commit type, so the branch has no type.`. The `retitle` sweep step records the result `clear` for such a title because it checks only an unlisted type and a long summary. This change marks an untyped title as a fault and lets intake write its type and scope from the labels that intake already set.

## What Changes

- The `retitle` sweep step records the fault `missing_type` for an open item whose title has no Conventional Commit type and no word in the position of a type, such as `The effects table shows an issue number as 7,001`. It records no `missing_type` fault for a title with an unlisted type word (`security(ssh): ...`), for a title whose last change a person made, and for a parent tracker.
- The due-job rules name the `retitle` job as due for an untyped title, as they already do for an unlisted type or a long title.
- Intake rewrites the title of a placed open item with the `missing_type` fault from its `type/*` and `scope/*` labels. The type comes from the inverse of `CONST_ROADMAP_COMMIT_TYPE_LABELS` (`type/bug` gives `fix`, `type/feature` gives `feat`), and the scope comes from the `scope/*` label. An item with no `type/*` label keeps its title and its fault.
- The summary of the rewritten title is the old title when it has at most `SUMMARY_MAX_CHARS` characters; else intake uses the `title_summary` of its triage call, as it does for the fault `title_length`. A title with no scope label has no scope in the new title.
- A title whose last change a person made and a parent tracker keep their titles. After one sweep of `retitle` and intake, the stage job takes an item whose title was the reproduction title.
- Update `docs/roadmap/intake.md`, `docs/roadmap/implement.md` and `docs/CLUSTER.md` for the new rule and the label-based rewrite. The stage-job message stays as it is; the spec drops its stale clause that `retitle` does not select an untyped title.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-retitle`: the `retitle` step records `missing_type`, the due-job rules name `retitle` for an untyped title, intake writes the type and scope from the labels, a person edit and a parent tracker keep the title, and the stage job takes the rewritten title.

## Impact

- Changed source: `src/devops_cli/roadmap/steps/retitle.py`, `src/devops_cli/roadmap/retitle.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/title_labels.py`.
- Tests: `tests/roadmap/test_roadmap_retitle_missing_type.py`, `tests/roadmap/intake/test_roadmap_intake_retitle_fault.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`.
- Documents: `docs/roadmap/intake.md`, `docs/roadmap/implement.md`, `docs/CLUSTER.md`.
- No new dependency, setting, metric, manifest or network egress. The change adds one rule to the existing `retitle` step and extends the existing intake title rewrite. No internal code is deleted.

## Feasibility

**Premise verdict:** holds

The premise holds in this checkout, at commit `d2f3bd29e` (`devops-cli 0.461.5`; the issue body names `main` at `917f8a21af`, v0.461.0). The behaviour that the body describes is present here:

- `_title_faults` (`src/devops_cli/roadmap/steps/retitle.py:253-262`) adds only `unlisted_type` and `title_length`. For an untyped title both `commit_type` and `unlisted_type` return None (`src/devops_cli/roadmap/commit_title.py:35-40`, `src/devops_cli/roadmap/commit_title.py:82-88`), so the fault list is empty and `_evaluate_item` logs `clear` (`src/devops_cli/roadmap/steps/retitle.py:283-299`).
- `has_title_fault` (`src/devops_cli/roadmap/steps/retitle.py:123-125`) recognises only `title_length` and `unlisted_type`, and `_rewritten_title` (`src/devops_cli/roadmap/intake/intake.py:1246-1268`) returns None for a candidate with no Conventional Commit type. Intake can therefore not write a type for a missing-type title.
- The stage job and the implement job leave out a title with no type with `stage_left_title_type` (`src/devops_cli/roadmap/stage/stage.py:531-536`, `src/devops_cli/roadmap/implement/implement.py:438`).
- The documents list only three retitle rules and two rewritten faults (`docs/roadmap/intake.md:167`, `docs/roadmap/intake.md:172`).
- The labels and the mapping that the fix needs already exist: `CONST_ROADMAP_COMMIT_TYPE_LABELS` (`src/devops_cli/config/constants.py:5117-5130`), the `type/*` and `scope/*` label accessors on `Subject` (`src/devops_cli/roadmap/intake/intake.py:364-374`), and the existing title-fault rewrite path in `_IntakePlanner.fix_placed_titles` (`src/devops_cli/roadmap/intake/intake.py:1618-1654`).

The issue data says seven repository items are in the state, which is issue data and not a claim this checkout can re-count without a GitHub read. One pull request; no dependency.

## Existing Tool Considered

The alternatives check in the issue records the verdict `none`, and its two searches found only Conventional Commit validators and labelers: commitizen `check` validates a message and cannot choose a type, and no listed tool assigns a type from a `type/*` label, maps `type/bug` to `fix`, or keeps a person's title edit. The change adds no tool and no dependency.

Written cost to build instead: about 12,000 tokens to implement and test, about 3,000 tokens to keep and fix, and about 1 hour elapsed. Internal code deleted: none; the change extends `RULE_*` handling in `steps/retitle.py`, `_needs_retitle` in `roadmap/retitle.py`, `_rewritten_title` in `roadmap/intake/intake.py`, and adds one reverse-label lookup beside `title_labels.py`.
