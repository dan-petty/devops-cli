# Spec Delta

## REMOVED Requirements

### Requirement: The page module is deleted
**Reason**: The requirement holds only the absence of a deleted module. A module with another name passes the check.
**Migration**: None. The requirement "Pagination passes to gh" keeps the behavior.

### Requirement: The custom cache option is gone
**Reason**: It demanded the absence of a deleted option. `devops gh api` gives each option that it does not know to `gh`, which refuses it. So the check of the help text finds no fault of the product.
**Migration**: None. The requirement "Cache duration passes to gh" keeps the behavior.
