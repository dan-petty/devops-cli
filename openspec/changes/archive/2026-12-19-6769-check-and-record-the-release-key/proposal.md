# Proposal: #6769

## Why
Row 6 of `devops repos onboard` seals a release key without a check. A wrong file shows only when the next release run fails. Nothing records which key of the App belongs to which repository.

## What Changes
- Before a confirmed seal, row 6 reads `RELEASE_APP_CLIENT_ID` of the environment, signs a JWT with the key, and needs `GET /app` to answer with the same client ID and the App to be installed on the repository. A fault gives `failed` and no write.
- After the seal, row 6 sets `RELEASE_APP_KEY_FINGERPRINT` to `SHA256:` and the base64 of the SHA-256 of the DER public key.
- `docs/repos/onboard.md` describes the check, the variable and one key for each repository.

## Capabilities
- `onboard-release-key-check` (new).

## Impact
Only the row 6 path that seals a key.

## Feasibility
`app_jwt`, `app_get_page` and `repository_installed` exist in `src/devops_cli/github/app_installation.py`. The `cryptography` library gives the DER public key.

## Existing Tool Considered
gidgethub through `app_jwt`, and `cryptography`. No new dependency.
