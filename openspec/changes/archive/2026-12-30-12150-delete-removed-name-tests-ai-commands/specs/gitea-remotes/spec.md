# Spec Delta

## REMOVED Requirements

### Requirement: Gitea branch settings defaults
**Reason**: Its scenario compared two defaults with their own literals. Only a correct change of a default makes that check fail.
**Migration**: The requirement "The Gitea sync has default branch patterns" keeps the behavior.

## ADDED Requirements

### Requirement: The Gitea sync has default branch patterns
`gitea.github_branches` SHALL default to `["main"]` and `gitea.extra_checkouts` SHALL default to an empty list.

#### Scenario: A sync with the default branch patterns
- **WHEN** a config file sets no `gitea.github_branches`, the GitHub default branch is `develop`, and `origin` has the branches `develop`, `main` and `topic`
- **THEN** `devops repos sync` covers `develop` and `main`, and leaves `topic` out
