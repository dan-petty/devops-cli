## ADDED Requirements

### Requirement: Agent env sets the package index URL
The agent phase SHALL set the index URL of each configured package format in the environment of the agent subprocess from `roadmap.implement.python_index_url` uniformly across every repository, without adding repository-specific steps.

#### Scenario: The setting fills the agent env for every repository
- **WHEN** `environment(checkout, home)` runs for two different repository checkouts with `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` set to a proxy URL
- **THEN** both returned environments hold `UV_INDEX_URL` equal to that proxy URL

#### Scenario: Invalid scheme is refused
- **WHEN** `RoadmapImplementConfig` receives a `python_index_url` using a non-HTTP scheme
- **THEN** configuration validation raises `ValueError`
