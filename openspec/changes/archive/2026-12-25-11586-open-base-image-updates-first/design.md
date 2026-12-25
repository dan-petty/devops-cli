# Design: #11586

## Decisions

- **Each group rule holds the priority too.** Renovate gives a group the settings of its first update, and the first update of the group `node` can be `.node-version`, which the rule of the Dockerfile does not match.

## Rejected alternatives

- **A higher `prHourlyLimit`.** More pull requests then start CI at the same time, and the order stays wrong when the queue is longer than the limit.
- **A priority for each update that releases.** The packages of the UI bundle then share the first place with the base images, so a base image can wait again.
