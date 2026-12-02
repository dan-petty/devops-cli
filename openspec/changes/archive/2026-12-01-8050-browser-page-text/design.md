# Design

## Decisions
- The seam of the browser is the Playwright driver factory (`install_browser_driver`), so the tests run the adapter itself against one fake, `tests/support/fakes/browser.py`.
- The client reads the text with `wait_for_function`: it is the one call that runs a script with a timeout, and the script cuts the text in the browser. The context sets `bypass_csp`, so the policy of a page cannot stop the script.
- The Playwright driver dials the server, so the client vets the address with `vet_addresses` at the private level and dials that address. The setting takes `ws` only: TLS to an address would fail.
- `browser-check` asks the running browser for the internal addresses. This tests the NetworkPolicy on the pod itself, so it needs no throwaway pod.

## Rejected alternatives
- An extraction library: Trafilatura `extract` kept each expected string on 6 of 9 pages against 8 for `inner_text`.
- An optional extra for `playwright`: `Dockerfile` builds the Service and the MCP server images from one environment with `--extra review`, so an extra adds install paths and saves only the runner image.
- A secret WebSocket path: `playwright-core/lib/coreBundle.js` answers `GET /json` with `wsEndpointPath`.
- `page.inner_text` with a cut in Python: a huge page would reach the memory of the Service pod.
