# Spec Delta

## ADDED Requirements

### Requirement: Explain names the reason that an issue is no item

`devops roadmap explain <issue>` SHALL give the first reason that the issue is no item, in this order: the issue does not exist or is a pull request; its author is in `roadmap.skip_authors`; it is the onboarding issue; it has no Priority label. The heading SHALL hold the issue title when the issue exists.

#### Scenario: An onboarding issue with a Priority label

- **WHEN** a test in `tests/roadmap/test_roadmap_explain.py` explains an open issue with a Priority label whose body starts with `CONST_ROADMAP_ONBOARD_ISSUE_MARKER`
- **THEN** each job verdict gives the onboarding reason, the explanation title holds the issue title, and `uv run pytest tests/roadmap/test_roadmap_explain.py -q` passes

#### Scenario: An issue of a skipped author

- **WHEN** a test in the same file explains an open issue with a Priority label whose author is in `roadmap.skip_authors`
- **THEN** each job verdict gives the skipped-author reason, and `uv run pytest tests/roadmap/test_roadmap_explain.py -q` passes

#### Scenario: The onboarding reason names the close rule

- **WHEN** the explanation gives the onboarding reason
- **THEN** the text says that the issue is the onboarding status record of the Service and that the onboard row closes it when no row needs an action and no person step or agent step is open
