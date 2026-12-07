# Design

## Decisions

- Add keyword-only `depth: int | None = None` to `clone_argv` and `clone_repo` (`src/devops_cli/git/operations.py`), prepending `["--depth", str(depth)]` when provided.
- In `run_drift_all` (`src/devops_cli/infra/drift.py`), resolve each eligible repo inside `with repo_scope(entry.repo):`: if `resolve_target` raises `InfraRepoNotFoundError` and `dry_run` is `False`, call `clone_repo(f"https://github.com/{repo_ref.display}.git", dest, depth=1)` and construct the `OnboardTarget`; catch `DevOpsCLIError` from clone failure, append `<repo>: <error>` lines, set `any_failure = True`, and continue the loop.
- Keep `run_drift` / `run_drift_all` returning `2` when drift is detected and map `exit_code == 2` to `0` at the CLI boundary (`commands/infra.py`) when `detailed_exitcode` is `False`.

## Rejected alternatives

- Mapping exit code `2` to `0` inside a shell wrapper in `workflowtemplate-infra-drift.yaml`: hides CLI semantics in YAML and differs from `tofu plan -detailed-exitcode`.
- Duplicating clone subprocess calls in `drift.py` instead of extending `clone_repo`: violates helper reuse and host-key handling in `operations.py`.
