## MODIFIED Requirements

### Requirement: Every text tool output is masked and bounded

Every MCP tool that returns text SHALL send its output through the secret masker and then the output bound. The output SHALL hold no secret that the masker recognizes. On the stdio server and on the endpoint of each job role it SHALL have at most 4000 characters. The four hand-written text tools (`k8s_tempo_info`, `security_intel_package`, `security_intel_network` and `scan_uv_audit`) SHALL use the same path as the generated tools.

#### Scenario: A hand-written tool returns a secret

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` replaces `scan_osv`, `check_threat_intel` and `scan_uv_audit` in `devops_cli.ai.tools.builtin_tools` with stubs that return a GitHub token, and calls `security_intel_package("requests", "2.0.0", "PyPI")`, `security_intel_network("192.0.2.1")` and `scan_uv_audit(".")`
- **THEN** the returned text of each tool does not hold the token

#### Scenario: A hand-written tool output goes through the mask

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` replaces `devops_cli.security.sanitizer.mask_secrets` with a stub that returns a fixed text, replaces the three stubs of the scenario above, and calls `k8s_tempo_info()`, `security_intel_package("requests", "2.0.0", "PyPI")`, `security_intel_network("192.0.2.1")` and `scan_uv_audit(".")`
- **THEN** each tool returns the fixed text

#### Scenario: A job role after a call of the brain role

- **WHEN** a test calls `brain_search` of the brain role with an answer above 4000 characters, and then the same tool of each job role and of the stdio server
- **THEN** each answer after the first one has at most 4000 characters and names the number of the dropped records
