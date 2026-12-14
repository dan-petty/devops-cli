## Tasks
- [x] Add `pr.merge.agent_repositories` setting with empty default and `owner/name` validation.
- [x] Implement policy, head-commit, review-comment, checks, `--auto`, and `--dry-run` guards in `src/devops_cli/github/pr_merge.py` and `src/devops_cli/commands/pr.py`.
- [x] Remove `typed: merge` rows from `src/devops_cli/core/usage_hints.yaml` and update `tests/core/test_usage_hints.py`.
- [x] Add ADR 0074 superseding ADR 0037 and update all live citations and `docs/adr/README.md`.
- [x] Update `AGENTS.md`, `SECURITY.md`, `docs/SDLC.md`, and regenerate `docs/CLI_REFERENCE.md`.
- [x] Verify `pytest`, `ruff`, `mypy`, `devops docs check`, and `devops openspec validate --all --strict`.
