# Spec Delta

## ADDED Requirements

### Requirement: The strict Vue site build fails on a raw HTML tag

`devops docs site build --renderer vue --strict` SHALL fail when a published page holds a raw HTML tag, and the failure SHALL name the page and the line of the tag. The Vue renderer sets `html: False` and shows each raw HTML tag as text.

#### Scenario: A div block in a page of docs

- **WHEN** a page of `docs/` holds a `<div>` block and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<div>` tag

### Requirement: The Vue site build warns on a raw HTML tag without strict mode

Without `--strict`, `devops docs site build --renderer vue` SHALL build the site and print one warning for each raw HTML tag of a published page. Each warning SHALL name the page and the line of the tag.

#### Scenario: Two div blocks in a page of docs

- **WHEN** a page of `docs/` holds two `<div>` blocks and `devops docs site build --renderer vue` runs
- **THEN** the command exits 0, builds the site, and prints two warnings, each naming the page and the line of its block

### Requirement: A raw HTML tag inside code is no finding

The raw HTML check of the Vue site build SHALL report no raw HTML tag for a tag inside a code span or a fenced code block.

#### Scenario: A div tag inside a fenced code block

- **WHEN** a page of `docs/` holds `<div>` inside a fenced code block and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

#### Scenario: A div tag inside a code span

- **WHEN** a page of `docs/` holds a `<div>` tag inside backticks and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

### Requirement: A page with no raw HTML tag passes the strict Vue build

`devops docs site build --renderer vue --strict` SHALL pass when no published page holds a raw HTML tag.

#### Scenario: Strict build with clean pages

- **WHEN** no published page holds a raw HTML tag and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

### Requirement: The site-build docs state the rule for raw HTML tags

`docs/commands/docs.md` and `docs/SDLC.md` SHALL state that a page of `docs/` holds no raw HTML tag that the Vue renderer shows as text, and that `--renderer vue --strict` fails on one and names the page and the line.

#### Scenario: The site-build docs show the rule

- **WHEN** a reader reads the `--strict` row of `docs/commands/docs.md` and the docs site build section of `docs/SDLC.md`
- **THEN** both state that a page of `docs/` holds no raw HTML tag, and that `--renderer vue --strict` fails on one and names the page and the line
