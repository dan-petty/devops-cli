# Design

## Decisions
- One module lock in `_render`. The lanes of the Service are threads of one process.

## Rejected alternatives
- A `COPIER_CACHE_DIR` for each render: it clones the template for each repository.
- A file lock across processes: the Service and each CronJob run in their own pod, with their own cache.
