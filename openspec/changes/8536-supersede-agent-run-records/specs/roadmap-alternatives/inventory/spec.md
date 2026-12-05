## REMOVED Requirements

### Requirement: Genuine path rejection precedes inventory while own repository gives in-use
**Reason**: The scenario title names ADR 0018, which ADR 0057 supersedes (#8536). The requirement comes back under a new title with ADR 0057.
**Migration**: The requirement "A genuine ADR rejection precedes inventory while own repository gives in-use" holds the same rules.

## ADDED Requirements

### Requirement: A genuine ADR rejection precedes inventory while own repository gives in-use
The verdict check SHALL return `in-use` for the item's own repository first, SHALL confirm precise ADR rejections before testing the inventory, and SHALL then test the inventory.

#### Scenario: Own repository is in-use even when an ADR is cited
- **WHEN** `validate_reply` checks an item in `<owner>/devops-cli` with ADR 0014 cited for `https://github.com/<owner>/devops-cli`
- **THEN** the verdict is `in-use`

#### Scenario: Genuine ADR 0057 rejection stays ahead of inventory
- **WHEN** `validate_reply` checks an item with ADR 0057 cited for `bubblewrap` and an inventory containing `bubblewrap`
- **THEN** the verdict is `rejected`
