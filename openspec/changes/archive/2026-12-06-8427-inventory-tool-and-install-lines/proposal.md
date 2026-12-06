# Proposal: #8427

## Why
`_statement_tools` in `src/devops_cli/roadmap/inventory.py` collected every upper-case string constant as a program name, turning non-tool constants like `_COLLECTION_KEY = "collection"` into false tool matches. `_install_packages` read only single lines and split only on `=`, keeping `\` tokens and version operators like `requests>`.

## What Changes
- Restrict `_statement_tools` constant extraction to upper-case names starting with `BIN_` or ending with `_COMMAND`, while keeping call-argument extraction.
- Join backslash line continuations in `_install_packages` before scanning install commands.
- Cut package tokens at the first `<`, `>`, `=`, `!`, or `~` character in `_package_name`.
- Add regression tests for all three behaviors in `tests/roadmap/test_roadmap_alternatives_project_facts.py`.

## Capabilities
- `roadmap-alternatives/inventory`: Filter tool constants to `BIN_*`/`*_COMMAND`, join continued install lines, and strip version specifiers cleanly.

## Impact
`src/devops_cli/roadmap/inventory.py` and `tests/roadmap/test_roadmap_alternatives_project_facts.py`.

## Feasibility
Confirmed in `src/devops_cli/roadmap/inventory.py`.

## Existing Tool Considered
Alternatives check records `packaging` (`in-use` for single requirement parsing); joining continued lines and cutting version operators with regex avoids adding parser complexity to line scanning.
