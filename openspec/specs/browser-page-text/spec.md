# browser-page-text Specification

## Purpose

The text of a web page, which devops-cli reads through a Playwright browser server for `devops ai fetch-page` and for the roadmap jobs.

## Requirements

### Requirement: A fetch loads the page in a browser of the server
`fetch_page_text` SHALL connect to the server that `browser.url` names, load the page in a fresh context of a browser of its own, and return the inner text of the body with the URL that the caller asked for and the time of the fetch. It SHALL close the browser after the load, also after a failure. It MUST vet the address of the server at the private egress level before it connects, and MUST dial the address that passed.

#### Scenario: A page that loads
- **WHEN** the browser loads the page with HTTP 200
- **THEN** the result holds the text of the body and the asked URL, and one browser is connected and closed

#### Scenario: A server name that gives a metadata address
- **WHEN** the name in `browser.url` resolves to a cloud metadata address
- **THEN** the fetch raises the SSRF refusal and starts no browser driver

### Requirement: A page URL and a final URL are checked
The client SHALL refuse, before it connects, a page URL that is not http or https or whose host is not a public web host. It MUST refuse the text of a page whose final URL fails the same check.

#### Scenario: A private page URL
- **WHEN** the page URL names a loopback host
- **THEN** the fetch raises the refusal and starts no browser driver

#### Scenario: A page that ends on loopback
- **WHEN** the page sends the browser to a loopback address
- **THEN** the fetch fails, and neither the result nor the error holds the text of that address

### Requirement: The text is cut at a cap
The client SHALL cut the text in the browser at the character cap, and SHALL say with `truncated` that it was cut.

#### Scenario: A long page
- **WHEN** the text of the page is longer than the cap
- **THEN** the result holds the first characters up to the cap and `truncated` is true

### Requirement: A failed fetch tells why without the URL
The client MUST fail a fetch when the server gives no browser, the load fails or times out, or the page answers with an HTTP status of 400 or more. The error and the log line SHALL name the status or the reason, and MUST NOT hold the page URL.

#### Scenario: A server of another release
- **WHEN** the server answers the connect with HTTP 428
- **THEN** the reason says that the client and the server have different Playwright releases

#### Scenario: An error page
- **WHEN** the page answers with HTTP 404
- **THEN** the fetch raises with status 404 and gives no text

### Requirement: Each fetch counts by its result
Each fetch that reaches the client of the server SHALL add 1 to `devops_cli_page_text_fetches_total` with `result` `ok`, the HTTP error status of the page, or `error`. A refused page URL SHALL add nothing.

#### Scenario: A timeout
- **WHEN** the load of the page times out
- **THEN** the counter has one point with the result `error`

### Requirement: A missing setting is named
The client SHALL raise a configuration error that names `browser.url` when the setting is not set, and the settings SHALL refuse a value that is not a `ws` URL with a host.

#### Scenario: No server address
- **WHEN** `browser.url` is not set
- **THEN** the error names `browser.url` and no browser driver starts
