# devops-cli

[![CI Validation](https://github.com/dan-petty/devops-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/dan-petty/devops-cli/actions/workflows/ci.yml)
[![Python 3.15+](https://img.shields.io/badge/python-3.15%2B-blue.svg)](https://www.python.org/downloads/)
[![Type Checked: Mypy Strict](https://img.shields.io/badge/mypy-strict-blue.svg)](https://mypy-lang.org/)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![FastMCP](https://img.shields.io/badge/FastMCP-Enabled-purple.svg)](docs/MCP_TOOLS.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/dan-petty/devops-cli/blob/main/LICENSE)
[![DevContainer Native](https://img.shields.io/badge/DevContainer-Native-green.svg)](https://github.com/dan-petty/devops-cli/blob/main/.devcontainer/devcontainer.json)

SREs and DevOps engineers work across Git, Kubernetes, Argo CD, Grafana and Prometheus, each with its own commands and credentials. `devops-cli` puts these workflows behind one [`devops` command](docs/CLI_REFERENCE.md), for engineers at a terminal and for [AI agents](docs/MCP_TOOLS.md). In its code review, static scanners find the defects and AI models explain them. Credentials stay in the [OS keyring](SECURITY.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/parts-dark.png">
  <img src="docs/assets/parts-light.png" width="1200" height="630" alt="The devops command and the MCP server for AI agents reach the same command delegator, which calls the five parts that do the work">
</picture>

_Figure 1. The parts of `devops-cli`. A line goes from the caller to the part that it calls._

1. A person runs the `devops` command. An AI agent uses the same commands through the FastMCP server.
2. The command delegator loads only the part that the command needs: the documentation generator, the security scanners, the dev container lifecycle, the infrastructure commands or the code review.
3. The dev container lifecycle uses the infrastructure commands. These commands and the security scanners start other programs through the subprocess runner.
4. The infrastructure commands and the code review read their secrets from the OS keyring. The code review calls its AI model through the HTTP client.

[Architecture](ARCHITECTURE.md) tells more about each part.

**Status:** alpha. Commands can change between releases until `1.0.0` ([versioning policy](RELEASE_CYCLE.md#versioning-policy)).

Built by [Daniel Petty](https://danielpetty.com), who takes on consulting work in Kubernetes, CI/CD and DevSecOps.

Full documentation: <https://dan-petty.github.io/devops-cli/>

## What it looks like

```bash
devops review branch       # review the current branch against main
devops review path src/    # review files, with no git diff
devops review findings     # list the findings of the latest session
devops mcp serve           # expose the tools to an MCP client over stdio
```

A review can also run with static scanners only. This is a part of the output for the guestbook `Dockerfile` of [kubernetes/examples](https://github.com/kubernetes/examples). The run called no model:

```text
$ devops review path Dockerfile --no-pre-analysis --no-group-analysis
                                      Code Review Findings
 #  Severity  Location    Title                                        Status    Producer  Conf
 1    HIGH    Dockerfile  [DS-0002] Image user should not be 'root'  UNVERIFIED  trivy     —
╭─────────── Finding #1: [HIGH] [DS-0002] Image user should not be 'root'  ? UNVERIFIED ───────────╮
│ Location: Dockerfile  |  Producer: trivy                                                         │
│                                                                                                  │
│ Description:                                                                                     │
│ Running containers with 'root' user can lead to a container escape situation. It is a best       │
│ practice to run containers as non-root users, which can be done by adding a 'USER' statement to  │
│ the Dockerfile.                                                                                  │
│                                                                                                  │
│ Suggested Fix:                                                                                   │
│ Add 'USER <non root user name>' line to the Dockerfile                                           │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
```

## How changes are checked

- Each pull request must pass strict type checks, security scans and tests that cover at least 85% of the code ([quality limits](CONTRIBUTING.md#quality-limits)).
- Code review runs its scanners in a sandbox with no network by default ([security policy](SECURITY.md)).
- A person merges each code change. Dependency updates and releases merge on their own when the checks pass ([details](docs/SDLC.md#machine-merges)).

[One agent-built change, from issue to release](docs/ONE_AGENT_CHANGE.md) shows these checks on a real pull request that the reviews stopped two times.

## Try it on your own repository

[One workflow file](docs/AGENT_SAFETY_CHECK.md) reports who can change the files that AI agents obey in your GitHub repository, and what those agents can do. You install nothing, and the check only reads.

## Quick start

```bash
# 1. Clone the repository and open it in its dev container
git clone https://github.com/dan-petty/devops-cli.git
cd devops-cli

# 2. In the dev container, install the Python 3.15 dependencies. The dev container puts
#    .venv/bin first on PATH, so `devops` is the editable install of this checkout
uv sync

# 3. Log in to GitHub, and select an AI provider
gh auth login
devops ai config --provider claude
devops config set ai.api_key      # asks for the key at a hidden prompt and stores it in the OS keyring

# 4. Test the AI provider, and run the checks of the repository
devops ai test
make lint
```

devops-cli is not on PyPI; the package named `devops-cli` there is a different project. Without the dev container, install the wheel of the [latest release](https://github.com/dan-petty/devops-cli/releases/latest) with Python 3.15 or newer. The tools that it calls, such as `kubectl` and `helm`, must be on `PATH`.

### Prebuilt dev container image

Each release publishes a dev container image to the GitHub Container Registry. To use it in another repository, name it in `.devcontainer/devcontainer.json`:

```json
{
  "name": "devops-workstation",
  "image": "ghcr.io/dan-petty/devops-cli/devcontainer:latest"
}
```

The [dev container guide](docs/DEVCONTAINER_USAGE.md) gives the configuration, Dockerfile extensions, the Codespaces setup and the scaffold command.

## Highlights

- **Secrets in the OS keyring**: Tokens and API keys go to the OS keyring, no configuration file holds one, and GitHub access is the login of `gh`.
- **Checked egress**: HTTP clients check the address that they dial, at the connect and on each redirect, and refuse cloud metadata addresses. Details and exceptions: [SECURITY.md](SECURITY.md).
- **Code review from tools**: Static scanners find the defects of a branch, a pull request or a path, and models explain the groups of findings that pass the checks.
- **Dev container lifecycle in Python**: `devops devcontainer run-lifecycle` runs the post-create and post-start steps on each platform.
- **MCP server**: AI editors and agents call the infrastructure and analysis tools over the Model Context Protocol.

## AI assistant personas

You can talk to an AI assistant in one of six roles, with `devops ai chat --persona <name>`:

- **DevSecOps (`--persona devsecops`)**: Security threat modeling, OWASP risk identification, secret leaks, supply chain posture.
- **Architect (`--persona architect`)**: SOLID principles, clean architecture/DDD, microservice coupling, observability, API contract design.
- **Project Manager (`--persona pm`)**: Scope risk, delivery milestones, release readiness, dependencies, roadmap alignment.
- **Auditor (`--persona auditor`)**: Regulatory compliance frameworks (NIST SP 800-53, PCI-DSS v4.0, SOC 2 Type II) with exact control IDs.
- **QA / Test Engineer (`--persona qa`)**: Regression prevention, test coverage gaps, edge cases, pytest code skeletons, validation steps.
- **Challenger (`--persona challenger`)**: Argues against a claim, design, or plan put to it in chat and names the evidence that would settle it.

Each persona chats with its role, the chat task and its own prompt (`src/devops_cli/ai/personas/<name>/prompt.md`). Each persona has its own tool set and its own RAG search terms. Challenger only reads and searches: it gets no scanner, cluster or MCP tool.

## Onboard a repository

`devops repos onboard <owner>/<name> --confirm` onboards a GitHub repository in one run, after an OpenTofu root created it with its settings. It turns on the settings that the provider cannot hold, opens one pull request with the files of the template, and connects the Service. `--plan`, the default, reads only, and a second run on an onboarded repository writes nothing. The output ends with the steps that only a person can do. The [onboarding page](docs/repos/onboard.md) gives the rows and these steps.

## Documentation

Start here:

- [Architecture](ARCHITECTURE.md): the subsystems, the review pipeline and the engineering standards.
- [Security policy](SECURITY.md): how to report a vulnerability, the egress rules, the sandbox and the secret stores.
- [CLI reference](docs/CLI_REFERENCE.md): each command group, with a link to its page. `devops <group> --help` shows the same text.
- [MCP tools](docs/MCP_TOOLS.md): the tools that the MCP server registers.
- [Architecture decision records](docs/adr/README.md): each decision, with its rejected alternatives.
- [Postmortem of a silent outage](docs/postmortems/2026-12-11-silent-service-outage.md): why a critical alert opened no incident for 18 hours, and what changed.
- [Postmortem of the LLM gateway failures](docs/postmortems/2026-11-05-litellm-gateway-failures.md): the analysis of an SLO breach and of a gap in the telemetry.

Look up a value:

- [Configuration](docs/CONFIGURATION.md): each setting, and the order in which sources set it.
- [Environment variables](docs/ENV_VARS.md): each variable, with the setting that it sets.
- [Errors](docs/ERRORS.md): the error codes, the exit codes and their categories.
- [Telemetry](docs/TELEMETRY.md): the metrics, the spans and the way they reach Prometheus.

Operate and learn:

- [devops-cli in the cluster](docs/CLUSTER.md): the roadmap Service, its Jobs and the services that it calls.
- [Routine tasks](docs/ROUTINE_TASKS.md): the operational tasks, their cadence and their order.
- [Known issues](docs/KNOWN_ISSUES.md): edge cases and intentional trade-offs.
- [Gitea remotes](docs/repos/gitea-remotes.md): the setup and the live check of Gitea remotes.
- [Knowledge base](src/devops_cli/ai/knowledge_base/README.md) and its [catalog](docs/KNOWLEDGE_BASE.md): the manuals that ground the AI commands.
- [AI and RAG cheatsheet](docs/cheatsheets/ai_and_rag.md): repository ingestion and semantic search.
- [OpenTofu examples](https://github.com/dan-petty/infra/tree/main/tf/examples) of dan-petty/infra: the managed Kubernetes clusters that `devops tf deploy-cloud` creates.
- [Documentation overview](docs/index.md): the table of contents of the documentation site.

Contribute and follow the project:

- [Contributing](CONTRIBUTING.md): the standards, the local setup with `uv` and the pull request life cycle.
- [AGENTS.md](AGENTS.md): the rules for AI agents, and the document that owns each kind of task.
- [Vision](docs/VISION.md): the principles and themes. The [roadmap](docs/ROADMAP_WORKFLOW.md) lives in the GitHub issues, their labels and their milestones.
- [Release cycle](RELEASE_CYCLE.md), [changelog](CHANGELOG.md) and [releases](https://github.com/dan-petty/devops-cli/releases) with the wheel and the sdist.
- [Agent records](docs/agent/README.md): the records of the early development phases.
- [Dashboard tabs audit](docs/DASHBOARD_TABS_AUDIT.md): five dashboard tabs, compared with open terminal tools.

## License

MIT. See [LICENSE](https://github.com/dan-petty/devops-cli/blob/main/LICENSE).
