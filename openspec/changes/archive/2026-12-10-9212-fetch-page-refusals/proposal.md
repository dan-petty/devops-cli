# Proposal: fetch_page refusals carry their class and their source

## Why
Issue #9212. `fetch_page` refused 92.2 of 329.1 refine calls and 81.3 of 634.4 alternatives calls in the 7 days to 2026-12-09, and the tool metrics labeled each refusal `exit_nonzero`, because the text of the answer matched no token of `classify_tool_answer_error`. The counter recorded no source of a refused URL. The tool refused URLs that a trusted tool of the same run had given: `github_repository` and `deps_dev_package` add their URL only to `allowed_urls`, `research_lookup` returns the `source_url` of a fresh record, and `research_grep` returns stored URLs, and none of them offers the URL to `PageFetch`.

## What Changes
- `PageFetch` answers a refused URL and the limit with `refused_answer`: the metadata holds the outcome `error` and the error class `refused`, so `_error_class_of` reads the class from the answer and not from the text. The alert `RoadmapToolErrorsRise` counts `outcome=~"error|refused"`, so it does not change.
- `devops_cli_roadmap_page_fetches_total` has the label `source` on a refused call: `comment` for a URL that a trusted comment of the item names (`PageFetch.comment_urls`, set from `trusted_replies` in refine and in the alternatives check), else `other`. A comment URL stays refused.
- The URLs of `github_repository` and `deps_dev_package` (`AlternativesTools._learn`), of a fresh `research_lookup` record and of each page of a `research_grep` answer go to `PageFetch.offer`.
- The message `page_fetch_not_named` tells the model to run `search_web` first.
- The spec `roadmap-page-fetch`, `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `docs/roadmap/refine.md` and `docs/roadmap/alternatives.md` state the new rule.

## Capabilities
- Modified: `roadmap-page-fetch`.

## Impact
The tool metrics show the refusals as `refused`, so the error classes of `fetch_page` are true. A model that asks for the repository page after `github_repository` gets the page and not a refusal. 7 days after the release, `sum by (toolset, source) (increase(devops_cli_roadmap_page_fetches_total{result="refused"}[7d]))` gives the share of comment URLs, and a later change can decide on them. `sum(increase(devops_cli_roadmap_tool_calls_total{tool="fetch_page",error_class="exit_nonzero"}[7d]))` should not pass the count of `result="error"` fetches.

## Feasibility
- `classify_tool_answer_error` matches only `only https` and `not on a public web host` as `refused`, and the texts `page_fetch_not_named` and `page_fetch_limit` match nothing, so they fall through to `exit_nonzero` (`src/devops_cli/roadmap/agent_run.py`).
- `mcp.py` already gives a timeout the error class in the metadata, and `_error_class_of` reads `error_class` from a mapping, so the answer needs no new reader.
- `_learn` added the repository and package URLs to `allowed_urls` only, and `ResearchAsk.lookup` and `grep` never called `offer` for a stored URL.

## Existing Tool Considered
pydantic-ai `ToolReturn.metadata` carries the error class, and `_error_class_of` already reads it. The OpenTelemetry counter takes the new label. No library covers the URL allow list of the run, and `PageFetch.offer` already does it.
