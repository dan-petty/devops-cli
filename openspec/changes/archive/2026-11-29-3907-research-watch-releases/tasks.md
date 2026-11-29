# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/research/test_releases.py` and `tests/research/test_sweep.py` covering Renovate report parsing, `eol` watch field validation, `endoflife.date` API v1 EOL detection, `"no source"` handling, `max_requests_per_sweep` cap, host restriction, `devops research releases --json/--format yaml/--dry-run`, and EOL low-severity sweep actionability
  - Verification: `$ .venv/bin/pytest -q tests/research/test_releases.py tests/research/test_sweep.py`
- [x] 1.2 Implement `eol` field in `src/devops_cli/research/watch.py`, `max_requests_per_sweep` in `defaults.py`/`settings.py`, release models in `models.py`, Renovate + `endoflife.date` collector in `releases.py`, sweep EOL actionability in `sweep.py`, `devops research releases` CLI command, and egress/client tests
  - Verification: `$ .venv/bin/pytest -q tests/research/ tests/http/test_http_egress.py tests/security/test_vulnerability_lookup.py`

## 2. Documents

- [x] 2.1 Regenerate CLI/config/env/MCP docs with `devops docs generate --sync-readme` and run CI gates
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,startup-imports,test-tree`
