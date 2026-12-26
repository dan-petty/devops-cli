# Design

## The memory use is a peak of the total

The present definition says "peak Service container memory working set over the review window". The peak of the total at one time is the value to compare with the sum of the limits. An inner `max by (pod, container)` alone corrects a restart, and still adds the pods of each rollout.

## Rejected alternatives

- **`sum(max by (pod, container) (max_over_time(...)))`.** It gives about 50,600 MiB on the live server, because 110 pods ran one after the other.
- **A step of `1m`.** The scrape interval is 60 s, so a step of `5m` can miss a short peak. The saturation reads each sample and shows such a peak. The step of the other facts keeps the query small.

## Limit

A sample stays valid for up to 5 minutes after its pod ends, so the total can hold the old and the new pods of a rollout for that time. Both also run at the same time during a rollout.
