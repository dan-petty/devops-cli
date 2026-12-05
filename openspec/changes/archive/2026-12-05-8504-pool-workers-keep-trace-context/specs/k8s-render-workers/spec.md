## ADDED Requirements

### Requirement: A failed render stops the queued renders
The renders of `collect_image_pins`, `write_application_renders` and `build_catalog` SHALL stop at the first failure: the first render that fails SHALL cancel each render that has not started, and its error SHALL be raised. This holds also while an earlier render in input order still runs.

#### Scenario: A render fails while an earlier render runs
- **WHEN** 10 Applications render in 2 workers, render 0 holds its worker, and render 1 fails
- **THEN** the call raises the error of render 1, and the last Application is never rendered
