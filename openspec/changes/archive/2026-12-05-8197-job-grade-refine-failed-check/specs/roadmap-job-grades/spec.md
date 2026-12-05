## ADDED Requirements

### Requirement: The grade report counts each refine failed check
For `refine` attempts with `success=false` and `infra=false`, the report SHALL count each `failed_1` value with no cap and render a second `Failed checks:` list beside `Failure classes:`, keeping `top_classes` (including `none`) and `_FIELDS` unchanged.

#### Scenario: Refine failures with class none and form_check
- **WHEN** Loki holds `refine` failure lines (`infra=false`) with `class=none failed_1=missing_source` and `class=form_check failed_1=acceptance_criteria.0.then`
- **THEN** the `refine` row reports `top_classes` containing both `none` and `form_check`, reports `failed_checks` with both `missing_source` and `acceptance_criteria.0.then`, and `render_grade_report` shows `Failed checks:`

### Requirement: Dashboard and documentation show refine failed checks
The dashboard row `Roadmap Job Success` in `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL display `failed_1` counts in a panel starting with `RESULT_LINES`, and `docs/roadmap/job-success.md` SHALL document both the report list and the dashboard panel.

#### Scenario: Dashboard panel query uses RESULT_LINES
- **WHEN** inspecting panel `Refine: failed checks (7 d)` in `k8s/devops/dashboards/roadmap-service-telemetry.json`
- **THEN** its query starts with `RESULT_LINES` and groups by `failed_1`
