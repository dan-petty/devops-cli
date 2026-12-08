## MODIFIED Requirements

### Requirement: Genuine path rejection precedes inventory while own repository gives in-use
The verdict check SHALL return `in-use` for the item's own repository first, SHALL confirm precise ADR rejections before testing the inventory, and SHALL then test the inventory.

#### Scenario: Own repository is in-use even when an ADR is cited
- **WHEN** `validate_reply` checks an item in `<owner>/devops-cli` with ADR 0014 cited for `https://github.com/<owner>/devops-cli`
- **THEN** the verdict is `in-use`

#### Scenario: Genuine ADR 0061 rejection stays ahead of inventory
- **WHEN** `validate_reply` checks an item with ADR 0061 cited for `bubblewrap` and an inventory containing `bubblewrap`
- **THEN** the verdict is `rejected`
