# Keep a person's title after job comments and stale marks

## Why

Closes #5627. The retitle step decides a person's edit by comparing times. `person_changed_title` (`src/devops_cli/roadmap/retitle.py:76-92`) reads a rename as a person's edit only when it comes after the last job comment. A refine "next step" comment is a job comment (`src/devops_cli/roadmap/stores/comment_registry.py:153`). After such a comment, the step finds no person edit, writes `retitle.fault`, and intake rewrites the title that the person set.

Intake has a second gap. `fix_placed_titles` and the placed-item selection read `retitle.fault` without checking that the mark belongs to the current title (`src/devops_cli/roadmap/intake/intake.py:1462`, `:1642`). A title edit sends an `issues` `edited` webhook, which runs a scoped intake before the retitle step reads the item again. A stale mark then rewrites the new title.

## What Changes

- The timeline read of the title changes (`_RENAMES_QUERY`, `src/devops_cli/roadmap/stores/github_store.py:700-707`) selects the actor of each `RenamedTitleEvent`, in the same request as today. The store returns the newest change with a flag that tells a `User` actor from any other actor.
- The retitle step keeps a title whose last change a person made. Comment times no longer decide. An App or another bot is not a person, so the App rename of a title keeps the rewrite rules.
- Intake rewrites the title of a placed item from `retitle.fault` only when `retitle.checked` equals the hash that the skip mark covers (`skip_hash`). A mark for an older title waits for the next retitle pass.
- The removed names are `person_changed_title`, `_is_job_comment`, the message `retitle_reason_person_edit` and the store method `last_renamed_at`.
- The spec `openspec/specs/roadmap-retitle/spec.md` and `docs/roadmap/intake.md` describe the actor rule and the mark check.

This change alters behavior that a consumer observes (the title of an item and the result of the retitle row), so it carries a spec delta. It fits one pull request.

## Feasibility

- The time rule is in `src/devops_cli/roadmap/retitle.py:76-92`, and the step calls it at `src/devops_cli/roadmap/steps/retitle.py:245-246`. Confirmed by reading the code on `origin/main` at `3d539e0a1`.
- The test `test_a_person_title_survives_a_body_edit` (`tests/roadmap/test_roadmap_retitle_type.py:134`) adds no job comment between the rename and the body edit, so it does not reach the gap. Confirmed by reading the test.
- GitHub GraphQL `RenamedTitleEvent` has an `actor` field of the interface `Actor`, and a `__typename` of `User` for a person and `Bot` for an App. Source: https://docs.github.com/en/graphql/reference/objects#renamedtitleevent.

## Existing Tool Considered

No open tool decides who owns a roadmap title. The change reuses the timeline query that the store already sends. Build cost: about 0 model tokens and about 2 hours of elapsed time. The change deletes the time rule and its message.
