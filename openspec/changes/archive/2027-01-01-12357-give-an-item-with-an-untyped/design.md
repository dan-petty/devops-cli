# Design: #12357

## Context

See `proposal.md` - Why. The current title rules live in one owner (`src/devops_cli/roadmap/steps/retitle.py`): `_title_faults` (`:253-262`) produces `unlisted_type` and, for a title with a type, `title_length`; `_evaluate_item` (`:273-323`) writes `retitle.fault`, skips a person-edited title, or clears the fault. `has_title_fault` (`:123-125`) tells intake which fault tokens are title faults. Intake uses that predicate in `_rewritten_title` (`src/devops_cli/roadmap/intake/intake.py:1246-1268`) and in `fix_placed_titles` (`:1618-1654`), which plans title writes for placed items with a current `retitle.checked` mark. The due-job rule `_needs_retitle` (`src/devops_cli/roadmap/retitle.py:45-52`) feeds `retitle_items` and `due_jobs`.

The labels that identify a type and a scope already exist on the issue: `Subject.type_label` and `Subject.scope_label` (`src/devops_cli/roadmap/intake/intake.py:364-374`) read `type/*` and `scope/*`; `Item.labels` carries the same labels for placed items. `CONST_ROADMAP_COMMIT_TYPE_LABELS` (`src/devops_cli/config/constants.py:5117-5130`) is the single title-type-to-label table, and `title_labels.py` owns the forward mapping from title to labels (`requested_labels`, `title_labels`).

## Goals / Non-Goals

- Goals: record `missing_type` for an untyped title, make `retitle` due for it, and let intake write a deterministic title from the labels without a second model choice. Keep the person-edit and parent-tracker exemptions.
- Non-Goals: change the stage-job reason text or its title guard, add a new job or tool, add a metric, or rewrite titles of parent trackers or items with no usable `type/*` label.

## Decisions

### 1. Detect `missing_type` in the existing retitle rule

`RULE_MISSING_TYPE = "missing_type"` is added to `src/devops_cli/roadmap/steps/retitle.py` and exported with the other `RULE_*` names. A title has `missing_type` when `commit_type(title) is None` and `unlisted_type(title) is None`: it has no Conventional Commit type and no word in the type position. This matches the behavior proved by `src/devops_cli/roadmap/commit_title.py:35-40` (`commit_type`) and `:82-88` (`unlisted_type`): an unlisted word such as `security(ssh): ...` gives `unlisted_type`, a listed type or `task` gives no fault, and a title such as `The effects table shows an issue number as 7,001` gives neither and becomes `missing_type`.

`_title_faults` takes the item (or an `is_tracker` flag) so it can omit `missing_type` when `item.is_tracker` is true (`Item.is_tracker`, `src/devops_cli/roadmap/stores/store.py:819-827`). `title_length` is not added for a missing-type title because the current rule requires a type or an unlisted type word (`src/devops_cli/roadmap/steps/retitle.py:258-262`). `has_title_fault` includes `RULE_MISSING_TYPE`, so intake recognises the existing fault path.

A person's title remains guarded by the existing branch in `_evaluate_item` (`:276-293`): because `missing_type` makes `t_faults` non-empty, a title whose last rename was by a person gets `retitle.skipped` and no fault. The test checks the result is `skipped`, so it fails on the old code where an untyped title takes the `clear` path.

### 2. Make the due-job rule select an untyped title

`_needs_retitle` (`src/devops_cli/roadmap/retitle.py:45-52`) returns true for `missing_type` as well. `due_jobs` already leaves a tracker out before it reads the retitle rule (`src/devops_cli/roadmap/due.py:230-231`), and the skip mark still suppresses the job. This makes `devops roadmap explain` name `retitle` as due for an untyped title, as it already does for an unlisted type.

### 3. Map labels to a commit type with the inverse table

Add `commit_type_for_label(label)` to `src/devops_cli/roadmap/title_labels.py` beside `requested_labels`. It returns the first key of `CONST_ROADMAP_COMMIT_TYPE_LABELS` whose value equals the label, or None for an absent or unknown label. The table is ordered, and a collision gives the first listed type, except `type/infra`: `release-please-config.json` lists `perf` under "Performance Improvements", so `type/infra` gives `build` (its section is hidden) and not `perf`. The table order stays as it is, because other code reads it. `type/chore` gives `chore` (before `style` and `revert`), `type/bug` gives `fix`, `type/feature` gives `feat`, `type/task` gives `task`.

### 4. Extend the intake rewrite for `missing_type`

`_rewritten_title` takes the item's or subject's labels in addition to the current title, triage `title_summary` and fault string:

- If the fault string holds `missing_type`, read the first `type/*` label and the first `scope/*` label. When `commit_type_for_label` returns None (no label or an unknown label), return None so the title and the `missing_type` fault stay.
- The summary is the old title with its ends stripped when `summary_length(old_title) <= SUMMARY_MAX_CHARS`. The first letter of the first word goes to lower case when that word has one capital letter at its start and at least two letters (`The` gives `the`); a word such as `SLO`, `GitHub` or `A11y` stays as it is. Without this step the title keeps the capital letter, and no commit title of the repository starts its summary with a capital letter. Else it is the cleaned `title_summary` of the triage call (`" ".join(raw_summary.split())`), and it must be non-empty and within the limit, as the existing `title_length` branch requires (`src/devops_cli/roadmap/intake/intake.py:1252-1260`). The limit uses `summary_length`, the repository's UTF-16 character count (`src/devops_cli/roadmap/pull_form.py:41-45`).
- The candidate is `<type>(<scope>): <summary>` when a scope label has text, else `<type>: <summary>`. It is rejected when it equals the old title, has no commit type or has a summary over the limit, as today (`src/devops_cli/roadmap/intake/intake.py:1261-1267`).
- The existing `title_length`/`unlisted_type` behavior is unchanged. `fix_placed_titles` passes `item.labels` and skips a parent tracker with `missing_type`; `_propose` passes `subject.labels`. Intake clears `retitle.fault` and emits the existing fix metrics only when a new title is written (`src/devops_cli/roadmap/intake/intake.py:1919-1930`, `:2259-2299`).

### 5. Keep the stage guard and adjust the stale requirement wording

The stage and implement title guards stay as they are (`src/devops_cli/roadmap/stage/stage.py:531-536`, `src/devops_cli/roadmap/implement/implement.py:438`): after the rewritten title has a listed type, `commit_type` returns it and the guard does not skip the item. The existing `roadmap-retitle` requirement says a title with no type does not name the retitle job "because the job does not select that title". That clause becomes false; the requirement is modified to state the reason text without the false cause, and the code message stays unchanged.

### Rejected alternatives

- Add a new sweep row, job or tool for untyped titles. Rejected because the alternatives check in the issue records `none`, and `src/devops_cli/roadmap/steps/retitle.py:253-262` is the single owner of title faults; a second owner would duplicate the person-edit, skip-mark and fault-mark paths.
- Ask the triage model for the type instead of using the labels. Rejected because `CONST_ROADMAP_COMMIT_TYPE_LABELS` (`src/devops_cli/config/constants.py:5117-5130`) and the `type/*`/`scope/*` labels already record the type and scope, and the issue asks for the label mapping; the model call remains only for `title_summary` when the old title is too long.
- Make `retitle` write the title itself. Rejected because `retitle` is a non-model sweep step and intake already owns title rewrites and clears `retitle.fault` (`src/devops_cli/roadmap/intake/intake.py:1246-1268`, `:2259-2299`).

## Risks / Trade-offs

- A `type/*` label with several commit types (`type/infra`, `type/chore`) picks the first type of `CONST_ROADMAP_COMMIT_TYPE_LABELS`; this is deterministic and covered by the design decision. A future type would need its own entry or an explicit mapping.
- A title with a colon in the type position but an uppercase or otherwise non-matching head is detected as `missing_type`; this follows the `_HEAD` pattern of `unlisted_type` (`src/devops_cli/roadmap/commit_title.py:30,86-88`) and lets intake write a valid title from the labels.
- A parent tracker with an untyped title gets no `missing_type` fault and is not rewritten; this matches the tracker rule and keeps the tracker title for the sub-issues.
- A stale `missing_type` mark after a person rename is still filtered by `_current_retitle_fault` and the `retitle.checked` hash (`src/devops_cli/roadmap/intake/intake.py:1239-1243`), so the person's title stays.

## Open Questions

None.
