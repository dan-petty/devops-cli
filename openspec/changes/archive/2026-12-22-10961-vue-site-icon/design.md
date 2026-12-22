# Design

## Decisions
- Emit one shared `assets/icon.svg` file and link it relatively from every HTML page using `root_prefix`.
- Use the brand block cursor mark with theme-aware `prefers-color-scheme: dark` fills drawn from `--color-phosphor` (`#1d6a3a` light, `#7ed99b` dark), giving >= 3:1 contrast against both tab bar surfaces.

## Rejected alternatives
- Inline `data:` URL on every page: repeats the SVG in each HTML file and hurts caching.
- Single fixed color: unlikely to maintain 3:1 contrast on both light and dark tab bars.
