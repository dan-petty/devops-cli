# design-font-export Specification

## Purpose

Ship self-hosted OFL-1.1 WOFF2 fonts with the design base so exported sites and the Vue docs site need no external font origin.

## ADDED Requirements

### Requirement: Design export includes the local font set and license
`devops design export --out <dir>` SHALL write `fonts.css`, the 7 Latin WOFF2 font files, and `OFL.txt` alongside the CSS files, and `--check` SHALL detect any missing or modified byte.

#### Scenario: Check detects a changed WOFF2 file
- **WHEN** a test flips one byte of an exported WOFF2 file and runs `devops design export --check --out <dir>`
- **THEN** the command exits 1 and names the changed file.

### Requirement: Vue docs site loads fonts locally
Built Vue docs pages SHALL link `assets/design/fonts.css` and SHALL contain no URL to `fonts.googleapis.com` or `fonts.gstatic.com`.

#### Scenario: Built pages have no external font link
- **WHEN** `tests/docs/test_vue_pages.py` builds a fixture Vue docs site
- **THEN** every built HTML page links local `assets/design/fonts.css` and has no external asset link.
