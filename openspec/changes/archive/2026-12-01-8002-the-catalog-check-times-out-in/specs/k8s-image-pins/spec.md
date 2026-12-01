## ADDED Requirements

### Requirement: The image pin renders follow the worker count
The functions `write_application_renders` and `collect_image_pins` MUST use `render_worker_count()` as the `max_workers` value of their thread pools. The function `resolve_image_pins` MUST use 8 workers for any CPU count, because each resolve waits on a registry.

#### Scenario: Image pin pool sizes
- **WHEN** The test patches `devops_cli.k8s.image_pins.render_worker_count` to return 2, records the size of each thread pool of the module, and runs `collect_image_pins`, `write_application_renders` and `resolve_image_pins`.
- **THEN** The recorded sizes are 2, 2 and 8.
