# Spec Delta

## Purpose

How an MCP tool or resource masks and bounds the text that it returns to a chat client, so a table keeps its column heads and JSON stays valid.

## ADDED Requirements

### Requirement: Every text tool and command resource output is masked and bounded

Every MCP tool that returns text, and every MCP resource whose body is the output of a `devops` command, SHALL send its output through the secret masker and then the output bound. The output SHALL hold no secret that the masker recognizes and SHALL have at most 4000 characters. The four hand-written text tools SHALL use the same path. A resource SHALL send its subscribers the text that it returns.

#### Scenario: A hand-written tool returns a secret

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` replaces `scan_osv`, `check_threat_intel` and the uv audit function of `devops_cli.ai.tools.builtin_tools` with stubs that return a known GitHub token, and calls `security_intel_package`, `security_intel_network` and `scan_uv_audit`
- **THEN** the returned text of each tool does not hold the token and has at most 4000 characters

#### Scenario: A hand-written tool output goes through the mask

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` replaces `devops_cli.security.sanitizer.mask_secrets` with a stub that returns a fixed text, and calls `k8s_tempo_info`, `security_intel_package`, `security_intel_network` and `scan_uv_audit`
- **THEN** each tool returns the stub text

#### Scenario: A resource returns JSON over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` makes the dispatcher fake answer the command of `resource://config/active` with a JSON list of 120 records longer than 4000 characters, and reads the resource
- **THEN** `json.loads` parses the returned text, the `records` list holds fewer than 120 records, and the text that the subscription manager received equals the returned text

### Requirement: JSON over the bound keeps valid JSON

When an output over 4000 characters parses as a JSON list or as a JSON object with a list-valued field, and dropping records from one list brings it to at most 4000 characters, the output bound SHALL return valid JSON. A JSON list SHALL become `records` plus `_meta.dropped`. A JSON object SHALL drop records from the end of its longest list-valued field (the first on a tie), set `_meta.dropped`, and keep its other fields and lists unchanged. JSON that fits SHALL stay unchanged.

#### Scenario: A JSON list over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON list of 120 records whose text is longer than 4000 characters to the output bound
- **THEN** `json.loads` parses the result, the `records` list holds fewer than 120 records, and `_meta.dropped` equals the number of removed records

#### Scenario: A JSON object over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object with a `series` list of 120 records and other fields to the output bound
- **THEN** `json.loads` parses the result, the `series` list holds fewer than 120 records, `_meta.dropped` equals the number of removed records, and the other fields are unchanged

#### Scenario: A JSON object with two lists over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object with a list `a` of about 5000 characters and a list `b` of about 500 characters to the output bound
- **THEN** `json.loads` parses the result, the list `a` holds fewer records than the input, and the list `b` is unchanged

### Requirement: Text over the bound ends at a line boundary

When an output over 4000 characters is not JSON, or is JSON that dropping records from one list cannot bring to at most 4000 characters, the output bound SHALL cut the original text at the last complete line that fits with the truncation note and SHALL append the note. The result SHALL have at most 4000 characters and no partial line. If no complete line fits, the result SHALL be the note alone.

#### Scenario: A text output over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes 200 lines of 40 characters to the output bound
- **THEN** the result ends with the truncation note, each line before the note equals an input line, and the result has at most 4000 characters

#### Scenario: One line over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes one line of 5000 characters to the output bound
- **THEN** the result equals the truncation note

#### Scenario: A JSON object with no list over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object of 120 string fields and no list field, printed with an indent of 2 and longer than 4000 characters, to the output bound
- **THEN** the result ends with the truncation note, each line before the note equals an input line, and the result has at most 4000 characters

#### Scenario: A JSON object with two lists that are each over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object with a list `a` of about 5000 characters and a list `b` of about 4500 characters, printed with an indent of 2, to the output bound
- **THEN** the result ends with the truncation note, each line before the note equals an input line, and the result has at most 4000 characters
