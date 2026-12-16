# Design

## Context

See `proposal.md` - Why. `ResearchAsk.lookup` does the store-first lookup, calls `web_search`, offers all hit URLs to `PageFetch`, and then calls `PageFetch.page_of(hits[0].url)` (`src/devops_cli/roadmap/ask_tools.py:145-181`). `PageFetch.page_of` returns `PageText` only for a page with text. It returns a `ToolReturn` for a non-https URL, a URL that the run did not offer or name, the per-run limit, a refused or failed fetch, and an empty page (`src/devops_cli/roadmap/page_fetch.py:107-142`). Each `page_of` call is counted in `devops_cli_roadmap_page_fetches_total` with its result and uses the per-run page fetch limit of 3 (`src/devops_cli/config/constants.py:4096`). `web_search` returns at most 5 hits by default (`DEFAULT_WEB_SEARCH_LIMIT`, `src/devops_cli/config/defaults.py:628`). The run counts the tool outcome from the returned `ToolReturn` (`src/devops_cli/roadmap/tool_metrics.py:309-316`).

## Goals / Non-Goals

**Goals:**

- Try hits in order until a page is read.
- Return the last attempt outcome only when no page is read.
- Keep the existing page fetch guard, limit, telemetry, storage and framing.

**Non-Goals:**

- Change the `RoadmapToolErrorsRise` alert or its threshold.
- Change `web_search` provider failover.
- Change `PageFetch` rules, the per-run page fetch limit or add retries to one URL.

## Decisions

### D1: Iterate hits in order and stop at the first page read

In `ResearchAsk.lookup`, after `self.pages.offer(hit.url for hit in hits)`, loop over `hits` in order and call `self.pages.page_of(hit.url)`. Return the first `PageText`. Keep the last non-`PageText` `ToolReturn` and return it after the loop when no hit gives a page. This covers a refused URL, a failed fetch, an empty page because `page_of` returns a `ToolReturn` for each (`src/devops_cli/roadmap/page_fetch.py:107-142`). The loop stops when the per-run page fetch limit is reached, and returns the outcome of the last attempt that made a request. `page_of` returns the limit refusal after `CONST_ROADMAP_PAGE_FETCH_MAX` (3) fetches, and `fetch_page` shares the count (`src/devops_cli/roadmap/page_fetch.py:117-120`). A search returns up to 5 hits, so hits 4 and 5 would add `limit` metrics, and the last attempt would be the limit refusal. The loop is also bounded by `len(hits)`, which `web_search` bounds to `DEFAULT_WEB_SEARCH_LIMIT` (5 by default, `src/devops_cli/config/defaults.py:628`).

Extract the loop into a small helper in `src/devops_cli/roadmap/ask_tools.py` so `lookup` stays under the Ruff complexity cap (`C901` 10, `CONTRIBUTING.md` Quality limits). The helper returns `PageText | ToolReturn`. No change to `PageFetch`.

When a page is read, the existing store and frame steps run unchanged (`src/devops_cli/roadmap/ask_tools.py:170-181`). When no page is read, no store call runs and the last outcome is returned as it is, so its metadata sets the tool outcome.

### D2: Leave the alert, tool counter and search failover unchanged

The alert `RoadmapToolErrorsRise` counts `outcome=~"error|refused"` from `devops_cli_roadmap_tool_calls_total` (`docs/CLUSTER.md:198,203`; `openspec/specs/roadmap-tool-errors/spec.md:67`). The tool counter reads the metadata of the returned `ToolReturn` (`src/devops_cli/roadmap/tool_metrics.py:309-316`). A lookup that reads a later hit returns `ok_answer` (`src/devops_cli/roadmap/ask_tools.py:174-181`), so the counter records `ok` and no error. A lookup with no page read returns the last attempt's answer, so it records one final outcome. `web_search` already continues after a failed or empty provider and raises `SearchFailed` only when none answered (`src/devops_cli/ai/web_search.py:343-370`), so it needs no change. The alert rule and threshold stay as they are.

### D3: Update the two roadmap documents that describe the top page

`docs/roadmap/alternatives.md:7` and `docs/roadmap/refine.md:77` say that `research_lookup` fetches the top page. Change each sentence to say that it tries the hits in order and fetches the first hit whose page is read, and returns the last attempt outcome when no page is read. `docs/CLUSTER.md` does not name `research_lookup` and needs no edit.

## Rejected alternatives

- **Change the `RoadmapToolErrorsRise` threshold or alert rule.** The rule compares the 24-hour error ratio with the 7-day ratio of the day before (`openspec/specs/roadmap-tool-errors/spec.md:67`), and the issue comment reports a 24-hour ratio of 26.5% against 27.4% in 7 days for `research_lookup` in row `alternatives`, below the 2x trigger. A threshold change hides the page-fetch failures and leaves the lookup returning an error when a later hit has a page.
- **Retry the same search provider or page URL.** `web_search` passes a failed or empty provider to the next provider at once with no retry and no wait (`docs/CLUSTER.md:56`; `src/devops_cli/ai/web_search.py:343-370`). A retry of one URL adds a wait and a second request for a page that may stay refused. The search already returned later hits, so trying them costs no new search.
- **Change `PageFetch.page_of` to try later URLs itself.** `page_of` is the boundary that checks one URL against the offered set, the https rule, the egress check and the per-run limit (`src/devops_cli/roadmap/page_fetch.py:107-142`). It has one URL and no search result list. The ordered list of hits lives in `ResearchAsk.lookup` (`src/devops_cli/roadmap/ask_tools.py:165-168`), so the loop belongs there and keeps the guard unchanged.
- **Return the first page failure without trying later hits.** That is the current behavior (`src/devops_cli/roadmap/ask_tools.py:166-168`). It turns a readable later hit into a tool error and keeps the `research_lookup` error count high when a first page is refused or fails.

## Risks / Trade-offs

- A lookup that fails on early hits uses one page fetch count for each attempt (`src/devops_cli/roadmap/page_fetch.py:120`), within the existing per-run limit of 3 (`src/devops_cli/config/constants.py:4096`). After the limit, the loop stops and does not call `page_of` for the later hits, so a lookup uses no more than the remaining page fetch budget and the returned outcome is not a limit refusal. This is the intended cost of finding a readable page.
- A later hit can answer with different text than the first hit. The answer frames the source URL and fetch date of the page that was read (`src/devops_cli/roadmap/ask_tools.py:174-181`), so the model and the comment cite the actual source.
- The issue comment's live alert and eval numbers are not re-measured in this checkout. The post-merge check reads the tool call series after the release.

## Open Questions

None.
