# Spec Delta

## REMOVED Requirements

### Requirement: One Wilson implementation
**Reason**: The check reads the source text for a function name. A second function with another name passes, and a correct move of the function fails.
**Migration**: The requirement "Wilson fix rate" holds the interval of 22 fixes in 25 attempts.
