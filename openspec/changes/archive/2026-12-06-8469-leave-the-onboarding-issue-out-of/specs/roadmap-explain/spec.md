## MODIFIED Requirements

### Requirement: Explain names the open onboarding issue for missing dependencies
When `explain_item` evaluates an item left out by `stage` due to missing `openspec/config.yaml`, `Explanation` and `render_explanation` SHALL name the repository's open onboarding issue: the open issue whose body starts, after the leading whitespace, with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`, the text `<!-- devops roadmap onboard -->`. The finder SHALL apply the start-of-body test that the roadmap listing applies, and SHALL name no issue whose body holds the marker after other text.

#### Scenario: Stage holds an item while an open onboarding issue exists
- **WHEN** `explain_item` and `render_explanation` run on a fake store where `openspec/config.yaml` is missing and an open issue carries `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` at the start of its body
- **THEN** `Explanation.onboarding_issue` equals that issue number and the rendered explanation includes `#{number}`.

#### Scenario: The only issue that holds the marker quotes it
- **WHEN** `explain_item` and `render_explanation` run on a fake store where `openspec/config.yaml` is missing and the only open issue holds `CONST_ROADMAP_ONBOARD_ISSUE_MARKER` after other text
- **THEN** `Explanation.onboarding_issue` is `None` and the rendered explanation names no onboarding issue
