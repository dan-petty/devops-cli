# Proposal: #8058

## Why
The `rumdl-check` hook in `.pre-commit-config.yaml` checks every Markdown file and fails with MD038 on line 72 of `docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md`. Accepted ADR bodies are frozen and hash-checked by `docs/adr/README.md` and `tests/invariants/test_adr_records.py`, so status-history amendments cannot modify the body to fix MD038. Meanwhile, the `docs` CI row already skips ADR record files.

## What Changes
- Exclude ADR record files (`^docs/adr/\d{4}-`) from the `rumdl-check` hook in `.pre-commit-config.yaml` while keeping `docs/adr/README.md` and other Markdown files checked.

## Capabilities
- `adr-rumdl-hook`: Exclude frozen ADR record files from `rumdl-check` while keeping `docs/adr/README.md` checked.

## Impact
- `.pre-commit-config.yaml`

## Feasibility
Confirmed against `origin/main`: `uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md` failed on MD038 at line 72, `tests/invariants/test_adr_records.py` locks the body hash of accepted records, and `.pre-commit-config.yaml` uses `exclude:` on other hooks.

## Existing Tool Considered
`pre-commit` (`exclude` hook key), already in use in `.pre-commit-config.yaml`, covers the need with one configuration line and builds no code.
