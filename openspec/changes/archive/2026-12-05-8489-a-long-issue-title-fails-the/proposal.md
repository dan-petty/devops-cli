# Proposal: #8489

## Why

The `publish` phase of the stage Job fails an item whose issue title summary is longer than the room that the plan title leaves. `plan_texts` builds the title and the body of the plan pull request from the summary of the issue title (`src/devops_cli/roadmap/stage/stage_candidate.py:61-65`), and the stage Job calls it with `item.title` (`src/devops_cli/roadmap/stage/stage_job_phases.py:1006`). The lead `plan #<issue> ` counts toward the limit of `SUMMARY_MAX_CHARS`, 60 characters (`src/devops_cli/lang/en/messages.py:4360`, `src/devops_cli/roadmap/pull_form.py:34`), so the summary holds only the rest of the room, and `stage_plan_title` raises `stage_title_long` for a title whose part after the colon is longer (`src/devops_cli/roadmap/stage/stage_change.py:128-139`). The selection admits a summary of up to 60 characters (`long_title_reason`, `src/devops_cli/roadmap/stage/stage.py:649-656`), so an item whose summary is longer than the room of its number passes the selection, runs the full agent phase and then fails with the class `plan_defect`. Each retry fails the same way, because the issue title does not change and the agent cannot change it. Item #929 of the homelab repository fails with 61 characters after the colon.

## What Changes

- `plan_texts` fits the summary of the issue title to the room of the item before it builds the title. The new helper `fit_summary(summary, room)` cuts the summary at a word boundary with `textwrap.shorten` and an empty placeholder, so the title ends with no `...`, and it cuts a word that is longer than the room to the room. The room comes from the new `title_room(number)`: `SUMMARY_MAX_CHARS` less the characters of the lead `plan #<number> `.
- `stage_change.py` gains `title_room` and `plan_title(issue, shown, *, has_spec_scope=True)`, which builds the title from a summary that the caller has sanitized with `safe_title`. `stage_plan_title` is deleted, and `staging_title` calls `plan_title(issue, safe_title(summary))`.
- `plan_texts` sanitizes the summary once with `safe_title`, fits that text and passes it to `plan_title`. The body keeps the whole summary of the issue title, masked and sanitized by `_body` as it is now.
- The guard of `staging_title` stays as the backstop: a summary that is still longer than the room raises `stage_title_long`, and the item fails with `plan_defect`.
- The delta of `roadmap-stage/round` MODIFIES the requirement "A staged item gets a draft pull request", so the job shortens the summary at a word boundary, the body keeps the whole summary, and a number of 7 digits gets a shorter title instead of an error.
- `docs/roadmap/stage.md` names the shortening in step 4 and in the bullet of the `publish` phase.
- Tests: `tests/roadmap/stage/test_roadmap_stage_candidate.py` holds the fit, the title of an issue summary of 61 characters after the colon, the whole summary in the body, one word longer than the room and the count in UTF-16 units. `tests/roadmap/stage/test_roadmap_stage_title.py` holds `title_room` and `plan_title`.
- The title of a plan pull request is what a person and GitHub read, so the change carries a delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/round`: MODIFIES the requirement "A staged item gets a draft pull request", so the part of the title after the colon has at most 60 characters while the summary of the issue title is shortened at a word boundary, the body keeps the whole summary, and one word longer than the room is cut to the room and stays non-empty.

## Impact

- Code: `src/devops_cli/roadmap/stage/stage_candidate.py` and `src/devops_cli/roadmap/stage/stage_change.py`.
- Tests: `tests/roadmap/stage/test_roadmap_stage_candidate.py` and `tests/roadmap/stage/test_roadmap_stage_title.py`.
- Documents: `docs/roadmap/stage.md`.
- No setting, no dependency, no command and no message: `stage_title_long` stays as the backstop, so `devops docs generate` writes no new text.
- The active change of #7921 also edits `plan_texts`, to pass the fact `pull_request.refuse_breaking` of the project profile. The two changes touch different lines of that function, and no requirement is MODIFIED by both. The change that merges second rebases.
- After the release, the next stage Job of an item whose issue title is too long, such as #8515 (its Job failed with `stage_title_long` at 69 characters on 2026-12-05, after item #929 of the homelab repository was closed), builds a title of at most 60 characters after the colon, and its `publish` phase ends with no `stage_title_long` error.

## Feasibility

The premise holds in this checkout, at Python 3.14.10 and `uv` 0.13.13. Each probe is a `uv run python` heredoc of the plan run:

- `plan_texts(929, "929-shorten-the-plan-title", "fix(roadmap): shorten the plan title summary at a word boundary a")` raises `RoadmapStageError: The title of item 929 would have 61 characters after the colon, and the limit is 60. The summary of the plan does not fit the number of this item.` The summary has 51 characters, the lead `plan #929 ` has 10, and the sum is 61, as the log of the issue says.
- `long_title_reason` of the same title returns `None`, because 51 is at most 60. The selection admits the item, so it reaches `publish` and fails there, after the agent phase.
- `MESSAGES.roadmap.stage_title_lead.format(number=<n>)` gives `plan #<n> `, and the room is 53 less the count of the digits of the number: 52 for item 7, 50 for item 929, 47 for item 999999 and 46 for item 1000000.
- `textwrap.shorten("shorten the plan title summary at a word boundary a", width=50, placeholder="")` returns `shorten the plan title summary at a word boundary`, 49 characters: a prefix of the summary that ends at a space, with no `...`.
- `textwrap.shorten("a" * 80, width=50, placeholder="")` returns 50 `a`: one word longer than the room comes back cut to the room, and it is not empty.
- `summary_length` counts UTF-16 code units (`src/devops_cli/roadmap/pull_form.py:39-43`), so `textwrap.shorten("\U0001f600" * 60, width=50, placeholder="")` returns 50 emoji of 100 units and a title of that text still fails. A width of 25 characters gives 25 emoji of 50 units.
- `safe_title` grows a text: `ask @maintainer about the long plan title here now` goes from 50 to 52 characters, a comment opener adds 3, and ``fix ` ask @maintainer about the long plan title here now`` goes from 56 to 60, then from 60 to 68 at a second call. So the fit measures the sanitized text, and the title is built from that text once.
- `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_candidate.py tests/roadmap/stage/test_roadmap_stage_title.py` passes 57 tests in 75 s at the base, so a failure there is the new test of this change.
- Not checked: the log of the stage Job of item #929, which lives in another repository. The issue quotes it.

## Existing Tool Considered

The alternatives check of 2026-12-05 in the issue body returns `none`: the searches found no maintained library that builds a plan title from an issue title under a 60-character limit. The Python standard library `textwrap.shorten`, which the issue names, covers the word-boundary cut, and it is in the runtime of the devcontainer, so it adds no dependency. The change uses it and writes what it does not cover: the limit of 60 characters, the lead of the issue number, the count in UTF-16 units, the colon of the issue title, and the split of the title and the body. That is about 15 lines: `fit_summary` with its count of the characters that fit the units, `title_room` and `plan_title`. The written cost is about 2,000 tokens and 30 minutes to build, and about 1,000 tokens a year to keep and fix. The change deletes `stage_plan_title`, which only `staging_title` and one test call, and it moves the prefix case of `test_stage_plan_title_selects_prefix_from_spec_scope` to `plan_title`.
