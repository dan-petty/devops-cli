## MODIFIED Requirements

### Requirement: MCP server image gate
The `mcp-server` image SHALL pass the vulnerability gate, which fails on a CRITICAL finding that has a fix, and its unpacked layers SHALL stay at or below 3,000,000,000 bytes. A HIGH finding SHALL stay in the report of the scan.

#### Scenario: Image gate passes
- **WHEN** CI builds the `mcp-server` image.
- **THEN** the gate of `trivy image` for CRITICAL findings exits 0 and the sizes of `docker history` add up to at most 3,000,000,000 bytes.
