# Tasks: Daily Gateway Failure Rollup (#8624)

- [x] Register `gateway-failures` content kind in `src/devops_cli/store/kinds.py`
- [x] Implement `src/devops_cli/ai/gateway_rollup.py` with PromQL split, empty-split guard, and JSON store writer
- [x] Add `devops ai gateway rollup` subcommand in `src/devops_cli/commands/ai_gateway.py` and regenerate CLI docs
- [x] Add `docs/runbooks/gateway-rollup.md` naming `schedule=15 1 * * *` and `store=s3://reports-private/gateway-failures/`
- [x] Add offline tests in `tests/monitoring/` and `tests/store/`
