## ADDED Requirements

### Requirement: The image pin pools follow the worker count
The image pin pools MUST use `render_worker_count()` as their `max_workers` value. The module `devops_cli.k8s.image_pins` MUST NOT define a fixed `_WORKERS` constant.

#### Scenario: Image pin pool size
- **WHEN** The test patches `devops_cli.k8s.image_pins.render_worker_count` to return 2, patches `ThreadPoolExecutor` in the same module, and runs `resolve_image_pins`.
- **THEN** The fake `ThreadPoolExecutor` records `max_workers=2`.

#### Scenario: Fixed constant removed
- **WHEN** The test imports `devops_cli.k8s.catalog`, `devops_cli.k8s.app_render` and `devops_cli.k8s.image_pins`.
- **THEN** The test asserts that no module has an attribute named `_WORKERS`.
