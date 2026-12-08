# Proposal: #5439

## Why
The knowledge base needs verified limits and configuration records for the LiteLLM A2A gateway in production-parity cluster conditions.

## What Changes
- Run security, policy, telemetry, and transport checks against the LiteLLM A2A gateway (`1.112.3`) and `fasta2a` (`2.1.1`) in temporary namespace `litellm-a2a-lab`.
- Add `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` with versioned facts, fail-or-pass check tables, configuration notes, and upstream references.
- Add `litellm.md` to `src/devops_cli/ai/knowledge_base/README.md` and regenerate `docs/KNOWLEDGE_BASE.md`.

## Capabilities
- `litellm-a2a-kb`: Versioned knowledge-base manual and verified gateway limit table for LiteLLM A2A.

## Impact
- Adds one Markdown knowledge-base document and updates the library index and generated documentation catalog.
- No production code or homelab cluster manifests are modified; `litellm-a2a-lab` is deleted after measurement.

## Feasibility
- Confirmed `kubectl auth can-i create namespace` is `yes` and `litellm-a2a-lab` does not exist.
- Confirmed homelab uses `ghcr.io/berriai/litellm:1.112.3`, Postgres `18.6`, and OTel Collector `0.166.0` with `transform/key_data`.
- Confirmed `devops roadmap eval grades --repo dan-petty/devops-cli --window 7d` reports `implement` grade `<60` (`0.4194 < 0.90`), so both security and transport checks are required.

## Existing Tool Considered
- `uv run devops ai ingest`: rejected for standalone unmeasured prose because gateway behavior and transport limits under homelab policy must be verified in live cluster runs; `devops docs generate` is used to update `docs/KNOWLEDGE_BASE.md`.
