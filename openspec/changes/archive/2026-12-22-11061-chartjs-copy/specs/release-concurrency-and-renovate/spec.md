## MODIFIED Requirements

### Requirement: A Renovate update of the UI bundle has the prefix of a release
A rule of `.github/renovate.json` SHALL give the prefix `fix(deps):` to each update of a package that changes the build of the UI bundle and to each update of `chart.js`, because the bundle and the Chart.js copy are runtime code. The title SHALL have the prefix when Renovate opens the pull request, because GitHub stores the squash title when auto-merge turns on.

#### Scenario: An update of a package of the UI bundle
- **WHEN** Renovate opens a pull request that updates `chart.js` or a package that changes the build of the UI bundle, alone or in the group `tailwindcss monorepo` or `vue monorepo`
- **THEN** its first title has the prefix `fix(deps):`, and the commit on `main` has the type `fix` with no manual retitle

#### Scenario: A new package with no rule
- **WHEN** `package.json` holds a new package that has no rule of the prefix and no recorded reason to be left out, and `uv run pytest tests/invariants/test_workflow_contracts.py -k renovate` runs
- **THEN** the test fails and names the package

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0
