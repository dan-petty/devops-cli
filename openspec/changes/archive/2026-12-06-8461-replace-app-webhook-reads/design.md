# Design

## Decisions
- Replace `uv run devops gh api app/hook/config` in `docs/CLUSTER.md` with row 12 (`Webhook`) of `uv run devops repos onboard <repo>`, which calls `app_webhook_config` using the Service App JWT (`docs/repos/onboard.md`).
- Replace `uv run devops gh api 'app/hook/deliveries?per_page=100'` in both `docs/CLUSTER.md` and `openspec/specs/roadmap-service-deployment/spec.md` with `uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'`, where no sample above 0 (including an empty result) passes.

## Rejected alternatives
- Adding an App JWT signing mode to `devops gh api`: adds code and maintenance surface for two reads already exposed by `devops repos onboard` row 12 and `devops_cli_service_webhook_delivery_failures`.
