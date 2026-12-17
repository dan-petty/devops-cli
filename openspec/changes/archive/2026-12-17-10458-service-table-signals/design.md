# Design

## Decisions

`pods` is a PromQL pattern of pod names. It can name `$workload`. It holds no quote and no
backslash, because it goes into a PromQL string. A spec with `variables` cannot set it.

## Rejected alternatives

- Leave out the saturation and capacity panels: the runner Jobs have the data, and it sizes them.
- A new kind for runner Jobs: the pattern holds the row names of the Service, which change.
