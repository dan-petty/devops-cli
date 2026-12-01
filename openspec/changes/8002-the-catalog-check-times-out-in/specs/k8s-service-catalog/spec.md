## ADDED Requirements

### Requirement: The render pools follow the worker count
The catalog build and the Application path renderer MUST use `render_worker_count()` as the `max_workers` value of their thread pools. The modules `devops_cli.k8s.catalog` and `devops_cli.k8s.app_render` MUST NOT define a fixed `_WORKERS` constant.

#### Scenario: Catalog pool size
- **WHEN** The test patches `devops_cli.k8s.catalog.render_worker_count` to return 2, patches `ThreadPoolExecutor` in the same module, and runs `build_catalog` with a fake environment that has one application.
- **THEN** The fake `ThreadPoolExecutor` records `max_workers=2`.

#### Scenario: App render pool size
- **WHEN** The test patches `devops_cli.k8s.app_render.render_worker_count` to return 2, patches `ThreadPoolExecutor` in the same module, and runs `write_path_renders`.
- **THEN** The fake `ThreadPoolExecutor` records `max_workers=2`.
