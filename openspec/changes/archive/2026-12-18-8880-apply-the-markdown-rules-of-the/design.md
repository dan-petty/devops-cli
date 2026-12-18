# Design

## Decisions
One linter and one config (`.rumdl.toml`). MD063 has `ignore-words` for proper nouns and project terms, and `per-file-ignores` for `openspec/specs/**` (set by OpenSpec) and the knowledge base. The generator holds the table rules, so `rumdl fmt` never edits a generated file. An empty cell is `-` (T5); `_cell` writes one line and escapes `|`. The stub titles of `devops ai agents` stay, because rumdl accepts them.

## Rejected alternatives
markdownlint-cli2: rejected, it adds a second linter and a Node tool.
