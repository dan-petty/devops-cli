## MODIFIED Requirements

### Requirement: The Vue site serves Mermaid to the pages with a diagram

`devops docs site build --renderer vue` SHALL install the pins of `web/docs-site/` with the install step of the Zensical stage and SHALL put the browser build of Mermaid at `/docs/assets/js/mermaid.min.js` below the root of the site. Only a page with a Mermaid fence SHALL load it, after the UI bundle. A failed install SHALL stop the build. A repository with no lockfile in `web/docs-site/` SHALL get no file, SHALL need no npm, and its pages SHALL show the source of the diagram.

#### Scenario: Two of three pages hold a diagram

- **WHEN** `build_vue_docs_site()` runs on a repository with the npm pins and three pages, of which two hold a Mermaid fence
- **THEN** the site holds the installed file, the two pages load the UI bundle and then the file, the third page loads only the UI bundle, and each fence is a code block with the class `language-mermaid`

#### Scenario: The repository pins no library

- **WHEN** `build_vue_docs_site()` runs on the same pages with no `web/docs-site/package-lock.json`
- **THEN** the build starts no npm, and each page loads only the UI bundle

#### Scenario: A package has another hash

- **WHEN** `npm ci` stops because the hash of a package is not that of the lockfile
- **THEN** the build stops with the output of npm
