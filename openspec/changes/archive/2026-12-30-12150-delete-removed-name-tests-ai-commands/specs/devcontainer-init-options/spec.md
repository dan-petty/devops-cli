# Spec Delta

## REMOVED Requirements

### Requirement: Init help hides removed options
**Reason**: Click writes the help from the declared options, so a test that searches it for deleted options finds no fault of the product.
**Migration**: None.

### Requirement: Init rejects removed options
**Reason**: The requirement holds only the absence of two options that are gone. Click refuses each unknown option, so a test of a deleted option finds no fault of the product.
**Migration**: None.
