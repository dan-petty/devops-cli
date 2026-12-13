# Proposal: #9728

## Why

#9728: `devops k8s searxng-check` passed while the `general` category of SearXNG had no web engine. Upstream SearXNG marks `startpage` `inactive: true` (searxng/searxng#6669), and the settings of dan-petty/homelab kept no other `general` web engine, so the web search of Open WebUI gave 0 results (dan-petty/homelab#1414). The row `json-general` (query `python`) still counted 1 hit: the article of `wikipedia`. An article of a title that matches the query does not prove that web search works. `docs/CLUSTER.md` and the comment of `OFF_ENGINES` also name `startpage` as the kept `general` engine, and dan-petty/homelab#1414 replaces it with `duckduckgo` and `yahoo`.

## What Changes

- The row `json-general` fails when it has no hit of an engine outside `ARTICLE_ENGINES` (`wikipedia`, `wikidata`). The problem text names both engines and the cause. The rows `json-it` and `json-science` keep the rule of one hit.
- `reply_problems` takes `need_web_hit`, and `SearchSpec` takes the judge `web` for the row of `general`.
- `docs/CLUSTER.md` (SearXNG, "The engines" and "The check") and the comment of `OFF_ENGINES` name `duckduckgo` and `yahoo` as the `general` web engines, with the evidence of 2026-12-13.
- The spec `k8s-searxng-check` gets the web rule, and its scenario of the kept `general` engine names `duckduckgo`.
- The spec `searxng-service` names the engine set of dan-petty/homelab#1414.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-searxng-check`: the requirement "Kept categories" adds the web rule of the row `json-general`, and the requirement "Engines that stay off" names `duckduckgo` in its scenario of the kept `general` engine.
- `searxng-service`: the requirement "The settings keep only keyless engines" names the seven kept engines of dan-petty/homelab#1414, with `duckduckgo` and `yahoo` for `general`.

## Impact

- `src/devops_cli/k8s/searxng_check.py`, `tests/k8s/test_searxng_check.py`, `tests/commands/k8s/test_k8s_searxng_check.py`, `docs/CLUSTER.md`.
- The live check on the cluster passes with the settings of dan-petty/homelab#1414, which keep `duckduckgo` and `yahoo`.
- No new request: the check still sends six queries.

## Feasibility

- On 2026-12-13, `devops k8s searxng-check` (0.341.0) printed `✓ All 6 search rows of SearXNG passed` with `json-general 200 1 ok`, while `GET /config` of the live Service listed no `general` engine other than `wikipedia`.
- The same query from the Open WebUI pod (`q=python&categories=general`) returned 1 hit: engine `wikipedia`, URL `https://en.wikipedia.org/wiki/Python`.
- The `results` entries of a SearXNG JSON reply carry the field `engine` (the existing rule of `OFF_ENGINES` reads it).

## Existing Tool Considered

The check is the existing command `devops k8s searxng-check`, and SearXNG gives the engine of each hit in its JSON reply. The change adds one rule to the judge of that command and builds no new tool: about 20 thousand tokens and 30 minutes to build, and no new code to keep beyond one branch of `reply_problems`. It deletes no internal code.
