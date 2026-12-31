## ADDED Requirements

### Requirement: A GitHub command loads no model client
A fresh interpreter that imports `devops_cli.commands.gh` or `devops_cli.commands.pr`, or that counts a request to GitHub, SHALL load neither `pydantic_ai` nor `fastmcp`, and SHALL NOT load `devops_cli.roadmap.implement.implement_pull`.

#### Scenario: The start of a GitHub command
- **WHEN** a fresh interpreter imports `devops_cli.commands.gh`
- **THEN** `pydantic_ai` and `fastmcp` are not in its modules

#### Scenario: The count of a request
- **WHEN** a fresh interpreter calls `count_request` of `devops_cli.github.rate_limiter`
- **THEN** `pydantic_ai` and `fastmcp` are not in its modules
