# Proposal: offer read_comment only when the request names it

## Why
Issue #9225. `AlternativesTools.tools()` always registered `read_comment`, and the task prompt named it on every run. In the 7 days to 2026-12-09, 617 alternatives runs made 0 calls to it (`devops_cli_roadmap_tool_calls_total{tool="read_comment"}`), and the alert `RoadmapServiceToolUnused` fired for about 79 hours. The request holds the note about `read_comment` only when the job comments do not all fit: a sample of 40 open items gave at most 8,848 characters of job comments for one item, far below the budget of 4,096 tokens. The tool schema and the prompt line went with each of the 3,656 requests.

## What Changes
- `job_comments_fit` computes the fit of the job comments once. The check gives it to `alternatives_request` (`fitted`) and to `AlternativesTools` (`comments_indexed`), so the note and the tool use one rule: `comments_indexed(fitted)` is true when the request lists older comments by index or leaves some out.
- `AlternativesTools.tools()` holds `read_comment` only when `comments_indexed` is true.
- The line about `read_comment` leaves `roadmap_alternatives.md`. The note of the request names the tool when it is there.
- The spec `roadmap-alternatives/agent` says so.

## Capabilities
- Modified: `roadmap-alternatives/agent`.

## Impact
A request with comments that fit has one tool less and one prompt line less. 7 days after the release, `ALERTS{alertname="RoadmapServiceToolUnused",row="alternatives",tool="read_comment"}` returns no series. `read_adr` stays as it is: #9093 added it on 2026-12-08, so it has less than 7 days of data.

## Feasibility
- `git grep -n read_comment src/devops_cli/roadmap/alternatives.py` before the change shows the unconditional registration in `tools()` and the note under `fitted.index or fitted.unlisted` only.
- The prompt line was `roadmap_alternatives.md:17`.

## Existing Tool Considered
pydantic-ai builds the tool list from the `Tool` list that the caller gives, so a condition in `tools()` is enough. A `prepare_tools` hook can hide a tool for each request, but the condition is known before the run, so a hook adds nothing.
