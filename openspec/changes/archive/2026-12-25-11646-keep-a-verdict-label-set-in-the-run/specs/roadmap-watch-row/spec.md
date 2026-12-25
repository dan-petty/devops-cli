# roadmap-watch-row Specification Delta

## ADDED Requirements

### Requirement: A label that is not the recorded verdict has its own stop
When the verdict labels of a green draft are not the label of the recorded verdict of its head, the stop SHALL have the class `verdict_mismatch`. Its comment SHALL name the labels, the recorded verdict and the label that accepts the reviews. This SHALL NOT apply to a draft that holds `verdict/fix-implementation` and whose recorded verdict is needs fix.

#### Scenario: A person set another label than the reviews
- **WHEN** a green delivery draft holds `verdict/fix-implementation`, and the record of its head says mergeable
- **THEN** the item is Blocked with one stop comment that names `verdict/fix-implementation`, `mergeable` and `verdict/mergeable`, and the class is `verdict_mismatch`, not `no_change_in_fix`

#### Scenario: No fix round is left
- **WHEN** a green delivery draft holds `verdict/fix-implementation`, alone or with a second verdict label, the record of its head says needs fix, and no fix round is left
- **THEN** the stop has the class of its last fix round, or `no_change_in_fix`, and not `verdict_mismatch`
