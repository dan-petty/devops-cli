## ADDED Requirements

### Requirement: Explain names the open onboarding issue for missing dependencies
When `explain_item` evaluates an item left out by `stage` due to missing `openspec/config.yaml`, `Explanation` and `render_explanation` SHALL name the repository's open onboarding issue holding `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`.

#### Scenario: Stage holds an item while an open onboarding issue exists
- **WHEN** `explain_item` and `render_explanation` run on a fake store where `openspec/config.yaml` is missing and an open issue carries `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`
- **THEN** `Explanation.onboarding_issue` equals that issue number and the rendered explanation includes `#{number}`.
