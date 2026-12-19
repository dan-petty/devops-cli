# Design

## Decisions
The template copies the form of `roadmap-intake` with one container. It follows `roadmap-split` for limits and `roadmap-resolve` for the deadline. Egress uses `devops-default-perimeter-egress`, so no policy is added.

## Rejected alternatives
A policy of its own for `roadmap-task`: it would add no access beyond the perimeter policy.
