# onboard-release-key-check Specification

## Purpose

Row 6 of `devops repos onboard` checks a release key before it seals it, and records its fingerprint.

## Requirements

### Requirement: Row 6 checks the release key
Row 6 SHALL, in a confirmed run, sign a JWT with the key and the variable `RELEASE_APP_CLIENT_ID` of the environment, require `GET /app` to answer with the same client ID, and require the App to be installed on the repository. If the variable is missing or a check fails, the row SHALL be `failed`, name the cause, and write nothing.

#### Scenario: GitHub refuses the key
- **WHEN** `GET /app` answers 401
- **THEN** row 6 is `failed` and sends no write

#### Scenario: The App is not installed
- **WHEN** the installation request answers 404
- **THEN** row 6 is `failed` and sends no write

### Requirement: Row 6 records the fingerprint
After it seals the key, row 6 SHALL set the variable `RELEASE_APP_KEY_FINGERPRINT` to `SHA256:` and the base64 of the SHA-256 of the DER public key.

#### Scenario: A good key
- **WHEN** row 6 seals a good key
- **THEN** the variable holds the fingerprint that the openssl command of the GitHub docs prints for the key
