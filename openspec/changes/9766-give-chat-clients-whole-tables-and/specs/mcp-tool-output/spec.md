# Spec Delta

## Purpose

How an MCP tool masks and bounds the text that it returns to a chat client, so a table keeps its column heads and JSON stays valid.

## ADDED Requirements

### Requirement: Every text tool output is masked and bounded

Every MCP tool that returns text SHALL send its output through the secret masker and then the output bound. The output SHALL hold no secret that the secret masker recognizes and SHALL have at most 4000 characters. The hand-written text tools `security_intel_package`, `security_intel_network`, `scan_uv_audit` and `k8s_tempo_info` SHALL use the same path as a generated tool.

#### Scenario: A hand-written tool returns a secret

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` calls each hand-written text tool with a stub result that holds a known GitHub token
- **THEN** the returned text does not hold the token and has at most 4000 characters

#### Scenario: A hand-written tool output goes through the mask

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` replaces the secret masker with a stub and calls each hand-written text tool
- **THEN** each tool returns the stub text

### Requirement: JSON over the bound keeps valid JSON

When a tool output over 4000 characters parses as a JSON list or a JSON object with a list-valued field, and dropping records brings it to at most 4000 characters, the output bound SHALL return valid JSON. A JSON list SHALL become an object with a `records` list and a `_meta` object whose `dropped` value is the number of removed records. A JSON object SHALL keep its other fields, drop records from the end of its list-valued field, and add `_meta.dropped`. JSON that fits SHALL stay unchanged.

#### Scenario: A JSON list over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON list of 120 records whose text is longer than 4000 characters to the output bound
- **THEN** `json.loads` parses the result, the `records` list holds fewer than 120 records, and `_meta.dropped` equals the number of removed records

#### Scenario: A JSON object over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object with a `series` list of 120 records and other fields to the output bound
- **THEN** `json.loads` parses the result, the `series` list holds fewer than 120 records, `_meta.dropped` equals the number of removed records, and the other fields are unchanged

### Requirement: Text over the bound ends at a line boundary

When a tool output over 4000 characters is not JSON, or is JSON that dropping records cannot bring to at most 4000 characters (a scalar, an object with no list-valued field, or an object whose other fields are too large), the output bound SHALL cut it at the last complete line that fits with the truncation note and SHALL append that note. The result SHALL have at most 4000 characters and SHALL hold no partial line. If no complete line fits, the result SHALL be the truncation note alone.

#### Scenario: A text output over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes 200 lines of 40 characters to the output bound
- **THEN** the result ends at a complete line, holds no partial line, and has at most 4000 characters

#### Scenario: A JSON object with no list over the bound

- **WHEN** a test in `tests/ai/mcp/test_mcp_output_bounds.py` passes a JSON object of 120 string fields and no list field, longer than 4000 characters, to the output bound
- **THEN** the result ends at a complete line, holds the truncation note, and has at most 4000 characters
