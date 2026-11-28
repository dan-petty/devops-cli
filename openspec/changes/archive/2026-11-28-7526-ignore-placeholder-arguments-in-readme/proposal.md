# Proposal: #7526

## Why

In #7526, `devops docs check` fails on `README.md` command examples that contain multi-word angle-bracket placeholders such as `--plan <plan id>`. `_tokenize_command` in `src/devops_cli/docs/markdown_argv_collector.py` splits unquoted whitespace with `shlex.split` before `_argv_token` checks `is_placeholder`, turning `<plan id>` into `<plan` and `id>` and reporting `id>` as an unexpected extra argument. Closes #7526.

## What Changes

- Preserve unquoted `<...>` placeholders containing whitespace as single tokens during command tokenization in `src/devops_cli/docs/markdown_argv_collector.py` so `_argv_token` maps them to `ArgvPlaceholder`.
- Keep quoted `<` and `>` characters literal and keep real extra arguments without angle brackets rejected.
- Add tests in `tests/docs/test_docs_knowledge_base_argv.py` covering `<plan id>`, nested path placeholders, quoted `<`/`>`, nested `k8s/README.md` checks, and real extra arguments.

## Capabilities

### Modified Capabilities

- `docs-command-lines`: Unquoted angle-bracket placeholders containing whitespace are preserved as single `ArgvPlaceholder` tokens, and every `README.md` in the repository tree continues to be checked.

## Impact

- `devops docs check` and the `docs` CI row accept multi-word angle-bracket placeholders such as `<plan id>` in `README.md` and nested `README.md` files across managed repositories.
- Fits in one pull request.

## Feasibility

- Tested `collect_markdown_argv_references` and `describe_unresolved_references` against `dan-petty/homelab` `README.md`: lines 283 and 370 both failed with `unexpected extra argument 'id>' for 'devops infra apply'` on `--plan <plan id>`, while `k8s/README.md` collected 252 command references via `hand_written_documents` (`src/devops_cli/docs/inventory.py:42-48`).
- Verified `tests/docs/test_docs_knowledge_base_argv.py` new tests failed on `origin/main` before the fix.

## Existing Tool Considered

Python standard library `shlex` (`shlex.split`) handles shell quoting and comments in `src/devops_cli/docs/markdown_argv_collector.py:72-81`, but splits unquoted `<plan id>` on spaces. Masking unquoted `<...>` spans before `shlex.split` reuses `shlex` without adding a dependency (~25 lines, ~2k tokens). No internal code is deleted.
