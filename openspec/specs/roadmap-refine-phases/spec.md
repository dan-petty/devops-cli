# roadmap-refine-phases Specification

## Purpose

Defines the ordered five-phase execution contract (`prepare`, `agent`, `read`, `judge`, `publish`) and credential isolation rules for the refine unit pod.

## Requirements

### Requirement: Refine unit runs in five ordered isolated phases
The refine unit SHALL run in five ordered containers (`prepare`, `agent`, `read`, `judge`, and `publish`) sharing typed files in the run folder (`input.json`, `state.json`, `proposal.json`, `read.json`, and `judge.json`). Only `agent` and `judge` SHALL receive `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key` (key `api-key`), and neither SHALL mount `state/` or hold any GitHub credential.

#### Scenario: Agent phase stops with GitHub credentials
- **WHEN** `run_agent_phase` or `run_judge_phase` runs with a GitHub token or App key in the environment.
- **THEN** The phase raises `RoadmapImplementError` before any model call.

#### Scenario: Publish refuses invalid writes
- **WHEN** `run_publish_phase` reads a write for another item number or an undeclared write kind.
- **THEN** The phase raises `PhaseOutputError` and applies no write.
