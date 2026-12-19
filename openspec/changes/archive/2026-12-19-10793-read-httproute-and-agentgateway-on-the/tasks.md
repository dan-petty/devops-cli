# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the catalog, the review facts and the tunnel default
  - Verification: `$ uv run pytest tests/k8s tests/roadmap/project_review tests/commands/test_cloudflare_commands.py`
- [x] 1.2 Implement the three reads
  - Verification: `$ uv run pytest tests/k8s tests/roadmap/project_review tests/commands/test_cloudflare_commands.py`

## 2. Documents

- [x] 2.1 Change the default of `--service` in `docs/commands/cloudflare.md`
  - Verification: `$ uv run devops docs check`
