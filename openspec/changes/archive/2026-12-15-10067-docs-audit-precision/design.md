# Design

## Decisions
- Filter excluded Markdown paths in `docs_audit.py` before invoking `rumdl check` (and again in `_groups_from_rumdl`) using built-in frozen/archive defaults plus `.rumdl.toml` / `pyproject.toml` `exclude` globs and general `.pre-commit-config.yaml` `rumdl-check` `exclude` regexes, because `rumdl` checks explicit CLI paths even when excluded in config.
- Keep `missing_path_for_span` from `path_collector.py` as the sole path resolver in `docs_audit_claims.py` and add a lightweight context filter (`_should_skip_path_claim`) for frozen ADRs, globs, OpenSpec scenario blocks, negative/absence clauses, and cross-repo qualifiers.
- Keep `missing-command-claim` checks intact on accepted ADRs when `check_commands=True`.

## Rejected alternatives
- Relying only on `.rumdl.toml` `exclude`: rejected because `docs_audit` passes explicit file arguments to `rumdl check`, and target repositories may define exclusions only in `.pre-commit-config.yaml`.
- Disabling `missing-path-claim` globally: rejected because real missing paths in READMEs, guides, and normative OpenSpec `### Requirement:` statements remain valuable.
