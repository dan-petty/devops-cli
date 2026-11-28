# Proposal: #4899

## Why
The custom `_broken_links` helper in `tests/invariants/test_agents_md.py` checks links across roughly 10 Markdown files while the remaining hand-written, prompt, generated, skill, and knowledge-base documents have no automated link or anchor check.

## What Changes
- Pin `rumdl==0.3.8` in `[dependency-groups] dev` in `pyproject.toml` (matching `rvben/rumdl-pre-commit` tag `v0.3.8`) and add a Renovate grouping rule for `rumdl` + `rvben/rumdl-pre-commit`.
- Add root `.rumdl.toml` enabling only `MD051` and `MD057`.
- Add the `rvben/rumdl-pre-commit` (`id: rumdl-check`, `rev: v0.3.8`) commit-stage hook to `.pre-commit-config.yaml`.
- Add `tests/gate/rumdl_links.py`, register `"rumdl_links": "docs"` in `CONST_GATE_MODULE_ROWS`, wire `_python_check_cmd("rumdl_links")` into `CheckSpec(name="docs").also_cmds`, and add `_checkout("rumdl", "ci:docs")` to `RUNNER_TOOLS`.
- Add `tests/invariants/test_rumdl_links.py`, delete `_broken_links` and its three link tests from `tests/invariants/test_agents_md.py` (simplifying the generated-AGENTS routing test), and update `CONTRIBUTING.md`, `docs/TESTING.md`, and `docs/SDLC.md`.

## Capabilities
- `rumdl-link-check`: Repository-wide Markdown relative link and anchor validation using `rumdl` (MD051, MD057) across the pre-commit hook and the `docs` row of `devops ci`.

## Impact
- `pyproject.toml`, `uv.lock`, `.rumdl.toml`, `.pre-commit-config.yaml`, `.github/renovate.json`, `src/devops_cli/commands/ci.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/runner_tools.py`, `tests/gate/rumdl_links.py`, `tests/invariants/test_rumdl_links.py`, `tests/invariants/test_agents_md.py`, `CONTRIBUTING.md`, `docs/TESTING.md`, `docs/SDLC.md`.

## Feasibility
Confirmed against PyPI (`rumdl==0.3.8` available), `https://github.com/rvben/rumdl-pre-commit` (`v0.3.8` tag with `id: rumdl-check`), `src/devops_cli/commands/ci.py` (`CheckSpec(name="docs")`), `src/devops_cli/config/constants.py` (`CONST_GATE_MODULE_ROWS`), and `tests/invariants/test_agents_md.py` (`_broken_links` and callers).

## Existing Tool Considered
`rumdl` (`rvben/rumdl`, MIT) covers MD051 (same-file and cross-file anchors) and MD057 (missing relative links) with an official pre-commit hook; only thin gate wiring and document-class selection are added.
