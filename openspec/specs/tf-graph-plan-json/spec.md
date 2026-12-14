# tf-graph-plan-json Specification

## Purpose

Build the OpenTofu dependency graph from `tofu graph` DOT output and compute blast radius from `tofu show -json` plan configuration without parsing HCL files or keeping `devops tf notify-plan` *(example)*.

## Requirements

### Requirement: Remove the notify-plan command
The CLI SHALL NOT register the `devops tf notify-plan` *(example)* command and SHALL NOT keep the `_PLAN_ACTION_COUNT` regex or the `tf_notify_plan` MCP tool.

#### Scenario: The notify-plan command is absent
- **WHEN** a test reads the Typer command registry and the generated MCP tool list and searches `src/devops_cli/commands/tf.py` for `notify-plan` and `_PLAN_ACTION_COUNT`
- **THEN** no registered command or MCP tool is named `notify-plan`/`tf_notify_plan` and neither name occurs in the file

### Requirement: Remove the HCL configuration parser
`src/devops_cli/tf/analysis.py` SHALL NOT parse HCL files and SHALL NOT build an `IaCConfiguration` from them.

#### Scenario: The HCL parser is gone
- **WHEN** a test searches `src/devops_cli/tf/analysis.py` for `parse_hcl_directory`, `IaCConfiguration`, `extract_references`, and `hcl2.load`
- **THEN** none of the four names occurs in the file

### Requirement: Read the graph from tofu graph
The `tf graph` command SHALL build the dependency graph from the DOT output of `tofu graph`.

#### Scenario: A DOT fixture becomes the graph
- **WHEN** a test passes a `tofu graph` DOT fixture with two resource nodes and one edge between them to the graph reader
- **THEN** the reader returns the two addresses and the one dependency edge of the fixture

### Requirement: Read the blast radius from plan JSON
The blast-radius report SHALL read resources and their references from the `configuration` of `tofu show -json` output and SHALL NOT open an HCL file.

#### Scenario: Blast radius from a JSON fixture
- **WHEN** a test passes a `tofu show -json` fixture in which `aws_instance.web` references `aws_vpc.main` to the blast-radius loader and asks for `aws_vpc.main`
- **THEN** the report lists `aws_instance.web` as a dependent of `aws_vpc.main` and the test opens no HCL file

### Requirement: Documents lose the notify-plan row
The generated documents SHALL list no `devops tf notify-plan` *(example)* command after its removal.

#### Scenario: The docs check passes
- **WHEN** `devops docs generate` regenerates the documents and `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** the check passes with no `devops tf notify-plan` *(example)* entry remaining

### Requirement: Graph tables fold long resource addresses
The `devops tf graph` table SHALL render its `Address` and `Depends On` columns with `overflow="fold"`. The `devops tf graph --resource` blast-radius table SHALL render its `Impacted Address` column with `overflow="fold"`.

#### Scenario: Long address in 80-column graph tables
- **WHEN** a test renders `devops tf graph` and `devops tf graph --resource` at width 80 with `module.repository["github-workflows"].github_repository.this`
- **THEN** neither table holds an ellipsis and joining the folded address cells gives the whole address
