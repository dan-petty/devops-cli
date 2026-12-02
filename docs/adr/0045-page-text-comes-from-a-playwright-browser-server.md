---
status: accepted
date: 2026-12-01
decision-makers: [owner]
issue: 8050
amends: ["0028"]
body-hash: 49fc97bd24ec424757c8736e3bb1ce509018f9e107ed52c90f3beb3a3759431f
---

# Page text comes from a Playwright browser server

## Context and Problem Statement

ADR 0028 chose Crawl4AI to fetch a page and to extract its text. Crawl4AI had 36 advisories, all from 2026, and its image is large. The project needs the text of a page that a model chose, with each fact that a roadmap job quotes, from a service that is small to keep safe. Agent sessions also need a browser (#5356), so one server can serve both.

## Considered Options

- **A Playwright server and the `inner_text` of the body** (`docs/CLUSTER.md`, "Browser server"; `src/devops_cli/ai/page_text.py`): an open (Apache-2.0) browser server in the official image. It lacks a text filter, a login and an address filter of its own: chosen. It kept each expected string on 8 of 9 public pages.
- **Trafilatura on the HTML of the page** (its `README.md`): an open (Apache-2.0) article extractor. It kept each expected string on 6 of 9 pages, and lost a license and an install command: rejected, because the jobs quote such facts.
- **Trafilatura `html2txt` and markdownify** (their `README.md` files): each kept 8 of 9 pages. They add a dependency, and one gives the page as one line and the other a much longer text: rejected.
- **Crawl4AI** (ADR 0028): it kept 7 of 9 pages. It filters internal addresses inside the service, which the browser server does not: rejected, because of its advisories and its size.
- **A hosted reader service**: it sends each URL outside the cluster: rejected.
- **A secret WebSocket path as a login**: the server gives its path to each caller at `GET /json`: rejected.
- **An authenticating proxy before the server**: a login that holds. It adds an image, a credential for each client and a step of a person: rejected.

## Decision Outcome

Chosen option: "A Playwright server and the `inner_text` of the body", because it keeps the facts of a page with no extraction library, and it is one pinned image of a maintained project.

### 1. Fetch and extraction

A client connects to the server, loads the page in a fresh context and reads the text of its body. The index of ADR 0028 stores that text. The text holds no link URL. A job fetches only a URL that a search returned or that the item text names, so it needs no link of a page.

### 2. Access and egress

NetworkPolicy is the only control on who connects to the server, and the control on which addresses the browser dials. The browser runs with no sandbox of its own, in a restricted pod. The client refuses a page URL, and a final URL, that is not a public web page. Chromium alone stops the script of a public page from connecting to the server on loopback, so `devops k8s browser-check` probes this after each update of the release.

## Limits

- The filter of internal addresses inside Crawl4AI has no successor: the NetworkPolicy of the browser pod is the one layer on the cluster.
- The client and the server need the same major and minor release of Playwright.
- The comparison of the extraction methods covers 9 pages.

## More Information

Issues #8050 and #5356, and `dan-petty/infra#301` and `dan-petty/infra#309`.
