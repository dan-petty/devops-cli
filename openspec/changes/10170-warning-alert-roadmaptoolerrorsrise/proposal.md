# Proposal: #10170

## Why

`RoadmapToolErrorsRise` fires for `research_lookup` in the row `alternatives`. The original premise of #10170 is that `web_search` counts a failed provider as a tool error even when a later provider returns a hit. That premise does not hold: `web_search` tries the configured providers in order and raises `SearchFailed` only when no provider answered (`src/devops_cli/ai/web_search.py:322-370`).

The issue comment of 2026-12-16 gives the re-scope. The lookup fetches only the first search hit (`src/devops_cli/roadmap/ask_tools.py:165-168`). When that page is refused or fails, `lookup` returns the failure and counts a tool error, even when later hits can be read (`src/devops_cli/roadmap/page_fetch.py:107-142`). The alternatives row then counts an error for a lookup that could still answer. The comment also reports a 24-hour error ratio of 26.5% (33 of 125) for `research_lookup` in row `alternatives` against 27.4% in 7 days, below the 2x alert trigger, and page fetches of the row in 24 hours of ok 268, limit 41, refused 22 and error 15. Those numbers are issue data; this checkout holds no live eval or cluster read. The fix makes `lookup` try the next hit when a page is refused or fails, up to the number of hits that the search returned.

## What Changes

- In `ResearchAsk.lookup` (`src/devops_cli/roadmap/ask_tools.py`), try each hit that the search returned in order. Stop at the first hit whose page is read and frame and store that page as today. When no hit gives a page, return the outcome of the last page attempt. This is an observable behavior change of the tool `research_lookup`: a lookup that succeeds through a later hit returns `ok`, and only a lookup with no page read returns the last error, refused or empty outcome. So the change has a spec delta.
- Keep `web_search`, `PageFetch`, the page fetch limit, the tool error counter and the `RoadmapToolErrorsRise` alert rule unchanged. The alert threshold does not change.
- Update the `research_lookup` description in `docs/roadmap/alternatives.md` and `docs/roadmap/refine.md`, which currently say that the lookup fetches the top page.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-ask-tools`: `research_lookup` tries later search hits when a page is refused, fails or has no text, and returns the last attempt outcome only when no page is read.

## Impact

- Changed source: `src/devops_cli/roadmap/ask_tools.py`.
- Tests: `tests/roadmap/test_roadmap_ask_tools.py`.
- Documents: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`.
- No change to `src/devops_cli/ai/web_search.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/tool_metrics.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml` or the alert rule.
- No new dependency, setting, manifest or network egress. The lookup can make more page fetch attempts within the existing per-run page fetch limit.

## Feasibility

- The premise of the body is false in this checkout. `web_search` loops over configured providers, continues after a failed or empty provider, returns the first hits, and raises `SearchFailed` only when no provider answered (`src/devops_cli/ai/web_search.py:343-370`). `ResearchAsk.lookup` already offers every hit URL (`src/devops_cli/roadmap/ask_tools.py:165`) but calls `self.pages.page_of(hits[0].url)` and returns any non-`PageText` answer (`:166-168`).
- `PageFetch.page_of` returns a `ToolReturn` without a page for a non-https URL, a URL not offered or named, the per-run limit, a refused or failed fetch and an empty page (`src/devops_cli/roadmap/page_fetch.py:107-142`). The tool outcome of the answer is counted by the run (`src/devops_cli/roadmap/tool_metrics.py:309-316`), and `ok_answer` sets `ToolOutcome.OK` (`src/devops_cli/roadmap/agent_run.py:223-227`). So a lookup that returns the first page failure is counted as an error, and a lookup that reads a later page as `ok`.
- The alert description and rule are in `docs/CLUSTER.md:203` and `openspec/specs/roadmap-tool-errors/spec.md:67`; this change does not edit them.
- The observed alert and eval numbers in the issue comment are issue data. This checkout has no credential or access to the cluster eval grades, so this plan does not re-measure them. The re-scope of the comment is the basis of the plan.
- One pull request; no dependency.

## Existing Tool Considered

The alternatives check in the issue records no tool. The web searches in the issue found general research and monitoring pages, not a library for the fallback across search hits of `research_lookup`. No open tool covers this internal selection. This change builds a small internal fix. Cost: about 15,000 tokens to build, 4,000 tokens to keep and fix, and 1 hour elapsed. Internal code deleted: none; `ResearchAsk.lookup` replaces its first-hit-only fetch with the ordered loop.
