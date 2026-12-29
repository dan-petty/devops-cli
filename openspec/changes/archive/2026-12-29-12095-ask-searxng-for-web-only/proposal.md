# Proposal

## Why

The web search of the jobs research, alternatives and refine returns pages that have nothing to do with the query (#12095). `web_search` asks SearXNG for the categories `general,it,science`. SearXNG shows the hits of `it` and `science` before the web hits, and the jobs use only the first 5 hits. These hits also hide a refusal of the web engine, so the search does not ask the next provider.

## What Changes

- The provider asks SearXNG only for the category `general`. The constant `DEFAULT_SEARXNG_CATEGORY` replaces `DEFAULT_SEARXNG_CATEGORIES`.
- `devops k8s searxng-check` sends four search rows and not six: the rows `json-it` and `json-science` go away with their categories, and so does the verdict `reply`, which only they used.
- `docs/CLUSTER.md` names the four engines that the live settings keep since dan-petty/homelab#2570.

A caller of the search and of the check sees the difference, so the change carries a spec delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-search`: the request names the category `general`.
- `k8s-searxng-check`: the check sends four rows, and only the `general` row needs a hit.

## Impact

- `src/devops_cli/config/defaults.py`, `src/devops_cli/ai/web_search.py`, `src/devops_cli/k8s/searxng_check.py`, `src/devops_cli/commands/k8s/searxng_check.py`, and their tests.
- `docs/CLUSTER.md`.
- The next providers, DuckDuckGo direct and Firecrawl, get more searches, because a refusal of the web engine now gives an empty reply. No provider or setting changes.

## Feasibility

**Premise verdict:** holds. Read on 2026-12-29 from the live SearXNG:

- With `general,it,science`, the first 5 hits of 3 of 4 real queries are arXiv papers on other subjects. Before dan-petty/homelab#2570 all 20 hits of the 4 queries were MDN or Docker Hub pages.
- With `general`, all 15 hits of the same 3 queries are on the subject.
- `SearxngProvider.search` already raises for a reply with no result and an unresponsive engine, so the chain asks the next provider. A test holds this.

## Existing Tool Considered

SearXNG selects the engines with its parameter `categories`, so the change is one value and builds nothing. It deletes the rows and the verdict of the check for the two categories.
