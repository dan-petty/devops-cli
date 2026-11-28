# Design: #4899

## Architecture Decisions
1. **Configuration**: `.rumdl.toml` at repository root sets `[global] enable = ["MD051", "MD057"]` so only anchor and relative link rules execute without unrelated style noise.
2. **Pre-commit and Renovate**: `.pre-commit-config.yaml` runs `rvben/rumdl-pre-commit` (`id: rumdl-check`, `rev: v0.3.8`) at `pre-commit` stage on Markdown files; `.github/renovate.json` groups `rumdl` and `rvben/rumdl-pre-commit` like `ruff`.
3. **Gate row and Runner tool**: `tests/gate/rumdl_links.py` exposes `in_scope_documents(root)`, `check_rumdl_reports_each_defect()`, `check_in_scope_documents()`, and `main()`. `CONST_GATE_MODULE_ROWS["rumdl_links"] = "docs"` and `CheckSpec(name="docs").also_cmds` runs `_python_check_cmd("rumdl_links")`, while `RUNNER_TOOLS` declares `_checkout("rumdl", "ci:docs")`.
4. **Scope**: `in_scope_documents(root)` collects `hand-written`, `prompt`, `generated`, and `tool-generated` Markdown files via `documents_of_class`, excluding `record` and `tool-owned`.
5. **Cleanup**: Remove `_broken_links`, `_heading_ids`, and the three link tests in `tests/invariants/test_agents_md.py`, keeping `_relative_links` for `_documents_within`.
