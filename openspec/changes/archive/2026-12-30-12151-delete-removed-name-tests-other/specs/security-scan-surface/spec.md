# Spec Delta

## REMOVED Requirements

### Requirement: Suppression module removed
**Reason**: The requirement holds only the absence of a deleted module. A module with another name passes the check.
**Migration**: None. `.trivyignore.yaml` and the ignore file of each scanner hold the accepted findings, and `Scan report keeps findings without a policy` holds the behavior.

### Requirement: Suppress option removed
**Reason**: Click refuses each unknown option, so a test of one removed option finds no fault of the product.
**Migration**: None. Write an accepted finding in the ignore file of its scanner.

### Requirement: Dependency remediator module removed
**Reason**: The requirement holds only the absence of a deleted module. A module with another name passes the check.
**Migration**: None. Renovate updates the dependencies.

### Requirement: Scan fix command removed
**Reason**: Click refuses each unknown command, so a test of one removed command finds no fault of the product.
**Migration**: None. Renovate updates the dependencies.
