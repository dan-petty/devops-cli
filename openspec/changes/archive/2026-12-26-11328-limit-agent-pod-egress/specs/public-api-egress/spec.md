## MODIFIED Requirements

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

## ADDED Requirements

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
