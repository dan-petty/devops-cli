# k8s-service-catalog Delta Specification

## REMOVED Requirements

### Requirement: The render pools follow the worker count
**Reason**: `write_path_renders` in `devops_cli.k8s.app_render` is unused after PR #7777 moved `devops k8s lint` to `write_application_renders` and is deleted (#7907).
**Migration**: See the added requirement "The catalog render pool follows the worker count".

## ADDED Requirements

### Requirement: The catalog render pool follows the worker count
The catalog build MUST use `render_worker_count()` as the `max_workers` value of its thread pool.

#### Scenario: Catalog pool size
- **WHEN** The test patches `devops_cli.k8s.catalog.render_worker_count` to return 2, records the size of the thread pool of the module, and runs `build_catalog` with a fake environment that has one application.
- **THEN** The recorded size is 2.
