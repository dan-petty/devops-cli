# Design

## Decisions
- One module lock in `_render`. The lanes of the Service are threads of one process.

## Rejected alternatives
- A `COPIER_CACHE_DIR` for each render: it clones the template for each repository.
- A file lock across processes: one Service pod renders at a time (the rows Lease, also while a rollout shares the home volume), and the CronJob `repos-drift` has its own home.
