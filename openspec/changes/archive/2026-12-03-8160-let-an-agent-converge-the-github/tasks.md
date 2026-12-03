# Tasks

## 1. The command

Kind: feature. Reads: `.data/agent/243-owner-steps.sh`, `src/devops_cli/tf/access.py`, `src/devops_cli/github/api_guard.py`. Changes: `src/devops_cli/tf/converge.py`, `src/devops_cli/tf/analysis.py`, `src/devops_cli/commands/tf.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/exceptions/tf.py`, `src/devops_cli/exceptions/__init__.py`, `src/devops_cli/lang/en/errors.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, `tests/tf/test_converge.py`.

- [x] 1.1 Write `tests/tf/test_converge.py` first: the counts parser, the counts rule, the move (order, backup, idempotent skip, incomplete `quality`), each refusal, each pass condition, the order of the steps, the dry run, and the guards that stay
  - Verification: `$ uv run devops ci test tests/tf/test_converge.py` fails before the implementation with an import error, and passes after it
- [x] 1.2 Add `devops tf converge <root>` and `src/devops_cli/tf/converge.py`
  - Verification: `$ uv run devops ci test tests/tf tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/github/test_gh_api_agent_guard.py` passes
- [x] 1.3 Close the review defects of the first draft: check the exit code of `git fetch`, accept only an origin on `github.com`, compare `before` and `after` of the allowed change, require a `quality` in force with the conditions of `main`, count an ignored file as dirt, keep the backup outside every checkout, refuse a plan text with no `format_version`, state that the move stays done after a later stop, and test a half-failed run
  - Verification: `$ uv run devops ci test tests/tf/test_converge.py` passes, and each of these tests fails against the first draft

## 2. Documents

Changes: `docs/adr/0041-opentofu-holds-the-repository-settings.md`, `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`, `docs/adr/README.md`, `AGENTS.md`, `SECURITY.md`, `docs/commands/tf.md`, `docs/CLI_REFERENCE.md`, `docs/ERRORS.md`.

- [x] 2.1 Add ADR 0046, which amends ADR 0041 (a status line and `amended-by` in ADR 0041), the exception to AGENTS.md (within `CONST_AGENTS_MD_MAX_CHARS`) and SECURITY.md, and regenerate the command reference
  - Verification: `$ uv run devops docs check` and `$ uv run devops ci test tests/invariants/test_agents_md.py` pass
