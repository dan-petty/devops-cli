# Tasks: #7157

## 1. Re-record the census fixture and update the census test

Kind: other. Reads: `src/devops_cli/config/defaults.py`, `tests/fixtures/roadmap/alternatives_census.json`, `tests/roadmap/test_roadmap_alternatives_project_facts.py`. Changes: `tests/fixtures/roadmap/alternatives_census.json`, `tests/roadmap/test_roadmap_alternatives_project_facts.py`.

- [x] 1.1 Re-record `tests/fixtures/roadmap/alternatives_census.json` from `origin/main` (`3a671b50b`) with `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS`, live SBOM PURLs, `deployed_files` containing only real structured reference lines (and no `deployed_words`), and `"target": true` on the 40 measured target tools.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_alternatives_project_facts.py`
- [x] 1.2 Update `test_the_census_tools_in_use_give_in_use_with_no_model_call` in `tests/roadmap/test_roadmap_alternatives_project_facts.py` to set `_CENSUS_FLOOR = 40`, materialize `deployed_files`, assert `"deployed_words" not in census`, and assert `in-use` for all 40 target tools.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives_project_facts.py -k census`
