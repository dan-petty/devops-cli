# Tasks

## 1. The plan title fits the room of the item

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_candidate.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `src/devops_cli/roadmap/pull_form.py`, `tests/roadmap/stage/test_roadmap_stage_candidate.py`, `tests/roadmap/stage/test_roadmap_stage_title.py`. Changes: `src/devops_cli/roadmap/stage/stage_candidate.py`, `src/devops_cli/roadmap/stage/stage_change.py`, `tests/roadmap/stage/test_roadmap_stage_candidate.py`, `tests/roadmap/stage/test_roadmap_stage_title.py`.
Adds: `fit_summary`, `title_room`, `plan_title`. Deletes: `stage_plan_title`, `test_a_summary_too_long_for_the_title_stops_the_item`

- [x] 1.1 Write the failing tests of `fit_summary` and `plan_texts` in `tests/roadmap/stage/test_roadmap_stage_candidate.py`: a summary of the room comes back unchanged; the summary `shorten the plan title summary at a word boundary a` (51 characters) with a room of 50 comes back as `shorten the plan title summary at a word boundary` (49 characters, a prefix of the summary whose next character is a space, with no `...`); one word of 80 characters with a room of 50 comes back as 50 characters and is not empty; 60 emoji with a room of 50 come back as 25 emoji. Add the cases of `plan_texts` for item 929 with that summary of 51 characters, for item 999999 with a summary of 47 characters, and for item 1000000 with 60 emoji; each needs a change folder of its own issue, because the plan form compares the folder with the title (such as `929-shorten-the-plan-title`, `999999-spare-whitespace` and `1000000-emoji`), and each expects at most 60 characters after the colon, a whole summary of 47 characters for item 999999, 23 emoji for item 1000000, and a body that holds the whole summary. Delete `test_a_summary_too_long_for_the_title_stops_the_item`, which asserts the refusal that this change removes; the refusal of `staging_title` stays tested in `tests/roadmap/stage/test_roadmap_stage_title.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_candidate.py` fails on the base
- [x] 1.2 In `tests/roadmap/stage/test_roadmap_stage_title.py`, replace the import and the call of `stage_plan_title` in `test_stage_plan_title_selects_prefix_from_spec_scope` with `plan_title`, which takes the summary as `safe_title` writes it, and add a case that `title_room` is 52 for item 7, 50 for item 929, 47 for item 999999 and 46 for item 1000000.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_title.py` fails on the base
- [x] 1.3 In `src/devops_cli/roadmap/stage/stage_change.py`, add `title_room(number)`, the limit `SUMMARY_MAX_CHARS` less `summary_length` of the lead `MESSAGES.roadmap.stage_title_lead.format(number=number)`, and `plan_title(issue, shown, *, has_spec_scope=True)`, which measures the lead plus `shown` and composes the title as `stage_plan_title` does now. Delete `stage_plan_title`, and make `staging_title` call `plan_title(issue, safe_title(summary), has_spec_scope=...)`. Keep the refusal `stage_title_long` and the statement of the docstring of `staging_title` that it cuts nothing.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_title.py` passes
- [x] 1.4 In `src/devops_cli/roadmap/stage/stage_candidate.py`, add `fit_summary(summary, room)`: it returns `summary` when `summary_length(summary)` is at most `room`, and else `textwrap.shorten(summary, width=<the most characters of summary whose units fit room>, placeholder="")`. Make `plan_texts` build the title with `plan_title(number, fit_summary(safe_title(summary), title_room(number)))` and the body with the whole `summary`, and correct the module docstring, which says that the round leaves out each item whose summary does not fit.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_candidate.py` passes
- [x] 1.5 Run the checks of the changed module and the publish phase, which builds the plan texts.
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage_candidate.py src/devops_cli/roadmap/stage/stage_change.py tests/roadmap/stage/test_roadmap_stage_candidate.py tests/roadmap/stage/test_roadmap_stage_title.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/stage/stage_candidate.py src/devops_cli/roadmap/stage/stage_change.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_publish.py`

## 2. The stage document names the shortening

Kind: documents. Reads: `docs/roadmap/stage.md`. Changes: `docs/roadmap/stage.md`.

- [x] 2.1 In step 4 of `docs/roadmap/stage.md` and in the bullet of the `publish` phase of "The phases of the stage Job", add one sentence: a summary of the issue title that is longer than the room that `plan #<issue> ` leaves is cut at a word boundary, so the title has at most 60 characters after the colon and the body keeps the whole summary. Keep each paragraph on its one line.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files docs/roadmap/stage.md`

## Criteria

- Group 1: The title of item 929 for a summary of 51 characters has at most 60 characters after the colon, its summary is a prefix of the issue summary that ends at a space, and its body holds the whole summary (acceptance criteria 1 and 2 of #8489).
- Group 1: A summary that fits the room comes back unchanged, one word longer than the room gives a non-empty summary of at most the room, and an emoji counts as two units.
- Group 1: `staging_title` still refuses a title over the limit with `stage_title_long`, and the publish phase builds the title of a plan.
- Group 2: `docs/roadmap/stage.md` names the shortening, and the docs row and the Markdown check pass.

## Workflow follow-up

- Acceptance criterion 3 of #8489: after the release of this change, the next stage Job of an item whose issue title is too long, such as #8515 (its Job failed with `stage_title_long` at 69 characters on 2026-12-05; item #929 of the homelab repository is closed and has no next Job), ends its `publish` phase with no `stage_title_long` error and reaches a draft plan pull request. A second agent reads the log of that Job and posts the result on #8489 (`SECURITY.md:72`). This check needs the release and the live Service, so it does not hold Ready.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
