# Proposal

## Why

Issue #12271: a weekly project review page leaves out the fallback paragraph on functional changes when the number of entries ends in `0`, such as 10, 20 or 130. The page drops the paragraph with the substring test `"0 functional change entries" in text` at `src/devops_cli/roadmap/project_review/page.py:1125` (the line number in the issue, 1182, is from an older tree). The same substring occurs in `"Recorded 10 functional change entries."`, which `_fallback_paragraphs` writes at `src/devops_cli/roadmap/project_review/narrative.py:194`. The fault shows when the model prose is unavailable, because only the fallback paragraph is filtered.

## What Changes

- In `_fallback_paragraphs` of `src/devops_cli/roadmap/project_review/narrative.py`, omit the `functional_change` fallback paragraph when the functional change count is 0. Keep writing `Recorded <count> functional change entries.` for every nonzero count, including 10.
- In `src/devops_cli/roadmap/project_review/page.py`, remove the fallback filter clause `(para.kind == "functional_change" and "0 functional change entries" in text)`. The page renders each fallback paragraph that the narrative holds.
- In `tests/roadmap/project_review/test_narrative.py`, add a test that a fallback narrative with 10 functional change entries renders the paragraph `Recorded 10 functional change entries.` on the page, and a test that a fallback narrative with 0 entries has no functional change paragraph. In `tests/roadmap/project_review/test_review_presentation.py`, remove the hand-built zero-entry fallback paragraph and its substring assertion, because the page no longer filters fallback text.
- The rendered project review page is observable behavior, so the change has a spec delta for `roadmap-project-review-page`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: add requirements that the fallback narrative keeps the functional change paragraph for a nonzero count and omits it for a count of 0.

## Impact

- Source: `src/devops_cli/roadmap/project_review/narrative.py`, `src/devops_cli/roadmap/project_review/page.py`.
- Tests: `tests/roadmap/project_review/test_narrative.py`, `tests/roadmap/project_review/test_review_presentation.py`.
- No change to model-written paragraphs, the model call sequence, `functional.change` fact extraction, the data model, commands, options, messages, settings, dependencies, manifests or documents.
- A saved `ReviewData` whose narrative holds a zero-entry fallback paragraph written by an older version now shows that paragraph, because the page no longer filters it. Regenerated narratives hold no such paragraph.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/roadmap/project_review/page.py:1123-1127` filters fallback paragraphs by `text.startswith(f"{win_prefix}facts:")` or `(para.kind == "functional_change" and "0 functional change entries" in text)`.
- `src/devops_cli/roadmap/project_review/narrative.py:183-202` (`_fallback_paragraphs`) takes `count = _numeric_from_fact(fc) if fc else "0"` and writes `f"Recorded {count} functional change entries."` for every call kind, including `functional_change`.
- The reproduction command `python3 -c 'print("0 functional change entries" in "Recorded 10 functional change entries.")'` prints `True`.
- `src/devops_cli/roadmap/project_review/functional.py:126-176` sets `n=len(items)` when items exist and returns `FactStatus.SKIPPED` with a reason when every source is empty, so a count of 0 reaches `_fallback_paragraphs` as no `ok` fact (`narrative.py:188`).
- The behavior is offline testable with a fixture `ReviewData` and `FunctionModel`; it needs no cluster, metric store or provider account.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check in the issue records verdict none and no open tool found. The fix is an internal numeric check in `_fallback_paragraphs` and the removal of one substring filter; no external tool or library applies. Cost: under 1,000 tokens to build, under 1,000 tokens to keep, and under 1 hour elapsed. Internal code deleted: the functional-change substring filter clause in `render_review_page` (`src/devops_cli/roadmap/project_review/page.py:1125`).
