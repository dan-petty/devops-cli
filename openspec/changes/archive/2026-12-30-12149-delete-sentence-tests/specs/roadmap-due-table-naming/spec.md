# Spec Delta

## REMOVED Requirements

### Requirement: Row groups use row-based names without removed lane references
**Reason**: The requirement states that deleted names stay absent from the source, the specs, the documents and a test fixture. Only a correct new use of a word made the test fail.
**Migration**: None. An import of a deleted name fails when the module loads.
