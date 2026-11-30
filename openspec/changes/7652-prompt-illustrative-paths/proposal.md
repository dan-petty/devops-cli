# Proposal

## Why

Issue #7652 is split from #4904. The code-span path rule of `devops docs check` covers hand-written documents only. Prompt documents under `src/devops_cli/ai/tasks/` hold illustrative paths such as `src/app.py:12` and `tests/roadmap/test_feature.py`. These paths are examples and are not tracked files, so the rule cannot run over the prompt class until a document can mark an example. The issue defers the work until the prompts define such a marker. This change defines it and runs the rule over the prompt class. It fits one pull request.

## What Changes

- The code-span path rule runs over the prompt class in addition to the hand-written class.
- A code span followed by the mark `*(example)*` or `_(example)_` is an example. The rule skips it, as it skips a span followed by `*(target)*`.
- The five prompt documents that hold an illustrative path carry the mark: `roadmap_refine_investigation.md`, `roadmap_refine_reply.md`, `roadmap_stage_change.md` and `roadmap_stage_coder.md`.
- A stale, unmarked path in a prompt document is a finding.

The rule's observable output changes (new findings for prompt documents), so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-code-span-paths`: the rule covers the prompt class, and a span followed by the example mark is skipped.

## Impact

- Code: `src/devops_cli/docs/path_collector.py`.
- Prompts: the four files of `src/devops_cli/ai/tasks/` named above.
- Tests: `tests/docs/test_docs_path_collector.py`.
- The change adds no dependency.

## Feasibility

- The rule reads only hand-written documents: `check_documented_paths` called `hand_written_documents(resolved_root)` at origin/main, `src/devops_cli/docs/path_collector.py:247`.
- The prompt class is already listed by the inventory, `CONST_DOCS_CLASS_PROMPT` with the globs `src/devops_cli/ai/tasks/**/*.md` and `src/devops_cli/ai/personas/**/*.md`, and `documents_of_class` returns its files. This is confirmed by reading `src/devops_cli/docs/inventory.py:54-59` and `src/devops_cli/config/constants.py:530-533`.
- The existing mark `*(target)*` is recognised by `_TARGET_MARK_RE` at `path_collector.py:37`, so the example mark uses the same form.
- Running `uv run devops docs check` at origin/main with the rule over the prompt class lists six findings in the four files named above, all of them illustrative paths.

## Existing Tool Considered

No open tool checks code-span paths in Markdown against the git tree with a marker for examples. The rule already exists in this repository, so the change extends it and builds no new checker.
