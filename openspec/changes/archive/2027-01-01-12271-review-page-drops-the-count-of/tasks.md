# Tasks

## 1. Fix the fallback functional change paragraph

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/narrative.py`, `src/devops_cli/roadmap/project_review/page.py`, `tests/roadmap/project_review/test_narrative.py`, `tests/roadmap/project_review/test_review_presentation.py`. Changes: `src/devops_cli/roadmap/project_review/narrative.py`, `src/devops_cli/roadmap/project_review/page.py`, `tests/roadmap/project_review/test_narrative.py`, `tests/roadmap/project_review/test_review_presentation.py`.

- [x] 1.1 Add tests to `tests/roadmap/project_review/test_narrative.py` for a fallback review with 10 functional change entries, which renders `Recorded 10 functional change entries.` in visible page text, and a fallback review with 0 functional change entries, whose narrative has no functional change paragraph and whose page shows no functional change section. Use a fixture `ReviewData` and a `FunctionModel` that forces the fallback path, and extract visible HTML text without `<script>` blocks because the embedded JSON also holds narrative text.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_narrative.py`
- [x] 1.2 In `_fallback_paragraphs` of `src/devops_cli/roadmap/project_review/narrative.py`, compute the numeric functional change count from the `functional.change` fact (`n` when set, else the length of a list value) and skip the `functional_change` paragraph when the fact is absent or the count is 0. Keep the text `Recorded {count} functional change entries.` for nonzero counts.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_narrative.py`
- [x] 1.3 Remove the condition `or (para.kind == "functional_change" and "0 functional change entries" in text)` from `render_review_page` in `src/devops_cli/roadmap/project_review/page.py`. In `tests/roadmap/project_review/test_review_presentation.py`, remove the hand-built zero-entry fallback `functional_change` paragraph from the narrative fixture and the `assert "0 functional change entries" not in visible_text` line.
  Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_narrative.py tests/roadmap/project_review/test_review_presentation.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/project_review/test_narrative.py tests/roadmap/project_review/test_review_presentation.py` on `origin/main` and post in one comment on #12271 that both behavior tests of the fallback functional change paragraph pass and the presentation tests pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
