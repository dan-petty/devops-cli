# release-publication Specification

## ADDED Requirements

### Requirement: One tool signs the images and one tool checks them
`publish.yml` and `release-image.yml` SHALL sign the build provenance of each image with `actions/attest`. `gh attestation verify` SHALL be the check of that signature, and `RELEASE_CYCLE.md` SHALL give its full command. `devops docker` SHALL have no command that signs an image or checks a signature.

#### Scenario: The check of a released image
- **WHEN** a person runs the `gh attestation verify` command of `RELEASE_CYCLE.md` for the `devcontainer` image of the first release after the merge
- **THEN** the command exits 0

#### Scenario: The commands do not exist
- **WHEN** `devops docker sign alpine:latest` *(example)* or `devops docker verify alpine:latest` *(example)* runs
- **THEN** the command exits 2 and says that the command does not exist
