# Design

## Decisions
New value = (7-day maximum + current value) / 2, rounded up. The Valkey limit is 171Mi, not 142Mi: `maxmemory` is 128mb in `valkey.conf`, and the limit must stay at or above 4/3 of it. `roadmap-service` keeps its size because an OOM kill in the last 30 days shows that the 7-day maximum is too low.

## Rejected alternatives
A Valkey limit of 142Mi: rejected, it is below 4/3 of `maxmemory`.
