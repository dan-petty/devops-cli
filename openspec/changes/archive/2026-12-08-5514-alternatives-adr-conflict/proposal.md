# Proposal: #5514

## Why

The roadmap alternatives check (`src/devops_cli/roadmap/alternatives.py`) only confirms ADR rejections naming a candidate external tool (`_confirmed_adr`, `rejects()`), and refine (`src/devops_cli/roadmap/refine/refine.py`) receives only a one-line ADR index without rejected options. Items requesting an approach rejected by an ADR in force can reach Ready and stage with no recorded conflict (#5514).

## What Changes

- Add an optional `adr_conflict` object (`adr`, `option`, `quote`) to `AlternativesReply` and prompt instructions (`src/devops_cli/ai/tasks/roadmap_alternatives.md`), reusing the single model call and ADR decisions already sent.
- Add deterministic code confirmation (`confirm_adr_conflict` / `_confirmed_adr_conflict`) checking that the ADR is in `decisions`, the option is a non-chosen rejected option of that ADR, and the quote appears verbatim (whitespace-normalized) in the item text outside both job blocks; unconfirmed proposals are dropped.
- Add `AlternativesRecordKey.ADR_CONFLICT = "alternatives.adr_conflict"` (`src/devops_cli/roadmap/stores/store.py`) so `decode_job_record` keeps it, write the ADR number/option/quote JSON value on write (and clear on recheck with no conflict), log `adr_conflict` on the result line, and render one block line naming the ADR and option.
- Add setting `roadmap.alternatives.adr_conflicts` (`off`, `plan`, `on`; default `plan`) in `src/devops_cli/config/defaults.py` and `src/devops_cli/config/settings.py`: in `plan`, refine changes nothing; in `on`, refine sets `NextStep.EDIT` with a comment naming the ADR and option when the record holds a conflict for the current body, clearing once edited and rechecked without conflict.
- Document `adr_conflict`, `roadmap.alternatives.adr_conflicts`, and the `on`-mode gate in `docs/roadmap/alternatives.md` and `docs/roadmap/refine.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/adr`: Confirm `adr_conflict` proposals against `decisions`, rejected options, and item prose outside job blocks, leaving `docs/adr/`-free repos without extra calls.
- `roadmap-alternatives/verdicts`: Persist `alternatives.adr_conflict`, emit the check block line, and govern behavior via `roadmap.alternatives.adr_conflicts` (`off`, `plan`, `on`; default `plan`).
- `roadmap-refine/alternatives`: In mode `on`, put items with a current-body ADR conflict into `NextStep.EDIT` with a comment naming the ADR and option until edited and rechecked cleanly.

## Impact

- Fits in one pull request.
- Touches `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/adr.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/ai/tasks/roadmap_alternatives.md`, `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, and tests under `tests/roadmap/`.

## Feasibility

Confirmed in repository files:

- `src/devops_cli/roadmap/alternatives.py:258-279`, `1367-1415`, `2079-2165` define `AlternativesReply`, `_confirmed_adr`, record writes, and result logging.
- `src/devops_cli/roadmap/adr.py:449-585` expose `_options`, `_option_title_text`, `_says_chosen`, `_says_deferred`, and `item_names_tool`.
- `src/devops_cli/roadmap/stores/store.py:258-274`, `1252-1276` define `AlternativesRecordKey` and `decode_job_record`.
- `src/devops_cli/config/settings.py:1921-1925` defines `RoadmapAlternativesConfig.references` with `RowMode`.

## Existing Tool Considered

Reuses the existing alternatives agent run, Markdown AST option parser (`adr.py`), job record schema (`store.py`), and `RowMode` setting (`settings.py`), adding deterministic confirmation rather than an external catalog tool such as Backstage Tech Insights (which reads no ADRs in force or GitHub issue bodies).
