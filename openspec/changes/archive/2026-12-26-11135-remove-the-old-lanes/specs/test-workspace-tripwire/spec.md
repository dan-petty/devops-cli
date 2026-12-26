## RENAMED Requirements

- FROM: `### Requirement: ACL contract docstring names the start gate`
- TO: `### Requirement: ACL contract docstring names the readers of the sentinel`

## MODIFIED Requirements

### Requirement: ACL contract docstring names the readers of the sentinel

The module docstring of `tests/valkey/test_roadmap_state_acl_contract.py` SHALL state that router
writes and reads the sentinel, and that sweep reads it as a stage or runner Job does at
`require_sentinel`.

#### Scenario: The docstring names no gate

- **WHEN** a reader checks the module docstring of `tests/valkey/test_roadmap_state_acl_contract.py`
- **THEN** the docstring contains `router writes and reads the sentinel`, and names no start gate and
  no release gate
