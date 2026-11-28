# Design

## Decisions

### Mask unquoted `<...>` placeholders containing whitespace before `shlex.split`

In `src/devops_cli/docs/markdown_argv_collector.py`, add `_mask_angle_placeholders` and `_restore_angle_placeholders` around `shlex.split` (and its `.split()` fallback) in `_tokenize_command`. The regex `_QUOTE_OR_ANGLE_RE` skips escaped characters and single/double quoted strings so quoted `<` and `>` stay literal, and replaces only unquoted `<[^<>'"\n]+>` spans containing whitespace with a unique marker before splitting. After splitting, `_restore_angle_placeholders` restores the original `<...>` span inside each token so `_argv_token` maps `<plan id>`, `ansible/playbooks/<play name>.yaml`, and `[--plan <plan id>]` to `ArgvPlaceholder`.

### Keep `hand_written_documents` for nested `README.md` files

`collect_documented_argv_references` (`src/devops_cli/docs/markdown_argv_collector.py:188-205`) already inspects every Markdown file returned by `hand_written_documents` (`src/devops_cli/docs/inventory.py:42-48`), including `k8s/README.md`. A test in `tests/docs/test_docs_knowledge_base_argv.py` verifies `DocGenerator.check_docs` checks `k8s/README.md` in a temporary tree.

## Rejected alternatives

- **Post-process `shlex.split` tokens to merge `<` and `>`**: After `shlex.split` strips quotes, `"a < b" "c > d"` cannot be distinguished from an unquoted `<plan id>`, which would wrongly merge adjacent quoted strings (`src/devops_cli/docs/markdown_argv_collector.py:78`).
- **List known placeholder names such as `<plan id>`**: Fails on any new multi-word placeholder in documentation (`tests/docs/test_docs_knowledge_base_argv.py`).
