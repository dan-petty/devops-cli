# devops-cli documentation

`devops-cli` is a Python command-line tool that automates workstation, GitHub, Kubernetes and code-review work for the repositories it manages.

## Primary guides

<div class="doc-cards" markdown>

<div class="phosphor-card" markdown>

### [CLI reference](CLI_REFERENCE.md)

The index of the `devops` command groups and the command matrix, with a link to the page of each group.

</div>

<div class="phosphor-card" markdown>

### [Configuration reference](CONFIGURATION.md)

Configuration file hierarchy, settings, and validation rules.

</div>

<div class="phosphor-card" markdown>

### [FastMCP tools](MCP_TOOLS.md)

Registered FastMCP tools for AI assistants and MCP clients.

</div>

<div class="phosphor-card" markdown>

### [Roadmap workflow](ROADMAP_WORKFLOW.md)

The eight steps of an issue, its states, labels, actors and the three human gates.

</div>

<div class="phosphor-card" markdown>

### [devops-cli in the cluster](CLUSTER.md)

The roadmap Service and its runner Jobs, the browser server, SearXNG, the MCP server, and the pins and updates of the images.

</div>

<div class="phosphor-card" markdown>

### [Service design patterns](SERVICE_PATTERNS.md)

The rules of each service and workload in the cluster, with the reason and the check of each rule.

</div>

<div class="phosphor-card" markdown>

### [Guidelines](guidelines/index.md)

The shared guidelines that apply with no change to each managed project, such as the SRE guideline, the production readiness guideline and the Kubernetes guideline.

</div>

<div class="phosphor-card" markdown>

### Roadmap jobs

[The package layout](roadmap/package-layout.md), and one page for each job: [intake](roadmap/intake.md), [refine](roadmap/refine.md), [alternatives](roadmap/alternatives.md), [task](roadmap/task.md), [stage](roadmap/stage.md), [implement](roadmap/implement.md) and [inbox](roadmap/inbox.md). [Onboard a repository](repos/onboard.md) with one command.

</div>

<div class="phosphor-card" markdown>

### [Routine tasks](ROUTINE_TASKS.md)

Operational task matrix, cadences, and engineering methodology.

</div>

<div class="phosphor-card" markdown>

### [SDLC workflow](SDLC.md)

Software development lifecycle and branch governance policies.

</div>

<div class="phosphor-card" markdown>

### [Testing guide](TESTING.md)

Testing vocabulary, test doubles, and quality gate standards.

</div>

<div class="phosphor-card" markdown>

### [Design spec](DESIGN.md)

The design tokens, their build, and the palette, type, layout, chart and table rules of each artifact.

</div>

<div class="phosphor-card" markdown>

### [AI and RAG cheatsheet](cheatsheets/ai_and_rag.md)

Managed repository ingestion and semantic search reference.

</div>

<div class="phosphor-card" markdown>

### [Dashboard tabs audit](DASHBOARD_TABS_AUDIT.md)

Audit of five dashboard tabs against open terminal tools.

</div>

</div>

## Architecture and repository governance

The repository governance policies are root documents of the repository, and the site shows them in the Project tab:

- [System Architecture](../ARCHITECTURE.md)
- [Release Cycle](../RELEASE_CYCLE.md)
- [Security Policy](../SECURITY.md)
- [Contributor Guidelines](../CONTRIBUTING.md)
- [Source Repository](https://github.com/dan-petty/devops-cli)

## Generated reference pages

<!-- GENERATED_INDEX_START -->

### Reference pages

- [`CLI_REFERENCE.md`](CLI_REFERENCE.md)
- [`CONFIGURATION.md`](CONFIGURATION.md)
- [`ENV_VARS.md`](ENV_VARS.md)
- [`ERRORS.md`](ERRORS.md)
- [`KNOWLEDGE_BASE.md`](KNOWLEDGE_BASE.md)
- [`MCP_TOOLS.md`](MCP_TOOLS.md)
- [`TELEMETRY.md`](TELEMETRY.md)

### Command pages

All command group pages live in [`docs/commands/`](commands/):

- [`devops ai`](commands/ai.md)
- [`devops argo`](commands/argo.md)
- [`devops brain`](commands/brain.md)
- [`devops branches`](commands/branches.md)
- [`devops cloudflare`](commands/cloudflare.md)
- [`devops config`](commands/config.md)
- [`devops dashboard`](commands/dashboard.md)
- [`devops design`](commands/design.md)
- [`devops devcontainer`](commands/devcontainer.md)
- [`devops docker`](commands/docker.md)
- [`devops docs`](commands/docs.md)
- [`devops gh`](commands/gh.md)
- [`devops grafana`](commands/grafana.md)
- [`devops infra`](commands/infra.md)
- [`devops k8s`](commands/k8s.md)
- [`devops kustomize`](commands/kustomize.md)
- [`devops mcp`](commands/mcp.md)
- [`devops new`](commands/new.md)
- [`devops openspec`](commands/openspec.md)
- [`devops pipeline`](commands/pipeline.md)
- [`devops pr`](commands/pr.md)
- [`devops prometheus`](commands/prometheus.md)
- [`devops repos`](commands/repos.md)
- [`devops research`](commands/research.md)
- [`devops review`](commands/review.md)
- [`devops roadmap`](commands/roadmap.md)
- [`devops sandbox`](commands/sandbox.md)
- [`devops scan`](commands/scan.md)
- [`devops serve`](commands/serve.md)
- [`devops ssh`](commands/ssh.md)
- [`devops status`](commands/status.md)
- [`devops store`](commands/store.md)
- [`devops survey`](commands/survey.md)
- [`devops telemetry`](commands/telemetry.md)
- [`devops test`](commands/test.md)
- [`devops tf`](commands/tf.md)
- [`devops tls`](commands/tls.md)
- [`devops tui`](commands/tui.md)
- [`devops uv`](commands/uv.md)
- [`devops valkey`](commands/valkey.md)
- [`devops vault`](commands/vault.md)
- [`devops workspace`](commands/workspace.md)

<!-- GENERATED_INDEX_END -->
