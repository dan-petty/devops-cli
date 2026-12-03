# Design

## Decisions

- **Keep one module constant `_CENSUS_FLOOR = 40` in `tests/roadmap/test_roadmap_alternatives_project_facts.py`**: one place holds the owner-approved floor, matching the `The census` scenario in `openspec/specs/roadmap-alternatives/spec.md`.
- **Replace `deployed_words` with `deployed_files` in `tests/fixtures/roadmap/alternatives_census.json`**: `deployed_files` maps each deployed relative path under `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS` to real structured reference lines from `3a671b50b` (`.devcontainer/image/devcontainer.json`, `src/devops_cli/config/commands.py`, and `src/devops_cli/roadmap/runner_tools.py`), eliminating bare words while keeping Python files valid for AST parsing in #6442.
- **Mark the 40 measured tools with `"target": true` while preserving historical `"used"` flags**: keeps the 2026-11-11 census ground truth intact while asserting 100% (`40 == 40 >= _CENSUS_FLOOR`, 0 misses) on the measured target set at `3a671b50b`.

## Rejected alternatives

- **Store the floor inside `tests/fixtures/roadmap/alternatives_census.json`**: the fixture holds measured repository data, and `AGENTS.md` rule 5 keeps thresholds explicit in code/specs.
- **Keep `deployed_words` with bare words**: fails the acceptance criterion banning bare words in the fixture and fails under #6442's structured-reference predicate.
- **Store the floor in `config.yaml`**: `AGENTS.md` rule 12 forbids editing `config.yaml`, and a test threshold is not an operational setting.
