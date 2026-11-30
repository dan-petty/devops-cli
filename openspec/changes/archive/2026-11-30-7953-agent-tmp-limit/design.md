# Design

## Decisions

- 4Gi: four times the limit that a build passed, and the size of the home volume of the same container.

## Rejected alternatives

- `/tmp` on the run volume: the run folder holds the clone, the venv and the cache and has its own measured limit.
- No size limit: one Job could then fill the disk of its node (#2667).
