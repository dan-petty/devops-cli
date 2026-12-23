# Design

## Decisions
Remove the promise. The area verdict stays a decision of ADR 0071, and this change does not drop it.

## Rejected alternatives
- **Add a ring store for the digest.** Rejected: the digest already gives the verdict of each near item and the ADRs that reject a tool (`rejected_by` in `src/devops_cli/roadmap/brain_digest.py`), and no reader needs the ring.
