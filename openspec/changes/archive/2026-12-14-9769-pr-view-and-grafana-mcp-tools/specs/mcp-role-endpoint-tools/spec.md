## ADDED Requirements

### Requirement: The planning role gives one pull request and a Grafana search
The planning role server SHALL give the read-only tools `pr_view` and `grafana_search`. `pr_view` SHALL run `devops pr view <number> --repo <owner/name>`, which shows the title, the state and the body of one pull request. `grafana_search` SHALL run `devops grafana search`, which searches the Grafana dashboards and folders by name.

#### Scenario: A planning call of pr_view
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_roles.py -k chat_read` calls `pr_view` on the planning role with `number` 7 and `repo` `octo/example`, and the fake dispatcher answers with a title and a body.
- **THEN** The reply holds the answer, and the command is `pr view 7 --repo octo/example`.

#### Scenario: A planning call of grafana_search
- **WHEN** `uv run pytest -q tests/ai/mcp/test_mcp_roles.py -k chat_read` calls `grafana_search` on the planning role with `query` `api`.
- **THEN** The reply holds the answer, and the command is `grafana search --query api`.

## MODIFIED Requirements

### Requirement: The planning tool list costs a third less than the stdio form of its tools
The descriptions and the compact input schemas of the planning role server SHALL cost at most two thirds of the characters of the stdio form of the tools that `/planning/mcp` served before #9767: the tools of the planning table and the 5 tools that the pod cannot serve.

#### Scenario: The cost of the planning list
- **WHEN** A test measures the listed planning tools and the stdio form of those 32 tools.
- **THEN** Three times the first cost is at most two times the second cost.
