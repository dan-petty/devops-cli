# Tasks: Remove the project template and audit and views commands (#7803)

- [x] Delete `.github/project-template.json` and remove template loader, constant, and template-only helpers.
- [x] Remove `project status`, `project audit`, `project template`, `views` group, and require `--project-number` in `project workflows list`.
- [x] Remove the five MCP exposure rows, path confinement entries, and two MCP resources.
- [x] Update hand-written docs, tests, MCP tool snapshot, and regenerate generated docs with `devops docs generate`.
- [x] Run tests, `ruff`, `mypy`, `devops docs check`, and archive the OpenSpec change.
