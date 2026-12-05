# Design

## Decisions

- **Single pull request**: Migrate all modules in `src/devops_cli` (including `src/devops_cli/lang/en/messages.py`) together with the `.ast-grep/rules/rich-raw-color-markup.yml` rule in one pull request so the scan gate applies globally outside `src/devops_cli/output/console.py`.
- **Semantic role map**: Map raw colors using `src/devops_cli/design/roles.ini` and `docs/DESIGN.md`: `green` -> `status.ok`, `yellow` -> `status.warn`, `bold red` -> `status.error`, plain `red` -> `status.error` (error state) or `sev.high` (severity), `dim` -> `muted` (or `border` for table/panel borders), `cyan` -> `accent`, `code`, or `link` by meaning, and `magenta`/`blue`/`white`/`dark_orange` -> `accent`, `code`, `status.warn`, or `muted` by text meaning, keeping `bold` where the role is not already bold.
- **Themed consoles**: Update `LiveResourceWatcher` (`src/devops_cli/watchers/live_resource.py`) and `sandbox.py` (`src/devops_cli/commands/sandbox.py`), plus helpers receiving an optional `console`, to build via `get_console` or wrap with `ensure_output_theme` so role styles in `style=` never raise `MissingStyle`.
- **Automated rewrite**: Apply a deterministic rewrite script from `.data/agent/scratch/` backed up by `ast-grep scan` and targeted `pytest` verification.

## Rejected alternatives

- Splitting into multiple pull requests by module group, which fragments enforcement of a single package-wide ast-grep rule.
- Adding raw hue roles to `roles.ini`, which preserves color drift rather than normalizing semantic status roles.
- Adding a second Python exemption for `messages.py`, which weakens the package-wide gate.
