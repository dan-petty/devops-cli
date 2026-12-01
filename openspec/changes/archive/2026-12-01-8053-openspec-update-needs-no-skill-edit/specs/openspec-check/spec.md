## ADDED Requirements

### Requirement: The gate leaves the version and the skills to their tools
`devops openspec check` SHALL start no `openspec --version` run and no `openspec update` run, and SHALL report no problem for the version of the binary or for the text of a generated skill.

#### Scenario: The skills of another release
- **WHEN** a committed skill holds other text than the binary writes, and `check_openspec` runs
- **THEN** the gate reports no problem and starts no `openspec update`

#### Scenario: A version other than the pin
- **WHEN** the binary prints `1.14.3`, the tree has no `package-lock.json`, and `check_openspec` runs
- **THEN** the gate reports no problem and starts no `openspec --version` run

## MODIFIED Requirements

### Requirement: The gate runs the OpenSpec that npm installed in the checkout
`devops openspec check`, `devops openspec regenerate`, `devops openspec archive`, `devops openspec new` and `devops roadmap plan-check` SHALL run `node_modules/.bin/openspec` of the checkout when that file exists, in place of the `openspec` on PATH, and the version error of `regenerate` SHALL name its path. With no such file, they SHALL run the `openspec` on PATH.

#### Scenario: The project install runs with no openspec on PATH
- **WHEN** the checkout holds `node_modules/.bin/openspec` and PATH resolves no `openspec`
- **THEN** `check_openspec` passes the tree, and each `openspec` run started `node_modules/.bin/openspec` of the checkout

#### Scenario: The version problem names the project install
- **WHEN** the checkout holds `node_modules/.bin/openspec`, PATH resolves another `openspec`, the binary prints `1.14.3` and `devops openspec regenerate` runs
- **THEN** the version error names the path of `node_modules/.bin/openspec` of the checkout and not the path on PATH

## REMOVED Requirements

### Requirement: The gate reads the version of the binary that it runs
**Reason**: npm installs the version of `package-lock.json`, and the gate compares no skill text.
**Migration**: None. Run `npm ci --ignore-scripts` to install the pinned version.

### Requirement: The skill check reads the layout of OpenSpec 2
**Reason**: The gate has no skill check.
**Migration**: None.

### Requirement: Gate unreadable version detail
**Reason**: The gate reads no version.
**Migration**: `openspec-regenerate` holds the version rules of `devops openspec regenerate`.

### Requirement: Gate reads nonzero exit as no version
**Reason**: The gate reads no version.
**Migration**: `openspec-regenerate` holds the version rules of `devops openspec regenerate`.

### Requirement: Hand-edited skill proves early return
**Reason**: The gate has no version check and no skill check.
**Migration**: None.
