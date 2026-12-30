# Spec Delta

## REMOVED Requirements

### Requirement: The repository and token build hold no Homepage bundle
**Reason**: The files are deleted, and no program reads their names. Only a person who adds the bundle again makes the check fail.
**Migration**: The requirement "CI compares the committed token outputs with the build" finds each output that no config writes.

## MODIFIED Requirements

### Requirement: Hosted UI inventory omits a service with no bundle
The design package SHALL list only `argocd` and `gitea` as hosted UIs. `hosted_css` SHALL raise `ValidationError` for every other service name, including `homepage`.

#### Scenario: The hosted UI inventory lists two services
- **WHEN** a caller calls `hosted_css("homepage")`
- **THEN** `hosted_css` raises `ValidationError`, because the inventory holds only `argocd` and `gitea`
