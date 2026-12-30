# Spec Delta

## ADDED Requirements

### Requirement: The template pull request merges only through the route pull-merge
`ROUTES` in `src/devops_cli/github/onboard/routes.py` SHALL hold `pull-merge` and no `enablePullRequestAutoMerge` or `mergePullRequest` route while keeping `pull-ready`.

#### Scenario: The merge routes
- **WHEN** a test reads `ROUTES`, the only routes that `RouteWriter` writes through
- **THEN** `pull-merge` takes `gh pr merge <number>`, `pull-ready` names `markPullRequestReadyForReview`, and no route names `enablePullRequestAutoMerge` or `mergePullRequest`

## REMOVED Requirements

### Requirement: Legacy poll helpers and GraphQL merge mutations are removed
**Reason**: One part asked that six deleted names stay absent. A helper with another name passes that check. The routes are behavior.
**Migration**: Replaced by "The template pull request merges only through the route pull-merge".
