# Design

## Decisions

- Set the mode in the 2 ConfigMaps of the repository. Argo CD applies them.
- Keep the 90% rule and the cap of 3 creates for each repository.

## Rejected alternatives

- A live `kubectl patch` of the ConfigMap. A live configuration change goes through git.
- A new wording of `openspec/specs/research-inventory/spec.md:68` to hide the 1 known false finding. The requirement is correct.
