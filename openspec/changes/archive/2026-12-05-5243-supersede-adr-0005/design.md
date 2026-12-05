# Design: #5243 Supersede ADR 0005

## Goals / Non-Goals
- **Goals**: Replace ADR 0005 with ADR 0053 accurately reflecting admission, sandboxing with the ADR 0031 runner-pod exception, KB manual versioning, and kept options; move all code/doc citations cleanly.
- **Non-Goals**: Do not remove `devops ai ingest` commands (deferred to #8437); do not change `SECURITY.md` rule 7 or ADR 0031 acceptance status.

## Decisions
- **ADR 0053 Numbering & Budget**: Use sequential number `0053` with a 9-word title and short option bullets so all 34 in-force ADRs hold 9,795 tokens under `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (11,300), preserving >1,500 tokens of headroom.
- **Citation Sweep**: Move the wrapped citation at `src/devops_cli/ai/agent_audit/grouping.py:5-6` onto one line so `tests/invariants/test_adr_superseded_citations.py` detects future supersessions cleanly.
