# Design: Remove the project template and audit and views commands (#7803)

- Delete `.github/project-template.json` and remove `CONST_PROJECT_TEMPLATE_PATH`, `load_project_template`, `project_template_path`, and the template/view helpers in `src/devops_cli/github/projects.py`.
- Keep `devops gh project link`, `devops gh project list`, and `devops gh project workflows list`. `_resolve_project_number` requires `--project-number` and exits 1 naming `--project-number` when omitted.
- Remove the five MCP exposure rows from `CONST_MCP_EXPOSURE_TABLE` and `path_confinement.py`, remove `resource://gh/project/status` and `resource://gh/views/status` from `server.py`, and regenerate the MCP tool snapshot and docs via `devops docs generate`.
