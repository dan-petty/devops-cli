## REMOVED Requirements

### Requirement: A release is published only after its images are tagged
**Reason**: One failed image job left a draft release that nothing removed (#10831).
**Migration**: A consumer of the images moves the release pin and the image pins in one change and checks that they agree.

## ADDED Requirements

### Requirement: The publication waits for no image job
The job `Publish / Upload Release Assets` SHALL need only the job `Publish / Guard the Published Version`. A failed image job SHALL NOT leave the release a draft.

#### Scenario: A failed image job
- **WHEN** an image job of the `Release` run of a release merge fails and the upload passes
- **THEN** the live check `devops gh api repos/dan-petty/devops-cli/releases/tags/<tag> --jq .draft` gives `false`

#### Scenario: The job graph
- **WHEN** a maintainer runs `uv run pytest tests/invariants/test_workflow_contracts.py`
- **THEN** the tests pass
