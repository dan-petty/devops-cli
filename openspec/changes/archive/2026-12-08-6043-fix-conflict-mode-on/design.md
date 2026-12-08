# Design

## Decisions
- **Set `roadmap.fix_conflict.mode: "on"` in `k8s/devops/configmap.yaml`**: Applies owner decision D9 of 2026-11-13 (`#5482`) without adding code or extra feature switches. Keep soft cap `2`, hard cap `4`, and token cap `2,000,000` at their code defaults.
- **Person merge after D9 week**: A person merges the pull request on or after 2026-12-12 18:28 UTC (1 week after `v0.297.0` added tier 2 on 2026-12-05 18:28 UTC).

## Rejected alternatives
- **Keeping `plan` default**: Leaves conflicts unresolved and spawns daily dry-run Jobs.
- **Adding a separate `tier2_mode` switch**: Unnecessary code for a 1-week window covered by D9.
