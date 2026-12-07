# Design

## Decisions

### Read identify only for a path with no suffix

A code file with a prose stem, such as `README.c`, has the tags `c` and `plain-text`. Reading identify for each path would make it prose, so the test reads identify only when the path has no suffix.

### Keep the suffix list

For most prose suffixes identify gives `markdown`, `rst` or `html`, not `plain-text`, so the suffix list stays the first test.

## Rejected alternatives

- Treat each file with no suffix as prose. Rejected: `Makefile` and scripts with no suffix are code.
- A hand-written list of prose names. Rejected: it misses names and the project must keep it.
- Read identify for each path. Rejected: `README.c` becomes prose.
