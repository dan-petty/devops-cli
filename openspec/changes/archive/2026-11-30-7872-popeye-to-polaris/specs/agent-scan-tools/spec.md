## REMOVED Requirements

### Requirement: The Popeye tool runs the Popeye adapter over the namespace
**Reason**: Polaris replaces Popeye (#7872).
**Migration**: The added requirement of this change names Polaris.

## ADDED Requirements

### Requirement: The Polaris tool runs the Polaris adapter over the namespace
The agent tool `scan_polaris` SHALL run the Polaris adapter of `devops_cli.security` over the namespace that the agent names, or over every namespace when the agent names none. Polaris SHALL start in a new empty directory, in the sandbox with the network profile `kube-api`. The tool SHALL keep no command line of its own, and SHALL reply as the other agent scan tools reply.

#### Scenario: Polaris finds failed checks in a namespace
- **WHEN** the agent calls `scan_polaris("argocd")`, and Polaris reports nine failed checks of two resources of `argocd` and checks of one resource of another namespace
- **THEN** Polaris starts in an empty directory with `polaris audit --format json --only-show-failed-tests --log-level error --namespace argocd`, and the reply is `Polaris scan status: ok`, then `Findings (9):`, then one line for each finding
