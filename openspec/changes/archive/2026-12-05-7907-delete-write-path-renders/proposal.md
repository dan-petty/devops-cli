# Proposal: #7907

## Why

`write_path_renders` in `src/devops_cli/k8s/app_render.py` has no caller: PR #7777 moved `devops k8s lint` to `write_application_renders` in `src/devops_cli/k8s/image_pins.py`. Its module docstring still describes `write_path_renders` as the `kube-linter` build input, and four constants/tests keep dead code alive.

## What Changes

- Delete `write_path_renders`, `_RENDERS_DIR`, `_SOURCES_DIR`, and all unused imports from `src/devops_cli/k8s/app_render.py`.
- Set `__all__ = ["path_source_folder", "render_path_source"]` and update the module docstring of `src/devops_cli/k8s/app_render.py` to describe `path_source_folder`, `render_path_source`, and `devops_cli.k8s.image_pins.write_application_renders` without naming `write_path_renders` or `kube-linter`.
- Rewrite `tests/k8s/test_app_render.py` to test `path_source_folder` and `render_path_source` directly, keeping `test_a_path_out_of_the_folder_of_its_repository_is_not_built`, and verifying exports, removed constants, and module docstring.
- Update `openspec/specs/k8s-service-catalog/spec.md` to remove the `write_path_renders` pool-size clause.

## Capabilities

### Modified Capabilities

- `k8s-service-catalog`: remove the deleted `write_path_renders` pool-size requirement clause and scenario.

## Impact

- Removes unused rendering code and keeps the `#6681` outside-repository path guard under `path_source_folder`.
- Keeps `devops_cli.k8s.image_pins` and `devops_cli.commands.k8s.stack_lifecycle` unaffected.

## Feasibility

- Verified `git grep -n write_path_renders -- src tests` matches only `src/devops_cli/k8s/app_render.py` and `tests/k8s/test_app_render.py`.
- Verified `image_pins.py` (`path_source_folder`, `render_path_source`), `service_rows.py` (`path_source_folder`), and `stack_lifecycle.py` (`path_source_folder`) still call the two remaining helpers.

## Existing Tool Considered

None needed for removing dead functions; `ruff check --select F401` and `pytest tests/k8s/test_app_render.py` verify cleanup with zero new code cost.
