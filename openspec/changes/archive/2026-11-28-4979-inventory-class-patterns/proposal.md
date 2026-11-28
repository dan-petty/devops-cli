# Proposal: #4979

## Why
`hand_written_documents` in `src/devops_cli/docs/inventory.py` calls `explicit_classes` for every tracked Markdown file, and `explicit_classes` runs `PurePosixPath.full_match` across every glob in `CONST_DOCS_INVENTORY`. Across 9,200+ Markdown files this performs tens of thousands of repeated glob translations and matches (taking ~1.23 s per `hand_written_documents` scan and 6.77 s for `test_docs_cli_generate_and_check`, above the 5.51 s target).

## What Changes
- Replace the per-glob `PurePosixPath.full_match` loop in `src/devops_cli/docs/inventory.py` (`explicit_classes` and `generated_attribute_problems`) with a cached regex compiler keyed by each class's glob tuple using `glob.translate(..., recursive=True, include_hidden=True)`.
- Compile one anchored regular expression per class via `re.compile` and evaluate `pattern.match(path)` at most once per file per class while preserving `CONST_DOCS_INVENTORY` class order.
- Add parity, compilation-count, `PurePosixPath.full_match` forbid, and class-order tests in `tests/docs/test_docs_inventory.py`.

## Capabilities
- Modified: `docs-cli-reference` — compiled per-class inventory glob matching preserving exact class order and parity with `PurePosixPath.full_match`.

## Impact
- Runtime: `src/devops_cli/docs/inventory.py`.
- Tests: `tests/docs/test_docs_inventory.py`.

## Feasibility
Confirmed on `origin/main`:
- Measured baseline `hand_written_documents` takes 1.232 s (`137` files), `check_documented_argv` takes 2.704 s, and `test_docs_cli_generate_and_check` takes 6.77 s (`call`).
- Verified across all 9,278 Markdown paths in the repository that joining `glob.translate(pattern, recursive=True, include_hidden=True)` branches produces zero mismatches against `PurePosixPath.full_match`.

## Existing Tool Considered
Alternatives check verdict: `not-applicable` (performance optimization using Python 3.13+ standard library `glob.translate` and `re` with `functools.lru_cache`). Adds no dependency (~15 lines plus tests).
