# Spec Delta: docs-site

## ADDED Requirements

### Requirement: The outside-nav warning names the page path as it stands

Without `--strict`, `devops docs site build` SHALL print the warning for a built page that no nav link lists with the URL path of that page exactly as the built site holds it, a pair of square brackets included.

#### Scenario: A built page outside the nav with a bracket pair

- **WHEN** a built page has the URL path `docs/[draft] guide/`, no nav link lists it, and `devops docs site build` runs without `--strict`
- **THEN** the command exits 0 and its output holds `docs/[draft] guide/`

### Requirement: The missing-build-commit warning names the page path as it stands

Without `--strict`, `devops docs site build` SHALL print the warning for a built page whose build commit is not the commit of the build with the URL path of that page exactly as the built site holds it, a pair of square brackets included.

#### Scenario: A built page without the build commit with a bracket pair

- **WHEN** a built page has the URL path `docs/[draft] guide/`, its build commit is not the commit of the build, and `devops docs site build` runs without `--strict`
- **THEN** the command exits 0 and its output holds `docs/[draft] guide/`

### Requirement: The raw-HTML warning names the page as it stands

Without `--strict`, `devops docs site build --renderer vue` SHALL print the warning for each raw HTML tag of a published page with the path of that page exactly as the repository holds it, a pair of square brackets included.

#### Scenario: A page with a raw HTML tag and a bracket pair in its name

- **WHEN** the page `docs/[draft] guide.md` holds `<kbd>` at line 3 and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0 and each warning of the raw HTML tags holds `docs/[draft] guide.md`

### Requirement: The missing-anchor warning names the page and the link as they stand

Without `--strict`, `devops docs site build --renderer vue` SHALL print the warning for each link to an absent heading anchor with the path of the source page and the link exactly as the repository holds them, a pair of square brackets included.

#### Scenario: A page with a missing-anchor link and a bracket pair in its name

- **WHEN** the page `docs/[draft] guide.md` holds the link `guide/page.md#[no]` at line 7 to an anchor that the target page does not have, and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0 and the warning holds `docs/[draft] guide.md` and `guide/page.md#[no]`
