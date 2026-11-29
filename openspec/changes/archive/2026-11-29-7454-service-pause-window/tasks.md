# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `pause --until`, missing `--until` usage error, Service poll launch gate and logging, `resume`, TTL expiry, and `/api/v1/status`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/roadmap/test_roadmap_pause.py -q`
- [x] 1.2 Implement `src/devops_cli/roadmap/pause.py`, CLI commands `pause` and `resume`, Service poll context and launch guards, and `pause.until` on `GET /api/v1/status`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/roadmap/test_roadmap_pause.py tests/commands/test_roadmap_split.py tests/server/test_server.py tests/server/test_server_service.py -q`

## 2. Documents

- [x] 2.1 Regenerate CLI/architecture docs and verify static, OpenSpec, and test-tree gates.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,test-tree`
