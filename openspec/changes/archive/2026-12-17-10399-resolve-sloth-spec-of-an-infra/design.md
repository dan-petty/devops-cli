# Design

## Decisions

- The spec comes from the running release. The generator of the pinned release already gives the template, so its specs belong to the same release.
- Only a path under `k8s/devops/monitoring/slos` reads the shipped specs, so a wrong path of another folder still fails.
- An editable install holds no `devops_cli/data/slos`, so it reads the folder of its checkout.

## Rejected alternatives

- A fetch of the product at the `targetRevision` of Application `devops`: it adds a network read and a dry-run plan to the generator, for a value that the running release already holds.
- A copy of the specs in the infra repository: two sources of one objective.
