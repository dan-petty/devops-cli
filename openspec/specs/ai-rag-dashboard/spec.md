# ai-rag-dashboard Specification

## Purpose
Provides telemetry for AI agent reviews, RAG vector collection retrieval, embedding cache efficiency, planner tools, and AI spend rates.

## Requirements

### Requirement: The AI and RAG dashboard charts retrieval and review operations
The dashboard `k8s/devops/dashboards/devops-ai-rag.json` SHALL exist with uid `devops-ai-rag` and title `devops-cli AI & RAG Operations`. It SHALL contain rows for "RAG Retrieval", "AI Review Findings Breakdown", "AI Spend & Economics", and "Planner Tools".

#### Scenario: The dashboard is loaded
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** its uid is `devops-ai-rag`
- **AND** it contains rows "RAG Retrieval", "AI Review Findings Breakdown", "AI Spend & Economics", and "Planner Tools"
- **AND** it defines top-level links pointing to `devops-cli-telemetry` and `devops-roadmap-service-telemetry`

### Requirement: The planner tool panels filter by the row variable
The dashboard `k8s/devops/dashboards/devops-ai-rag.json` SHALL define the template variable `row`, which lists the values of the label `row` of `devops_cli_roadmap_tool_calls_total` and includes all of them. The panel "Calls: planner tool calls in the range" and the panel "Size: mean tool answer size in characters" SHALL filter `row=~"$row"` in place of `row="stage"`, so that one dashboard reads the rows `stage`, `implement` and `fix_checks`.

#### Scenario: The dashboard passes its lint
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-ai-rag.json` runs
- **THEN** it reports no error and exits 0

#### Scenario: The implement row is selectable
- **WHEN** `promtool test rules` evaluates the cases of `tests/fixtures/dashboard_queries/devops-ai-rag.yaml` with the variable `row` set to `implement` and the variable `job` set to `roadmap-implement`
- **THEN** both panels return the `implement` samples of the tools and of their answer sizes, and the command exits 0
