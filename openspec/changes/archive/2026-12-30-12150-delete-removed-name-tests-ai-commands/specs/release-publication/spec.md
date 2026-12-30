# Spec Delta

## REMOVED Requirements

### Requirement: One tool signs the images and one tool checks them
**Reason**: It demanded the absence of two commands that are gone. A command with another name passes that check.
**Migration**: The requirement "`actions/attest` signs the images and `gh attestation verify` checks them" keeps the behavior.

## ADDED Requirements

### Requirement: `actions/attest` signs the images and `gh attestation verify` checks them
`publish.yml` and `release-image.yml` SHALL sign the build provenance of each image with `actions/attest`. `gh attestation verify` SHALL be the check of that signature, and `RELEASE_CYCLE.md` SHALL give its full command.

#### Scenario: The check of a released image
- **WHEN** a person runs the `gh attestation verify` command of `RELEASE_CYCLE.md` for the `devcontainer` image of the first release after the merge
- **THEN** the command exits 0
