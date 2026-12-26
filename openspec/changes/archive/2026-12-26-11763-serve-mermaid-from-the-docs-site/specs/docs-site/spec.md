## ADDED Requirements

### Requirement: The Zensical site serves Mermaid at a pinned version

`devops docs site build` SHALL copy the browser build of Mermaid that `web/docs-site/package-lock.json` pins into the site, and SHALL stop when an installed package does not have the sha512 of the lockfile. Each page with a diagram SHALL load that file before the script of the theme, and no other page SHALL load it. A repository with no lockfile in `web/docs-site/` SHALL get no file and SHALL need no npm.

#### Scenario: The stage installs the pinned library

- **WHEN** `stage_site` runs on a repository with `web/docs-site/package.json` and `web/docs-site/package-lock.json`
- **THEN** it runs `npm ci --ignore-scripts` on copies of the two files in the stage, and `docs/assets/js/mermaid.min.js` of the staged pages holds the installed file

#### Scenario: A package has another hash

- **WHEN** `npm ci` stops because the hash of a package is not that of the lockfile
- **THEN** the build stops with the output of npm and its exit code

### Requirement: The site check refuses a script of another host

`.github/scripts/docs_theme_check.py` SHALL refuse each request of a diagram page to a host other than the served site, and the requests of a layout view other than fonts and stylesheets. It SHALL fail when a page that it opens requests a script from another host, or when the HTML of any page holds a script element with such an address. The failure SHALL name the address.

#### Scenario: A page loads a script from a CDN

- **WHEN** the check opens a page that loads a script from another host
- **THEN** it exits 1 and prints the address of the script

### Requirement: The site build has a dry run

`devops docs site build --dry-run` SHALL print the plan of the build with the npm command that sends requests, and SHALL start no program and write no file.

#### Scenario: A dry run of a site with pinned libraries

- **WHEN** `devops docs site build --dry-run` runs on a repository with `web/docs-site/`
- **THEN** it exits 0, and `requests` of the plan holds the `npm ci` command
