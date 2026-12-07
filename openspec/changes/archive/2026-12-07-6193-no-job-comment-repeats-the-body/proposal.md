# No job comment repeats a line of the issue body

## Why

Closes #6193. The owner rule of 2026-11-17: a job posts no duplicate content to an issue or a pull request, and content of the body is not in a comment too. Seven areas of the rule were delivered (#6194 to #6200). Two parts had no delivery: no general test fails on a body repeat, and the incident job breaks the rule. Its repeat comment holds `signal.summary`, which the issue body holds too, and the run time, so the EVENT hash changes on each run and the job posts a new comment every 11 minutes while an alarm stays active.

## What Changes

- The store fake `InMemoryRoadmapStore.job_comment` fails a test when a job comment holds a content line of the body of its issue. A content line is no blank line, no hidden marker or HTML tag, no heading, no table rule and no fence. A person comment and an old comment are not looked at. A test of the fake itself proves the rule.
- The new check found the alternatives job: its comment listed the links of the reference step that the block lists too, and its folded list of sources held a source that the block lists as documentation. The comment now holds neither, because `_comment_of` builds the comment from the check without the reference sections, and `_folded_section` leaves out the sources that the block lists.
- The incident repeat comment is an EVENT with the fact `class_key` only, and its text holds no summary and no run time: ``Incident trigger `<class_key>` remains active.``. `raise_incident_alarm` takes the `facts` of the comment. A third run of an active alarm posts no comment.
- `docs/roadmap/alternatives.md` and the capabilities `roadmap-incident`, `roadmap-alternatives/search` and `roadmap-service-logs` state the rules.

## Capabilities

- `roadmap-incident`: one repeat comment for each open issue.
- `roadmap-alternatives/search`: the links are in the block, not in the comment.
- `roadmap-service-logs`: no job comment repeats a line of the body.

## Impact

An active incident alarm posts one repeat comment for each open issue, and no more. The alternatives comment is shorter. The block of the body keeps the links.

## Feasibility

On `origin/main` the check fails 9 tests of the alternatives references and the test of an alternatives block that a person left open, and passes none that it should not. After the fix, `uv run pytest tests/roadmap tests/github` passes. The HTTP fakes (`WebFake`, `GitHubApiFake`) route a post to a store whose comment list the test seeds, so the incident test seeds that list and shows the third run posting nothing.

## Existing Tool Considered

pytest and the existing fakes do the check, as the issue says. No new tool is needed: about 25 lines in the fake and one 6-line change in each of two jobs, about 40k tokens and 3 hours.

## Out of scope

The issue also names `WebFake` and `GitHubApiFake` for the check. They hold no issue body unless a test seeds one, and the job tests that reach them post through `post_client_job_comment`, which the incident test now proves with the seeded list. A check in each of them would repeat the check of the store fake with no job that it finds, so it is left out.
