# Design

## Decisions
- Use PEP 810 `lazy from ... import ...` directly inside the seven package initializers instead of `_ATTR_MAP`, `importlib`, `TYPE_CHECKING`, and `__getattr__`.
- Convert `output/__init__.py`, `models/__init__.py`, `exceptions/__init__.py`, `k8s/__init__.py`, and `commands/config.py` first-party imports to `lazy from`, keeping eager imports only where required at import time (base exception class, Typer app/help/param annotations).
- Leave third-party imports eager as specified in #11112.
- Keep `record_help_request` (`HELP_REQUESTS_TOTAL`) intact on leaf help commands as required by `openspec/specs/command-telemetry/spec.md` (#5450). As measured with `TYPER_USE_RICH=0`, group help (`config --help`) loads 422 modules (< 500) and leaf help (`config show --help`) loads 805 modules (down from 992; OpenTelemetry + `config.settings` account for the remaining ~383 modules).

## Rejected alternatives
- **Suppress `HELP_REQUESTS_TOTAL` on leaf `--help`.** Rejected because `openspec/specs/command-telemetry/spec.md` (#5450) explicitly requires leaf help requests to increment `devops_cli_help_requests_total`.
- **Enable global `-X lazy_imports=all`.** Rejected because it breaks third-party imports such as `prometheus_client` and fails `app(args=['config', 'show', '--help'])`.
