# Design

## Decisions

- **Canonical path tree under `devops argo cd`:** Attach `applications` (`list`, `get <name>`, `sync <name> [--prune] [--force]`, `bootstrap-gitops`, `retire-helm-records`), `fleet`, `gitops`, and `trial` under `cd_app`, removing top-level `argo sync`, `argo fleet`, and `argo gitops`.
- **MCP description prefix for `argo_cd_applications_*`:** Begin the docstrings of `cd_applications_list` and `cd_applications_get` in `src/devops_cli/commands/argo.py` with `devops argo cd applications list` and `devops argo cd applications get` so generated FastMCP tool descriptions start with `devops argo cd applications `.
- **Exposure table and job role alignment:** Replace `("argo", "cd", "apps", "list")`, `("argo", "cd", "apps", "status")`, and `("argo", "fleet", "sync")` in `CONST_MCP_EXPOSURE_TABLE` with `("argo", "cd", "applications", "list")`, `("argo", "cd", "applications", "get")`, and `("argo", "cd", "fleet", "sync")`, and rename the matching entries in `src/devops_cli/roadmap/tools.py` (`TOOLS` holds the planning role toolset now that `_CLUSTER_READS` lives there).
- **Route-derived command name test (`tests/commands/test_api_command_names.py`):** Inspect the last non-session `PlannedRequest` (`!= /api/v1/session`) of each covered command's dry-run plan and derive the expected `<resource> <verb>` path per ADR 0037, asserting both real `argo cd` commands pass and synthetic stale `argo cd apps list` fails with `devops argo cd applications list`.

## Rejected alternatives

- **Keeping top-level aliases (`argo sync`, `argo fleet`, `argo gitops`) as deprecated wrappers:** Rejected per the repository pre-1.0 zero-backwards-compatibility standard (`CONTRIBUTING.md`).
- **Switching from the REST API to the `argocd` CLI inside this change:** Rejected to keep this change focused on REST route naming and single-path cleanup without changing backend execution.
