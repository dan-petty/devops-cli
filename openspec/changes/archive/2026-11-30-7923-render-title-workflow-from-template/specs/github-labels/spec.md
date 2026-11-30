# github-labels Specification Delta

## REMOVED Requirements

### Requirement: Removed labels in the label file
**Reason**: The repository template renders `.github/labels.yml` from the Copier answers, and the render holds no `removed` list.
**Migration**: The label sync still deletes each label of the `removed` list of a labels file that holds one. For the ten names of the old list, a person deletes each label with `devops gh api`.
