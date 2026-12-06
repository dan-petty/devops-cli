## MODIFIED Requirements

### Requirement: Each image attestation names its signer workflow
The build provenance of the `devcontainer` image SHALL name the signer `.github/workflows/publish.yml@refs/heads/main`, and the provenance of the `service`, `runner` and `mcp-server` images SHALL name `.github/workflows/release-image.yml@refs/heads/main`. `RELEASE_CYCLE.md` SHALL name both signers.

#### Scenario: The signer of a released image
- **WHEN** a person reads `devops gh api repos/:owner/:repo/attestations/<digest> --jq '.attestations[0].bundle.verificationMaterial.certificate.rawBytes'` for an image of the first release after the merge and decodes the certificate with `base64 -d | openssl x509 -inform DER -noout -ext subjectAltName`
- **THEN** the subject alternative name is the signer of that image
