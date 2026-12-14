## MODIFIED Requirements

### Requirement: Write path confinement
Every MCP tool that writes a file MUST remove each path parameter from its published schema or SHALL confine it with `PATH_CONFINEMENTS`.

#### Scenario: Unconfined write path
- **WHEN** A tool in the catalogue publishes a write-path parameter that matches `_PATH_PARAM_KEYWORDS`.
- **THEN** The audit fails unless the parameter has a `PATH_CONFINEMENTS` entry.

#### Scenario: Listed write tools publish no write path
- **WHEN** A caller reads the published schema of `scan_sbom`, `scan_aibom`, `tf_apply` or `k8s_create_tls_secret`.
- **THEN** Each path-like write parameter is absent or has a `PATH_CONFINEMENTS` entry.
