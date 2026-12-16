## ADDED Requirements

### Requirement: Start with no managed repository in preview
The roadmap Service SHALL start with an empty `service.repos` list when `service.preview` is true. The Service MUST refuse an empty `service.repos` list when `service.preview` is false.

#### Scenario: Preview settings with an empty repos list
- **WHEN** a test runs the start check with `service.preview` true and `service.repos` empty, builds the app, and requests `/healthz` and `/readyz`
- **THEN** each response status is 200, as `tests/service/test_preview_mode.py` asserts

#### Scenario: Empty repos list outside preview
- **WHEN** a test runs the start check with `service.preview` false and `service.repos` empty
- **THEN** the start check raises the settings error that names `service.repos`, as `tests/service/test_preview_mode.py` asserts
