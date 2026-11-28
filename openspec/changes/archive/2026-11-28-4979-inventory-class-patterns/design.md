# Design

## Decisions
1. **Compile one anchored regex per class keyed by `tuple(globs)`.**
   Use an `@lru_cache` helper `_compiled_class_pattern(globs: tuple[str, ...]) -> re.Pattern[str]` that calls `glob.translate(pattern, recursive=True, include_hidden=True)` once per glob, wraps each branch in `(?:...)` to preserve its `\Z` end anchor, joins branches with `|`, and calls `re.compile` once per class (`r"(?!)"` when `globs` is empty).
2. **Preserve `CONST_DOCS_INVENTORY` order and test-time overrides.**
   Keying the cache on `tuple(globs)` means `explicit_classes(path)` iterates `CONST_DOCS_INVENTORY.items()` in declaration order, picks up any test `monkeypatch.setitem(CONST_DOCS_INVENTORY, ...)` automatically, and runs `pattern.match(path)` at most once per file and class.
3. **Keep `documents_of_class` on `root.glob`.**
   Only per-file classification is on the hot path; `documents_of_class` already invokes `root.glob` once per glob. `generated_attribute_problems` also reuses `_compiled_class_pattern`.

## Rejected alternatives
- **Using `git ls-files` pathspecs**: requires a git worktree and cannot classify files in temporary fixture trees used by unit tests.
- **Combining all classes into one regex**: adds extra group-to-class mapping logic and still needs all matching class names in inventory order.
- **Unkeyed module-level compilation at import time**: misses dynamic `CONST_DOCS_INVENTORY` overrides in tests.
