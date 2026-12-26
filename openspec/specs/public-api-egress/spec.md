# public-api-egress Specification

## Purpose
Ensures that the clients of fixed public APIs (OSV, GitHub advisories, CISA KEV, Shodan InternetDB, Cloudflare Radar and the Cloudflare API) dial only public addresses, and check each address at the connect. It records the approved egress of the research agent to api.github.com and www.cisa.gov.

## Requirements

### Requirement: Public API clients dial only public addresses
The OSV client, the GitHub advisories client, the CISA KEV client, the Shodan InternetDB client, the Cloudflare Radar client and the Cloudflare API client SHALL dial only public addresses, whatever `ai.allow_private_network` says. With the setting `egress.proxy_url`, the only address that they dial is that of the proxy. A client SHALL NOT dial a loopback, private or link-local answer for its API host.

#### Scenario: A non-public answer without the flag
- **WHEN** `ai.allow_private_network` is false, and the API host (`api.osv.dev`, `api.github.com`, `www.cisa.gov`, `internetdb.shodan.io` or `api.cloudflare.com`) answers `127.0.0.1` and then a private address
- **THEN** the client dials neither address

#### Scenario: A non-public answer with the flag
- **WHEN** `ai.allow_private_network` is true, and the API host answers `127.0.0.1` and then a private address
- **THEN** the client dials neither address

### Requirement: Public API clients dial the address that they checked
Each client of the requirement "Public API clients dial only public addresses" SHALL resolve its API host one time, at the connect, and SHALL give the socket the address that it checked, never the host name. With the setting `egress.proxy_url`, this holds for the host of the proxy, and the client looks up no address for its API host.

#### Scenario: A request to the API host
- **WHEN** one of these clients sends a request to its API host
- **THEN** the socket gets no host name

### Requirement: The cloudflare commands report a refused address
Each `devops cloudflare` command SHALL report a refused address of the Cloudflare API host with the message of `SSRFBlockedError`, and SHALL exit with its exit code, 2, with no traceback.

#### Scenario: A private answer for the Cloudflare API host
- **WHEN** `api.cloudflare.com` answers a private address, and the user runs a command of the `cloudflare`, `dns`, `tunnel` or `access` group
- **THEN** the command prints the refusal, exits with code 2 and sends no request to the address

### Requirement: The OSV client refuses an answer it cannot trust to be complete
The OSV client SHALL read each answer as a stream, and SHALL treat an answer over `DEFAULT_OSV_MAX_RESPONSE_BYTES` as a failed lookup. It SHALL follow no redirect: a redirect is a failed lookup, and the client SHALL send no request to its target, whatever the target is. A batch answer that names a next page SHALL be a failed lookup for its query.

#### Scenario: An answer over the byte cap
- **WHEN** `api.osv.dev` answers a batch query, a query or a record read with a body of more than `DEFAULT_OSV_MAX_RESPONSE_BYTES` bytes
- **THEN** the lookup is failed, with a reason that names the cap

#### Scenario: A redirect
- **WHEN** `api.osv.dev` answers the batch query with a redirect to another host, to a private address or to a cloud metadata address
- **THEN** the lookup is failed with the reason `OSV returned status 302`, and no request goes to the target

#### Scenario: A batch answer with a next page
- **WHEN** a result of the batch answer holds a `next_page_token`
- **THEN** the lookup of that query is failed

### Requirement: The OSV client sends batches the API takes
The OSV client SHALL send at most `DEFAULT_OSV_BATCH_MAX_QUERIES` queries in one batch request. A chunk whose request fails SHALL fail its own queries only.

#### Scenario: More queries than one batch takes
- **WHEN** the client is asked about 1001 packages
- **THEN** it sends two batch requests, with 1000 and 1 queries

### Requirement: The OSV client reads one record
The OSV client SHALL read one record with `GET /v1/vulns/{id}` and SHALL give the severity, the affected ranges and the fixed versions that the record names for the asked package. It SHALL read the ranges of the types `ECOSYSTEM` and `SEMVER` only.

#### Scenario: A record with a commit range
- **WHEN** a record holds a `GIT` range with a commit hash and an `ECOSYSTEM` range with the fix `5.4` for the package
- **THEN** the record the client returns has the fixed version `5.4` and no commit hash

### Requirement: The public API clients name themselves without contact data
The OSV client, the GitHub advisories client, the CISA KEV client, the Shodan InternetDB client and the Cloudflare Radar client SHALL send the User-Agent `devops-cli/<version>`. No e-mail address and no other contact data SHALL be in a header.

#### Scenario: The name of a client
- **WHEN** one of the five clients is built
- **THEN** its User-Agent is `devops-cli/<version>`

### Requirement: The research agent may send requests to api.github.com and www.cisa.gov
The owner approved, on 2026-11-07, the egress of the research agent to `api.github.com` (the advisories API, for `GET /advisories` and `GET /repos/{owner}/{repo}/security-advisories`) and to `www.cisa.gov` (the Known Exploited Vulnerabilities list). The approval has the public egress level and a byte cap on each reply. `devops research advisories` SHALL send a request to these two hosts and to no other host that this approval names, and its clients SHALL send no contact data in any header.

#### Scenario: The hosts of a run
- **WHEN** `devops research advisories` runs on a repository with a GitHub Action, a mapped chart and a finding with a CVE, and no Python or Node package
- **THEN** the requests go to `api.github.com` and `www.cisa.gov` only

### Requirement: The tags read of a pinned Action goes to api.github.com only
`devops research advisories` SHALL send the tags read of a pinned Action, `GET /repos/{owner}/{repo}/tags` (#4012), to `api.github.com` only, through the GitHub advisories client, at the public egress level and with the byte cap of that client. The approval of 2026-11-07 names the advisories API and not this path.

#### Scenario: The tags read of a commit pin
- **WHEN** `devops research advisories` resolves the pin `actions/checkout@<commit> # v4`
- **THEN** the tags read goes to `https://api.github.com/repos/actions/checkout/tags` and to no other host

### Requirement: The GitHub advisories client and the KEV client refuse an answer they cannot trust
The GitHub advisories client SHALL read each reply as a stream, and SHALL treat a reply over `DEFAULT_GITHUB_ADVISORIES_MAX_RESPONSE_BYTES` as a failed read. The KEV client SHALL do the same for `DEFAULT_KEV_MAX_RESPONSE_BYTES`. Neither client SHALL follow a redirect: a redirect is a failed read, and the client SHALL send no request to its target, whatever the target is. A read that fails SHALL NOT be a clean package.

#### Scenario: A reply over the byte cap
- **WHEN** `api.github.com` or `www.cisa.gov` answers with a body of more than the cap of the client
- **THEN** the read is failed, with a reason that names the cap

#### Scenario: A redirect
- **WHEN** one of the two hosts answers with a redirect to another host, to a private address or to a cloud metadata address
- **THEN** the read is failed with the reason `GitHub returned status 302` or `CISA KEV returned status 302`, and no request goes to the target

### Requirement: The GitHub advisories client reads pages only on api.github.com
The GitHub advisories client SHALL read the next page of a list only when its URL is on `api.github.com`, and SHALL read at most `DEFAULT_GITHUB_ADVISORIES_MAX_PAGES` pages.

#### Scenario: A next page on another host
- **WHEN** the `Link` header of a list names a next page on a host other than `api.github.com`
- **THEN** the read is failed and no request goes to that host

#### Scenario: More pages than the client reads
- **WHEN** a list names a next page after `DEFAULT_GITHUB_ADVISORIES_MAX_PAGES` pages
- **THEN** the read is failed

### Requirement: The GitHub token goes to api.github.com only
The GitHub advisories client SHALL send an `Authorization` header when it holds a token, and only to `api.github.com`. The KEV client SHALL send no token. The command SHALL run with no token, at the lower rate limit of GitHub.

#### Scenario: A run with a token
- **WHEN** the command runs with a GitHub token
- **THEN** each request to `api.github.com` carries the token and no request to `www.cisa.gov` does

#### Scenario: A run with no token
- **WHEN** the process has no GitHub token
- **THEN** the command runs and no request carries an `Authorization` header

### Requirement: A public client goes through the proxy of egress.proxy_url
With the setting `egress.proxy_url`, a client at the public level SHALL dial only that proxy, and SHALL give it the host name with `CONNECT`. Before the dial, it SHALL refuse a cloud metadata name and an address literal that the public level refuses. A client at another level SHALL ignore the setting. Each client SHALL ignore `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY`.

#### Scenario: A public client with the setting
- **WHEN** `egress.proxy_url` is `http://proxy.example.com:3128` and a public client asks for `https://api.osv.dev`
- **THEN** its only connection goes to port 3128 of the proxy, and it looks up no address for `api.osv.dev`

#### Scenario: A refused destination
- **WHEN** a public client with the setting asks for a loopback, private or metadata address, or for `metadata.google.internal`
- **THEN** it raises `SSRFBlockedError` and opens no connection

#### Scenario: A client of a configured service
- **WHEN** `egress.proxy_url` is set and a client at the private level sends a request
- **THEN** it dials its own host and not the proxy
