# Spec Delta

## MODIFIED Requirements

### Requirement: Onboard row runs for each managed repository
The Service SHALL provide an `onboard` row in `NO_MODEL_ROWS` (`needs_clone=False`) that runs `service_onboard` for a managed repository, and `run_onboard_managed_repos` SHALL run the check pass once for each repository in `service.repos`.

#### Scenario: A round with two managed repositories
- **WHEN** `run_onboard_managed_repos` runs with `service.repos` set to two repositories over the HTTP and process fakes
- **THEN** it runs once per repository and returns one `OnboardServiceResult` for each repository.
