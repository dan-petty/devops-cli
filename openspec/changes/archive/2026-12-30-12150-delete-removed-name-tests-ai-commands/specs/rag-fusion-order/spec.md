# Spec Delta

## REMOVED Requirements

### Requirement: A search result holds its chunk and its score only
**Reason**: The check compared the field names of a model with a copy of the list. Each correct new field broke it.
**Migration**: The requirement "Fusion order is the final order" keeps the order by the fused score.
