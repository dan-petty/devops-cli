# Spec Delta

## REMOVED Requirements

### Requirement: The module holds no list of the files of the product base
**Reason**: The check compared the names of a module that start with `PRODUCT_` with a copy of three names. Each correct new constant with that prefix broke it, and a list with another name passed it.
**Migration**: None. The requirement "The objects of a chart kind go after the Helm step" keeps the behavior: the deploy applies each object of the build of the product base.
