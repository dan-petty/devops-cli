# Design

## Decisions
- Preview mode returns from `validate_service_mode` before the `service.repos` check. The preview branch of `ServiceManager.start` sets ready and returns, so no worker, poll or row runs for a repository.
- The test sets the `service` values of the preview stack in code. It reads no manifest, because no test asserts a value of a manifest or a config file (`openspec/config.yaml`, specs rules).

## Rejected alternatives
- Name one repository in `k8s/preview/configmap.yaml`. Preview mode runs no round (`ServiceManager.start` in `src/devops_cli/server/service.py`), so the name would have no use, and each other preview deployment with an empty list would still exit 1.
