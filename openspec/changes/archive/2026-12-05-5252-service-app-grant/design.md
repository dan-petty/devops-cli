# Design

## Decisions

- Keep the seven Service permission mappings in `SERVICE_PERMISSION_SETS` so `required_installation_permissions` computes the highest-level union directly from data.
- Run `check_installation_grant` inside `create_service_app` when passed from `devops serve --service`, so startup warnings log as JSON after uvicorn configures logging and before any worker mints a token.
- Raise `ConfigurationError` on any read failure, missing permission, or lower grant level, naming the path and HTTP status without the private key.

## Rejected alternatives

- Warn on missing permissions and keep starting: delays failure until a row mints a token.
- Compare permission names without levels: misses read vs write mismatches.
- Check permissions in `validate_service_mode`: runs before `service_log_config` is applied, so extra-grant warnings would not log as JSON.
