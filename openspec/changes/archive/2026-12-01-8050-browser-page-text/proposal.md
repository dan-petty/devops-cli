# Proposal: #8050 read page text through the Playwright browser server

## Why
The page text of `devops ai fetch-page` and of the `fetch_page` tool came from the Crawl4AI service (#8050). Crawl4AI has 36 advisories, all from 2026, and a large image. The owner decided on 2026-12-01 to replace it with a Playwright browser server, to read the text with `inner_text` and no extraction library, and to give the server no secret path (dan-petty/infra#309).

## What Changes
- `ai/page_browser.py` (new) connects to the server, and `ai/page_text.py` checks the page URL and the final URL and returns the text of the body.
- The setting `browser.url` replaces `crawl4ai.url`. The credential `crawl4ai.api_token` and its key in Secret `devops/devops-cli` go. **BREAKING**.
- `devops k8s browser-check` replaces `devops k8s crawl4ai-check`. **BREAKING**.
- The metric `devops_cli_page_text_fetches_total` and the rule group `browser` replace those of Crawl4AI.
- `roadmap-service` gets the label `browser-client` and egress to the server on TCP 3000.
- ADR 0045 amends the fetch choice of ADR 0028.
- `playwright` is a new dependency, and Renovate does not merge its minor releases by itself.

## Capabilities
### New Capabilities
- `browser-page-text`, `browser-alerts`, `k8s-browser-check`.

### Removed Capabilities
- `crawl4ai-page-text`, `crawl4ai-alerts`, `crawl4ai-api-token`, `crawl4ai-service`, `k8s-crawl4ai-check`.

### Modified Capabilities
- `ai-fetch-page`, `roadmap-page-fetch`, `roadmap-ask-tools`, `config-commands`, `cluster-secrets-loader`.

## Impact
- Merge only after the cluster runs the server (dan-petty/homelab#749): the release of this change starts to use it.
- The Python package `playwright` holds a Node runtime, so each image and the dev environment grow by about 170 MB.
- The homelab declaration of Secret `research/crawl4ai` still reads its keyring entry until the removal of the workload.
- The change fits one pull request.

## Feasibility
Confirmed on 2026-12-01:
- A comparison on 9 public pages: `inner_text` kept each expected string on 8, Crawl4AI on 7 and Trafilatura `extract` on 6.
- With the pinned image `playwright:v1.65.1-noble`: the script of a public page, over `http` and `https`, cannot open a WebSocket to the server on loopback, a page on loopback can, and a server answers another release with `428 Precondition Required`.
- `playwright` 1.65.1 is a wheel for the Python of the project.

## Existing Tool Considered
Playwright (Apache-2.0, https://github.com/microsoft/playwright) is the server and the client. Trafilatura (Apache-2.0) was rejected after the comparison. The change deletes the Crawl4AI client, its credential, `devops k8s crawl4ai-check` and its tests.
