## ADDED Requirements

### Requirement: Version-free and floor-checked KB applies_to matching
`src/devops_cli/ai/kb.py` SHALL validate version-free `pkg:`, `tool:`, and `k8s` `applies_to` entries, match unpinned `pkg:` entries whenever the package exists in the locked inventory (reporting `not found in locked inventory` when absent), continue enforcing explicit floors and ceilings, and bundled KB pages SHALL contain no exact minor `.*` wildcard or `==` pin.

#### Scenario: Version-free and floor entries validate and match against uv.lock
- **WHEN** `tests/ai/test_kb.py` validates version-free entries, loads pages against changing `uv.lock` versions and floors, and scans all bundled pages
- **THEN** version-free entries match any locked version while present, missing packages and sub-floor versions report drift, and zero bundled pages contain exact `.*` or `==` pins.
