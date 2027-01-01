# Design

## Context

See `proposal.md` - Why.

- `_fallback_paragraphs` (`src/devops_cli/roadmap/project_review/narrative.py:183-202`) builds one paragraph for each kind in `calls`. The call list always includes `functional_change` (`narrative.py:341`). For that kind it finds the `functional.change` fact among `ok_facts`, formats its value with `_numeric_from_fact` (`narrative.py:156-167`), or uses `"0"` when no `ok` fact exists, and writes `Recorded <count> functional change entries.` (`narrative.py:194`).
- `functional_change` (`src/devops_cli/roadmap/project_review/functional.py:126-176`) records `n=len(items)` for a non-empty value and returns a `SKIPPED` fact with a reason when every source is empty. `ok_facts` excludes facts whose status is not `OK` (`narrative.py:188`), so a count of 0 appears as no `ok` fact.
- `render_review_page` (`src/devops_cli/roadmap/project_review/page.py:1123-1127`) drops a fallback paragraph whose text starts with `Window <id> facts:` or whose kind is `functional_change` and whose text contains `0 functional change entries`. The substring also matches counts such as 10, 20 and 130.

## Goals / Non-Goals

**Goals:**

- Show the fallback functional change paragraph for every nonzero count, including 10.
- Write no fallback functional change paragraph for a count of 0.
- Decide the omission where the numeric count is known, and remove the substring filter from the page.

**Non-Goals:**

- Change the model-written narrative, the model call sequence, or the prompt.
- Change `functional.change` fact extraction, its `SKIPPED` status or its reason.
- Change the page template, the styling, the executive summaries or other fallback paragraphs.
- Filter zero paragraphs from an older saved `ReviewData` in the page.

## Decisions

### D1: Omit the zero paragraph in `_fallback_paragraphs`

In `_fallback_paragraphs`, compute the numeric count of the `functional.change` fact. Use the fact `n` when it is set, else the length of a list value, matching the order of `_numeric_from_fact` (`narrative.py:156-167`). When the fact is absent or the count is 0, skip the `functional_change` paragraph instead of appending it. For a nonzero count, keep the current text `Recorded {count} functional change entries.`.

### D2: Remove the substring filter from `render_review_page`

Delete the condition `or (para.kind == "functional_change" and "0 functional change entries" in text)` at `page.py:1125`. Keep the existing `text.startswith(f"{win_prefix}facts:")` fallback filter because this change does not touch that behavior. The page then renders each fallback paragraph that the narrative holds.

## Rejected alternatives

- **Filter by a numeric count in `render_review_page`.** Rejected because `render_review_page` receives `ReviewNarrative` paragraphs as rendered text (`page.py:1121-1127`); it would have to parse the number back out of `para.text` that `_fallback_paragraphs` formatted at `narrative.py:194`, or read `data.facts` again and repeat the count rule that the narrative already holds.
- **Keep the substring filter.** Rejected because `python3 -c 'print("0 functional change entries" in "Recorded 10 functional change entries.")'` prints `True`, so the filter still drops the paragraphs for 10, 20 and 130 entries.
- **Make `functional_change` return no fact for zero entries.** Rejected because `functional.py:170-176` already records the empty result as a `SKIPPED` fact with the reason `MESSAGES.roadmap.review_no_functional_change`, and the existing requirement "The functional change falls back to the merged pull request titles" in `openspec/specs/roadmap-project-review/run/spec.md:94-103` requires that skipped fact in `data.json`.

## Risks / Trade-offs

- A saved `ReviewData` with a fallback zero-entry paragraph written by an older version now renders that paragraph, because the page no longer filters it. This follows the pre-1.0 rule that artifacts describe the final state, and a newly generated narrative holds no zero paragraph.
- The page now relies on the narrative writer to omit zero paragraphs. The behavior tests cover both the writer and the rendered page.

## Open Questions

None.
