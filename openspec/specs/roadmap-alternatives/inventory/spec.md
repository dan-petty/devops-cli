# roadmap-alternatives/inventory Specification

## Purpose
The tools in use: the SBOM, the structured references of the deployed files, deps.dev, and the standard library of a used language.

## Requirements

### Requirement: The check reads the tools in use
Once for a run that checks an item of no skip class, the check SHALL read the SPDX SBOM that the dependency graph of the repository exports, with one request. When the run has a clone, the check SHALL also read the files under `roadmap.alternatives.inventory_paths` of the clone. A dependency graph that is off SHALL give an empty SBOM and no error.

#### Scenario: A run of skip-class items
- **WHEN** every selected item is a skip class
- **THEN** the run reads no SBOM

#### Scenario: Two items
- **WHEN** the run checks two items of no skip class
- **THEN** it reads the SBOM once

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** its output lists the `gh` command of the SBOM read and the URL of the deps.dev read, each with its condition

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

### Requirement: A failed read of deps.dev skips the item
If the read of deps.dev for the tool of a reply fails, the job SHALL skip the item with a named reason, record the failure in its job record and write no check for it.

#### Scenario: deps.dev answers 502
- **WHEN** the SBOM holds a package, the tool of the reply is in no source, and deps.dev answers 502
- **THEN** the run writes no check for the item and records `alternatives.failed_error` `HTTPStatusError`

### Requirement: Genuine path rejection precedes inventory while own repository gives in-use
The verdict check SHALL return `in-use` for the item's own repository first, SHALL confirm precise ADR rejections before testing the inventory, and SHALL then test the inventory.

#### Scenario: Own repository is in-use even when an ADR is cited
- **WHEN** `validate_reply` checks an item in `<owner>/devops-cli` with ADR 0014 cited for `https://github.com/<owner>/devops-cli`
- **THEN** the verdict is `in-use`

#### Scenario: Genuine ADR 0061 rejection stays ahead of inventory
- **WHEN** `validate_reply` checks an item with ADR 0061 cited for `bubblewrap` and an inventory containing `bubblewrap`
- **THEN** the verdict is `rejected`

### Requirement: Standard library of a used language counts as in-use

`Inventory.uses` MUST return `True` when a tool's upstream project is the standard library of a language signaled either by a package PURL type in the repository SBOM or by a deployed file suffix under `config.inventory_paths`, without calling `deps.dev`. Third-party packages in that ecosystem MUST NOT match through this rule, and a repository with no matching package PURL or deployed suffix MUST NOT mark the standard library as in use.

#### Scenario: Standard library of a used language gets in-use
- **WHEN** the repository SBOM holds `pkg:pypi/httpx` and the model proposes `https://github.com/python/cpython` (`covers` or `partly`)
- **THEN** `Inventory.uses` returns `True` without calling `deps.dev` and the verdict becomes `in-use`

#### Scenario: Standard library gets in-use from a deployed suffix with empty SBOM
- **WHEN** the repository SBOM is empty, a deployed path holds a `.py` file, and the model proposes `https://github.com/python/cpython`
- **THEN** `Inventory.uses` returns `True` without calling `deps.dev` and the verdict becomes `in-use`

#### Scenario: Third-party tool keeps covers
- **WHEN** the repository SBOM holds only `pkg:pypi/httpx` and the model proposes `https://github.com/sqlalchemy/sqlalchemy` as `covers`
- **THEN** the standard library rule does not match and the verdict stays `covers`

#### Scenario: No standard-library rule without a language signal
- **WHEN** the repository SBOM is empty, no deployed path has a matching suffix, and the model proposes `https://github.com/python/cpython` as `covers`
- **THEN** `Inventory.uses` returns `False` and the verdict stays `covers`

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

### Requirement: Tool constants and install lines ignore non-program tokens
`_statement_tools` SHALL collect string constants only from `BIN_*` or `*_COMMAND` upper-case names alongside call arguments, and `_install_packages` SHALL join backslash-continued lines and cut package tokens at `<`, `>`, `=`, `!`, or `~` (#8427).

#### Scenario: Key constant excluded and versioned continued install parsed
- **WHEN** source holds `_COLLECTION_KEY = "collection"`, `BIN_OPA = "opa"`, `RUNNER_COMMAND = "ansible-runner"`, and `pip install requests>=2.0 \\\n    flask==3.0`
- **THEN** `_tool_entries` returns `opa` and `ansible-runner` without `collection`, and `_install_packages` returns `requests` and `flask`

### Requirement: Compact serialized inventory in phased alternatives state
`SerializedInventory.from_inventory` SHALL store extracted installed package names and deployed repository slugs rather than raw deployed file text so `state/state.json` stays under `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` when deployed paths exceed 1 MiB.

#### Scenario: Large deployed tree stays under state size limit
- **WHEN** `prepare_alternatives` runs on a clone whose `k8s/` directory exceeds 1 MiB alongside a deployed container image reference and an `apt-get install` line
- **THEN** `state/state.json` is smaller than `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` and `publish_alternatives` succeeds while still classifying the deployed tool as `in-use`
