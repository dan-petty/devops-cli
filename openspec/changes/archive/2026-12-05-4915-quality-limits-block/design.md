# Design: Quality limits single generated block (#4915)

## Context

`DocGenerator.synced_blocks` already syncs hand-written pages under `docs/` (`roadmap/job-success.md`, `adr/README.md`, `index.md`) via `sync_marker_block`. `CONTRIBUTING.md` lives at repository root (`self.root_dir / "CONTRIBUTING.md"`).

## Decisions

1. **Dedicated `quality_limits.py` helper**: Parse `pyproject.toml` with `tomllib` and import `CONST_AGENTS_MD_MAX_CHARS`, rendering a table of the six limits with exact source file and key plus the no-copy rule sentence.
2. **Root synced page support**: `DocGenerator` maps `CONTRIBUTING.md` to `self.root_dir / "CONTRIBUTING.md"` when checking or generating the repository tree (`output_dir == self.root_dir / "docs"`), keeping isolated `output_dir` calls side-effect-free.
3. **`[tool.diff_cover]` in `pyproject.toml`**: Store `fail_under = 90` under `[tool.diff_cover]` so both `ci.yml` (`--config-file pyproject.toml`) and `quality_limits.py` read the same authoritative key.
