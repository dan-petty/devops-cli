# Proposal

## Why

The claims check of the docs-audit step resolves each `devops` command line of the devops-cli clone with the CLI of the runner image: `_audit_span` sends each matching span to `describe_unresolved_references` (`src/devops_cli/roadmap/steps/docs_audit_claims.py:288-303`), and that resolver imports `devops_cli.main` (`src/devops_cli/core/command_resolver.py:435`) and reads `_COMMAND_SPECS` (`:442`). It does not read the clone. When the docs of the clone name an option that the deployed release does not hold, the check reports a false `missing-command-claim` finding. When the clone removes an option that the release still holds, the check misses the stale doc. #9534 records the live case: a runner on v0.337.0 reports `--only` of `devops k8s valkey-roadmap-check` as unknown, because #9495 added the option after v0.337.0.

## What Changes

- Add `check_commands: bool = True` as a keyword-only parameter of `collect_claim_groups` and `_audit_span` in `src/devops_cli/roadmap/steps/docs_audit_claims.py`. When the flag is false, `_audit_span` returns no finding for a code span that starts with `devops` or `uv run devops`.
- Change `_collect_groups` (`src/devops_cli/roadmap/steps/docs_audit.py:671-681`) to compute the existing predicate `(clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()` once and to pass `check_commands=False` to `collect_claim_groups` for that clone. Each other repository keeps the default call.
- Add three tests to `tests/roadmap/steps/test_roadmap_step_docs_audit.py`: a clone that holds `src/devops_cli` gives no `missing-command-claim` with `check_commands=False`; a clone with no `src/devops_cli` still gives one with the default; the docs-audit collection passes the flag only for the clone that holds the CLI.
- The docs-audit plan of devops-cli stops reporting a `missing-command-claim` for a command line that only the clone holds. A consumer observes that change, so the change carries a spec delta.
- No command, option or message changes, so no generated document changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-audit-claims`: the two existing requirements gain the `check_commands` exception, and one ADDED requirement holds the two clone cases.
- `roadmap-docs-audit`: one ADDED requirement holds the call of the claims check with `check_commands=False` for a clone that holds `src/devops_cli`.

## Impact

- Code: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/roadmap/steps/docs_audit.py`.
- Tests: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`.
- No dependency, API, manifest, service or generated document changes. Each other repository keeps the runner resolver. The unclassified guides of devops-cli lose the command check, which #9534 accepts. The summary-text comparison of `_check_stale_docs` is out of scope; issue #9546 covers it.

## Feasibility

The premise holds on the branch at `4ad13437d`, with Python 3.15.3 and devops-cli 0.340.8:

- `inspect.signature(collect_claim_groups)` prints `(repo: str, clone_dir: Path, guide_rel_paths: tuple[str, ...])`; the function has no `check_commands`.
- A fake clone with `src/devops_cli` and the spec span `devops k8s valkey-roadmap-check --not-a-real-option-xyz` gives one `missing-command-claim` finding that names the option as unknown. The same clone with no `src/devops_cli` gives the same finding. The first clone's `src/devops_cli` is empty, so the resolver cannot read it: the finding proves that the resolver uses the running CLI.
- `_DEVOPS_CMD_RE.match("--in-cluster")` gives `None`, and `_DEVOPS_CMD_RE.match("devops k8s valkey-roadmap-check --only x")` matches. The `--in-cluster` span of the issue therefore gives no finding.
- `_collect_groups` already computes `(clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()` at `src/devops_cli/roadmap/steps/docs_audit.py:678` for `_check_stale_docs`, `_check_code_with_no_doc` and `_check_drift`, and calls `collect_claim_groups` at `:677` with no flag.
- PR #9529 is merged at `07750a359` (`git log --oneline -1 07750a359` prints it). `check_documented_argv` (`src/devops_cli/docs/markdown_argv_collector.py:268`) resolves the command lines of the prompt docs, the hand-written docs and `openspec/specs` against the CLI of the same commit, and the hook `docs-check` (`.pre-commit-config.yaml:293`) runs it through `make lint`.
- `openspec/specs/roadmap-state/store/spec.md:24` and `:80` name `--only`, and the CLI of this branch knows it. A runner older than the commit reports it as unknown, which is the live defect of #9534.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue body gives the verdict `none`: it found no open tool that resolves a clone's command lines with that clone's own CLI. The project's own `devops docs check` already covers the command lines of the prompt docs, the hand-written docs and `openspec/specs` in the clone, and CI runs it on each pull request. It does not cover the unclassified guides, and the claims check keeps that part off. The change builds no new tool: about 10 lines of code and 3 test cases, about 8,000 tokens to build and about 1,000 tokens a year to keep and fix, in under 1 hour. It deletes no module and no function; it replaces the inline predicate at `docs_audit.py:678` with the variable `holds_cli`. The change fits one pull request.
