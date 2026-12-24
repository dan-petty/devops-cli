# mcp-tool-secrets Specification

## REMOVED Requirements

### Requirement: The sign tool takes the OIDC token as a keyring reference only
**Reason**: The MCP tool `docker_sign` and its command `devops docker sign` *(example)* are removed (#11427). No other tool takes a `keyring:<name>` reference.
**Migration**: None. The release signs its images with `actions/attest`, and `gh attestation verify` checks them.
