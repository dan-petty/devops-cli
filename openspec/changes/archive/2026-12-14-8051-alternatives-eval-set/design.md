# Design

## Context

`devops roadmap eval` already uses `pydantic-evals` (`Dataset`, `Case`, `EqualsExpected`) for `devops roadmap eval resolve` (`src/devops_cli/roadmap/resolve_eval.py`). `plan_alternatives` (`src/devops_cli/roadmap/alternatives.py`) maps a `covers` tool present in the repository's inventory (`store.dependency_purls()`) to verdict `in-use`.

## Decisions

1. **Packaged YAML case directory**: Store cases as YAML files under `src/devops_cli/roadmap/evals/alternatives/` starting with `8002-cpu-quota.yaml`, so adding future cases requires no Python edits.
2. **Real `plan_alternatives` with local checkout store**: `_EvalRoadmapStore` reads `pyproject.toml` dependencies (`pkg:pypi/<name>`) and `docs/adr/` from `--source` (defaulting to `find_repo_root()`) so `read_inventory` and `read_adrs` run without GitHub network calls while exercising the real inventory-to-`in-use` mapping.
3. **CLI exit semantics**: `devops roadmap eval alternatives` prints one row per case (`pass` or `fail`, expected vs actual verdict and tool) and exits 0 iff all cases pass, else 1. `--dry-run` lists cases with zero model or web calls.
