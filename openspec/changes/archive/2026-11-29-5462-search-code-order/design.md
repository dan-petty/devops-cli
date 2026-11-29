# Design

## Decisions
- **Default archive exclusion plus optional `path` filter**: When `path` is empty, pass `:(exclude)openspec/changes/archive` to `git grep`. When `path` is provided, validate it inside the repository with `repository_path` (supporting `:(glob)` patterns cleanly) and pass it directly so models can explicitly search `openspec/changes/archive` or any subtree.
- **Suffix-based code-first ordering**: Classify `.md`, `.rst`, and `.txt` files as documents and all other paths as code, preserving git path order within each group. This works on any target repository without hardcoding directory names.
- **200-character per-line cut**: Truncate each formatted `path:line:content` entry at 200 characters before `cut_with_cap` so single long lines (such as minified assets or changelog bullets) cannot consume the 8,000-character answer budget.
- **Exact left-out counts via second `git grep --count` call**: Run `git grep --count` with the same text and pathspecs only when `cut_with_cap` truncates the answer, subtract the kept matches per top directory (`relpath` containing `/`), and append `left out: <dir> <count>, ...` sorted by descending count then name.
- **Single shared implementation**: Implement the full behavior in `InvestigationTools.search_code` so both refine and stage inherit the same rules and tool schema description.

## Rejected alternatives
- **Filter or rank by hardcoded directories (`src/`, `tests/`)**: Rejected because roadmap tools run against arbitrary target repositories whose code directories vary.
- **Compute left-out counts from `--max-count` lines**: Rejected because `--max-count` stops reading each file at `GREP_MATCHES_PER_FILE`, which would undercount directories containing high-hit files.
- **Switch from `git grep` to `ripgrep`**: Rejected because `ripgrep` searches the working tree rather than an arbitrary pinned commit SHA and would add a runner dependency.
