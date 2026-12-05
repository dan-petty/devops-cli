## MODIFIED Requirements

### Requirement: SECURITY.md records trivy-system TCP 443 egress
`SECURITY.md` SHALL hold a TCP 443 egress row from namespace `trivy-system` to `mirror.gcr.io` and the scanned image registries.

#### Scenario: Docs check accepts the egress record
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs and `SECURITY.md` is read
- **THEN** the docs check exits 0 and `SECURITY.md` holds a row naming `trivy-system`, `mirror.gcr.io`, and TCP 443
