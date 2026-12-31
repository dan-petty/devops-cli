# Spec Delta

## ADDED Requirements

### Requirement: Vue heading ids match GitHub

The Vue docs site builder SHALL give each heading the id that GitHub gives for the same heading text, including a heading with `&` between spaces and a heading that starts or ends with a hyphen. Each heading id SHALL equal the id in the GitHub id table of the test.

#### Scenario: Heading with an ampersand

- **WHEN** the Vue renderer builds a page with the heading `Zero-trust security & egress safety principles`
- **THEN** the heading id is `zero-trust-security--egress-safety-principles`

#### Scenario: Heading that starts with a hyphen

- **WHEN** the Vue renderer builds a page with the heading `--strict`
- **THEN** the heading id is `--strict`

### Requirement: Strict Vue build rejects an absent heading anchor

`devops docs site build --renderer vue --strict` SHALL fail when a relative link to a published page names an anchor that the target page does not have, and the failure SHALL name the source file and the link. Without `--strict`, the build SHALL print one warning for each such link and build the site.

#### Scenario: Missing heading anchor with strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and its output names the source file and the link

#### Scenario: Missing heading anchor without strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0, prints a warning that names the source file and the link, and builds the site

### Requirement: Present published documents pass the strict Vue build

`devops docs site build --renderer vue --strict` SHALL pass for the published documents of devops-cli.

#### Scenario: Current repository documents

- **WHEN** `devops docs site build --renderer vue --strict` runs against the repository documents
- **THEN** the command exits 0 and reports no missing heading anchor
