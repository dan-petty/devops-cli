# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test: preview mode with an empty `service.repos` starts and is ready, and the empty list stays refused outside preview
  - Verification: `$ uv run pytest tests/service/test_preview_mode.py`
- [x] 1.2 Move the preview return of `validate_service_mode` before the `service.repos` check
  - Verification: `$ uv run pytest tests/service/test_preview_mode.py`

## Workflow follow-up

- Pending an agent: apply `kustomize build k8s/preview` with a released Service image that holds this change into a scratch namespace, and post one result comment that says if `deploy/roadmap-service` became Ready.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
