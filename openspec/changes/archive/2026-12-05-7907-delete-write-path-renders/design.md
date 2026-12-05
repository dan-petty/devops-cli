# Design

## Decisions

- Delete `write_path_renders`, `_RENDERS_DIR`, `_SOURCES_DIR`, and all unused imports (`Final`, `ThreadPoolExecutor`, `application_sources`, `normalize_git_url`, `repository_origin`, `discover_argocd_applications`, `EnvironmentTree`, `render_worker_count`) from `src/devops_cli/k8s/app_render.py` without keeping a deprecated alias.
- Keep `test_a_path_out_of_the_folder_of_its_repository_is_not_built` in `tests/k8s/test_app_render.py` calling `path_source_folder` directly so the `#6681` outside-repository path guard stays pinned.
- Update `openspec/specs/k8s-service-catalog/spec.md` so no spec requirement references the deleted `write_path_renders` helper.

## Rejected alternatives

- Keep `write_path_renders` as a deprecated wrapper: rejected because zero callers exist outside `app_render.py` and its unit test.
- Delete `tests/k8s/test_app_render.py` completely: rejected because `test_a_path_out_of_the_folder_of_its_repository_is_not_built` protects `path_source_folder` against path traversal.
