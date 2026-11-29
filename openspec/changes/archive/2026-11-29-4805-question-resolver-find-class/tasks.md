# Tasks

## 1. Question Resolver Engine, Store Keys, and CLI Command
Kind: behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_resolve.py` covering CLI options (`--item`, `--limit`, `--plan`, `--dry-run`), zero-request `--dry-run`, non-mutating `--plan`, selection filters and ordering, seven record causes, five deterministic extraction sources excluding untrusted comments, five-class rule chain with `wake_at`, nine `OWNER_ONLY_CLASSES` citations, owner-decision index (ADR 0038 + dated comments, excluding `OWNER` association alone), `ResolveRecordKey` / marker / `ServiceRow.RESOLVE`, and stop-after-each-write resumability
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/roadmap/test_roadmap_resolve.py`
- [x] 1.2 Add `CONST_ROADMAP_RESOLVE_COMMENT_MARKER`, `COMMENT_JOBS` entry, and `ResolveRecordKey`, implement `src/devops_cli/roadmap/resolve.py`, wire `resolve` into `src/devops_cli/roadmap/request_plan.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap.py`, and `src/devops_cli/lang/en/`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest -q tests/roadmap/test_roadmap_resolve.py tests/roadmap/stores/test_comment_repeat.py tests/invariants/test_dry_run_class_ratchet.py tests/roadmap/test_roadmap_command_help.py`

## 2. Documents and CI Gates
Kind: other

- [x] 2.1 Update `docs/TELEMETRY.md` and `src/devops_cli/telemetry/instruments.py`, regenerate CLI docs with `devops docs generate`, and verify local static gates
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`

## Workflow follow-up
- Defer Kubernetes CronWorkflow and ConfigMap schedule keys to #4809, two-container template to #7280, and census fixture evaluation to #7281.

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`) and confirm live resolve runs after release.
