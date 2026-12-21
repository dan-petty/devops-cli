# Spec Delta

## ADDED Requirements

### Requirement: The home page of the Vue site starts with its document

The home page that `devops docs site build --renderer vue` builds SHALL start its main part with the text of the home document. It SHALL hold no summary card, and its footer SHALL hold the version and the commit of the build.

#### Scenario: The home page holds no summary card

- **WHEN** `build_vue_docs_site()` runs on a repository that holds `README.md` and `version.txt`
- **THEN** the first element of the main part of `index.html` is the first heading of `README.md`, the page holds no `devops-openui-slot`, no `docs-page-data` and no `summary_text`, and the footer holds the version and the short commit
