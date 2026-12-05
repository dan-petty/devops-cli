## REMOVED Requirements

### Requirement: A Service row runs the job
**Reason**: Moved `retitle` rule checks out of `MODEL_ROWS` into a deterministic status-lane sweep step and moved title rewriting into intake (#5507).

### Requirement: The row is due by its interval
**Reason**: Removed the 61-minute `DEFAULT_ROADMAP_RETITLE_INTERVAL_MINUTES` interval; the step now runs on the status lane without a model call (#5507).

### Requirement: The row plans and applies the retitle job
**Reason**: `retitle` no longer runs `plan_retitle` / `apply_retitle` with a standalone model (#5507).

### Requirement: Stub table omits the row unless asked
**Reason**: Removed `include_retitle` from `build_stub_table` (#5507).

## ADDED Requirements

### Requirement: Rule faults
The `retitle` sweep step SHALL evaluate open items against title-length (`title_length`), unlisted-type (`unlisted_type`), and `.github/ISSUE_TEMPLATE/` required-section (`missing_section:<label>`) rules with no model call and no pod, SHALL record `retitle.fault` for items breaking rules, SHALL clear `retitle.fault` when clean, SHALL write `retitle.skipped` on person-edited titles (#4620), and SHALL log `fault`, `clear`, or `skipped` under `RoadmapJob.RETITLE`.

#### Scenario: Table of rule cases
- **WHEN** `run_retitle_step` evaluates items with an over-60-character summary, an unlisted type, a missing required issue-form section, and a valid item
- **THEN** the first three receive `retitle.fault` naming each broken rule and the fourth receives no fault

### Requirement: Intake rewrites title faults
Intake SHALL include `retitle_fault` on triage requests when title rules are marked in `retitle.fault`, SHALL apply `corrected_title` and validated `title_summary` to both candidates and open placed items with title faults, SHALL clear `retitle.fault`, and SHALL emit `devops_cli_roadmap_retitle_fixes_total` and `devops_cli_roadmap_retitle_fix_lag_seconds`.

#### Scenario: Title rewrite during intake
- **WHEN** `plan_intake` and `apply_intake` process a candidate and a placed item with title-rule `retitle.fault` marks alongside a body-only fault item and a clean item
- **THEN** only the two title-faulted items receive rewritten titles and cleared `retitle.fault` marks, and the fixes counter increments by 2

### Requirement: Status-lane row and zero-request dry run
`NO_MODEL_ROWS` SHALL include `retitle`, `MODEL_ROWS` SHALL omit `retitle`, `devops roadmap retitle` SHALL be removed with no shim, `ai.tasks.retitle` SHALL be rejected by configuration loading, and `devops roadmap step retitle --dry-run` SHALL send 0 requests and emit one JSON result line.

#### Scenario: Dry run and command removal
- **WHEN** `devops roadmap step retitle --dry-run` runs and `devops roadmap retitle --help` is invoked
- **THEN** `--dry-run` sends 0 GitHub or model requests and `devops roadmap retitle --help` exits non-zero
