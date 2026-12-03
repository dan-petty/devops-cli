## MODIFIED Requirements

### Requirement: The tool facts come from the shared cache
A second read of the same deps.dev package or the same deps.dev project within the TTL SHALL come from the shared or the in-process tier and SHALL send no request to deps.dev. A failed source read SHALL keep nothing.

#### Scenario: PyPI fact reuse across processes
- **WHEN** two `deps_dev_package` reads for the pairs PYPI and Scanner and PYPI and scanner run with an empty in-process tier between them on one `valkey_server` fake
- **THEN** the `web` fake receives two requests to deps.dev (one package request and one version request), and both calls return the same facts

#### Scenario: deps.dev fact reuse
- **WHEN** two inventory reads link the packages of the project github.com/example/tool with an empty in-process tier between them
- **THEN** the `web` fake receives one request to deps.dev

#### Scenario: A failed PyPI read
- **WHEN** the deps.dev read answers 503 for the pair PYPI and httpx, and then 200
- **THEN** the first call answers the failure as text, and the second call sends the package and version requests to deps.dev and returns the facts
