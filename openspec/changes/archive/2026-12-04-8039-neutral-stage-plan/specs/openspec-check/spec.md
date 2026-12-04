## MODIFIED Requirements

### Requirement: The gate runs the OpenSpec that npm installed in the checkout
`devops openspec check`, `devops openspec regenerate`, `devops openspec archive`, and `devops openspec new` SHALL run `node_modules/.bin/openspec` of the checkout when that file exists, in place of the `openspec` on PATH, and the version error of `regenerate` SHALL name its path. With no such file, they SHALL run the `openspec` on PATH.

#### Scenario: The project install runs with no openspec on PATH
- **WHEN** the checkout holds `node_modules/.bin/openspec` and PATH resolves no `openspec`
- **THEN** `check_openspec` passes the tree, and each `openspec` run started `node_modules/.bin/openspec` of the checkout

#### Scenario: The version problem names the project install
- **WHEN** the checkout holds `node_modules/.bin/openspec`, PATH resolves another `openspec`, the binary prints `1.14.3` and `devops openspec regenerate` runs
- **THEN** the version error names the path of `node_modules/.bin/openspec` of the checkout and not the path on PATH
