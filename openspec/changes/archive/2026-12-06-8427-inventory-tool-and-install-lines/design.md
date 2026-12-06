# Design

## Decisions
- Filter module-level string constants in `_statement_tools` using `_is_program_constant` (`name.isupper() and (name.startswith("BIN_") or name.endswith("_COMMAND"))`) while preserving call-argument extraction.
- Normalize backslash continuations with `_LINE_CONTINUATION.sub(" ", text)` in `_install_packages` before running `_INSTALL_LINE.finditer`.
- Strip version specifiers in `_package_name` by splitting on `[<>=!~]`.

## Rejected alternatives
- Dropping all constant extraction would miss `BIN_*` and `*_COMMAND` constants defined at module level.
- Using `packaging.requirements.Requirement` per token still needs continuation joining and adds parsing failures on non-Python install flags.
