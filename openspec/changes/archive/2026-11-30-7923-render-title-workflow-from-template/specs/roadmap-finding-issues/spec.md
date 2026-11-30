# roadmap-finding-issues Specification Delta

## ADDED Requirements

### Requirement: A finding title takes its scope from the labels file in each form
The title of a finding issue SHALL take its declared scopes from `.github/labels.yml` of the checkout with the reader that intake uses, so the list form and the `labels` mapping form give the same scopes. With no labels file, only the scopes `docs` and `ci` SHALL be declared. A labels file that is no list of label specs SHALL raise a `ValidationError` that names the file.

#### Scenario: A labels file in the list form
- **WHEN** the labels file of the checkout is a list that holds `scope/roadmap` and a `feat` group of the area `roadmap` renders its title
- **THEN** the title is `feat(roadmap): <summary>`

#### Scenario: A labels file in the mapping form
- **WHEN** the labels file of the checkout holds `scope/roadmap` under `labels` and a `feat` group of the area `roadmap` renders its title
- **THEN** the title is `feat(roadmap): <summary>`

#### Scenario: A labels file that is no label list
- **WHEN** the labels file of the checkout is empty, is not YAML, or holds no list of label specs, and a finding group renders its title
- **THEN** a `ValidationError` names `.github/labels.yml`, and a command stops with that error
