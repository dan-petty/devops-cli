# litellm-a2a-kb Specification

## Purpose

Define the verified knowledge-base manual and measured limits for the LiteLLM A2A gateway and FastA2A integration.

## Requirements

### Requirement: LiteLLM A2A gateway knowledge base manual
The knowledge base MUST include `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` with verified `litellm`, `fasta2a`, `a2a-sdk`, and `openai` versions and release dates, fail-or-pass probe results for security, cap, telemetry, and transport checks, production-parity configuration settings, and upstream bug links for every failed check.

#### Scenario: Knowledge base checks validate metadata and catalog registration
- **WHEN** `uv run devops docs generate`, `uv run devops docs check`, `uv run pytest tests/ai/test_kb.py tests/review/test_kb_manuals_metadata.py`, and `uv run devops scan secrets src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` run
- **THEN** all checks pass without secrets, stale catalog entries, or unlinked failed probe rows
