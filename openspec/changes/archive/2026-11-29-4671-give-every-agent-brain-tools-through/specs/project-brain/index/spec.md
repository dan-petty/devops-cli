## ADDED Requirements

### Requirement: A reader reads one item entry with its reference URLs
The brain index SHALL read one entry whole, with its verdict, the time of its check, its state, the canonical id of its tool, the URLs of its references and the ids that it used, and SHALL give no entry for a hash of another schema.

#### Scenario: Read one entry with its references
- **WHEN** A test writes an entry with two references to a fake tier and reads it with `held_entry`.
- **THEN** The read gives the verdict, the time of the check, the canonical id of the tool and the two reference URLs.
