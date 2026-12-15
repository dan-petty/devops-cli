## MODIFIED Requirements

### Requirement: One transaction for each item
The step SHALL write the keys of one item in one MULTI/EXEC transaction that watches the item key, with no `brain-events` stream entry.

#### Scenario: One item, one transaction
- **WHEN** the sync writes the keys of one changed item with a tool and two references
- **THEN** the fake Valkey records one MULTI/EXEC that holds the item hash, the tool hash, and the two reference hashes, each with its `EXPIRE`, and zero `XADD` commands
