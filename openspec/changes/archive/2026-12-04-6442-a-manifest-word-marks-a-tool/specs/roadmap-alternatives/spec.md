## MODIFIED Requirements

### Requirement: A tool in use gives in-use with no proposal
When no ADR gave `rejected`, the job SHALL give `in-use` to a check whose reply gives `covers` or `partly` for a tool that the inventory holds: the SBOM holds its repository or package, the deployed files hold a structured reference to it, or the SBOM holds a package that deps.dev links to its GitHub project as the source. The job SHALL ask deps.dev only when the SBOM holds a package. The block of the check SHALL say that the repository already uses the tool.

#### Scenario: A package of the SBOM
- **WHEN** the SBOM holds `pkg:pypi/mcp@2.3.0` and the reply gives `covers` for `https://pypi.org/project/MCP`
- **THEN** the check has the verdict `in-use`, its block says "The repository already uses this tool.", and its comment does not

#### Scenario: An action with a path
- **WHEN** the SBOM holds `pkg:githubactions/github/codeql-action/init` and the reply gives `covers` for `https://github.com/github/codeql-action`
- **THEN** the check has the verdict `in-use`

#### Scenario: A deployed service
- **WHEN** a file under `k8s` of the clone says `image: ghcr.io/berriai/LiteLLM:main`, a file under `docs` names Velero, and a file under `tf` says `trivyscan`
- **THEN** a reply for `https://github.com/BerriAI/litellm` gives `in-use`, and replies for `velero-io/velero` and `aquasecurity/trivy` keep `covers`

#### Scenario: A package that deps.dev links
- **WHEN** the SBOM holds `pkg:pypi/mcp@2.3.0`, deps.dev links the PyPI package `mcp` to `github.com/modelcontextprotocol/python-sdk`, and the reply gives `covers` for that repository
- **THEN** the check has the verdict `in-use` after one deps.dev read

#### Scenario: An empty SBOM
- **WHEN** the SBOM holds no package and the reply gives `covers` for a tool that the deployed files do not name
- **THEN** the check keeps `covers` and sends no deps.dev request

#### Scenario: The census
- **WHEN** a test replays the 97 `covers` and `partly` checks of the census of 2026-11-11 over the SBOM, the `deps.dev` links, and the structured deployed reference lines recorded at `3a671b50b`
- **THEN** at least 40 of the 40 target tools give `in-use`

## ADDED Requirements

### Requirement: A structured reference of the deployed files marks a tool in use
The inventory SHALL mark a tool in use from the deployed files only when they hold its full `owner/name` in any case, a package install line that names it, or an exact entry of the tool list of the deployed source modules. A manifest key and a common word SHALL mark no tool.

#### Scenario: A manifest key names no tool
- **WHEN** `Inventory.uses` reads deployed text whose only mention of the two names is the manifest keys `resources.limits` and `resources.requests`
- **THEN** it gives `False` for `https://pypi.org/project/limits` with project `github.com/alisaifee/limits` and for `https://pypi.org/project/requests` with project `github.com/psf/requests`

#### Scenario: A common word names no tool
- **WHEN** `Inventory.uses` reads deployed text whose only mention of the tool name is the word `github`
- **THEN** it gives `False` for `https://github.com/semantic-release/github`

#### Scenario: An image reference names a tool
- **WHEN** `Inventory.uses` reads the deployed text `image: ghcr.io/berriai/LiteLLM:main`
- **THEN** it gives `True` for `https://pypi.org/project/litellm` with project `github.com/BerriAI/litellm`

#### Scenario: A chart reference names a tool
- **WHEN** `Inventory.uses` reads the deployed text `chart: oci://ghcr.io/berriai/litellm`
- **THEN** it gives `True` for `https://pypi.org/project/litellm` with project `github.com/BerriAI/litellm`

#### Scenario: A full owner/name reference names a tool
- **WHEN** `Inventory.uses` reads the deployed text `uses: semantic-release/github@v6`
- **THEN** it gives `True` for `https://github.com/semantic-release/github`

#### Scenario: A package install line names a tool
- **WHEN** `Inventory.uses` reads the deployed text `RUN apt-get install -y --no-install-recommends jq`
- **THEN** it gives `True` for `https://github.com/jqlang/jq`

#### Scenario: An exact tool-list entry names a tool
- **WHEN** `Inventory.uses` reads the tool list of the deployed source modules, which holds `BIN_OPA: str = "opa"`
- **THEN** it gives `True` for `https://github.com/open-policy-agent/opa`
