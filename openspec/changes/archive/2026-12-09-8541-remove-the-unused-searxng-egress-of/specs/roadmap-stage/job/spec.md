# Spec Delta

## REMOVED Requirements

### Requirement: The pod of a stage Job reaches SearXNG
**Reason**: No phase of the stage Job uses SearXNG, and no module of `src/devops_cli/roadmap/stage/` calls a web search, so NetworkPolicy `searxng-stage-clients` gave the pod an egress rule that nothing used (#8541). The requirement `Only the roadmap Service calls the pod` of `searxng-service` keeps the rules that only the pods of the roadmap Service reach SearXNG on TCP 8080 and that a runner Job pod reaches no SearXNG port.
**Migration**: None. The policy is deleted, and no command, Job or document reads this requirement.
