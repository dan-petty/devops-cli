## MODIFIED Requirements

### Requirement: Review extra pins the chart renderer
The optional extra `review` SHALL pin `vl-convert-python==1.9.0.post1`, so a run with that extra renders a review page.

#### Scenario: Review extra version
- **WHEN** The test runs `uv run pre-commit run uv-lock-check --hook-stage manual --all-files` and `uv run --extra review python -c "import importlib.metadata as m; print(m.version('vl-convert-python'))"`.
- **THEN** Both commands exit 0, and the second prints `1.9.0.post1`.

### Requirement: Generated command docs row
The generated command reference and the roadmap command page SHALL list `devops roadmap review rebuild`.

#### Scenario: Documentation row
- **WHEN** The test runs `uv run devops roadmap review rebuild --help` and `uv run devops docs check`.
- **THEN** Both commands exit 0, and `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md` list the review rebuild command.
