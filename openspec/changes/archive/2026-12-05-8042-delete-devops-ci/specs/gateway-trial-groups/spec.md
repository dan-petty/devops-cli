## MODIFIED Requirements

### Requirement: Security and cluster docs state the trial group rules

`SECURITY.md` item 13 and `k8s/README.md` SHALL name `qwen3.8-flash`, `qwen3.8-max-0902`, and `auto-code`, the `data_collection: deny` setting, Qwen's omitted quantization filter, and `auto-code`'s Claude exclusion and billed pricing.

#### Scenario: Docs checks pass

- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the change
- **THEN** the docs gate exits 0
