## ADDED Requirements

### Requirement: Reference step filters internal queries, boilerplate hits, and off-need snippets
`rule_queries` SHALL exclude dotted internal config keys, repository-local file paths, private underscore identifiers, and verb-prefixed internal helper names; `hit_gate` SHALL drop test, mock, fixture, template, vendored, and frontend UI/stylesheet paths with `Gate.BOILERPLATE`; `_lines_of` SHALL prefer non-comment, non-import code lines; and `brain.reference_relevance` SHALL receive the matched code `snippet` and drop `review` and `flag` hits when running in mode `on`.

#### Scenario: Boilerplate files are dropped and code lines anchor the permalink and snippet
- **WHEN** GitHub code search returns a test mock file, a `.j2` template, a `.tsx` component, and an implementation `.py` file whose query appears in both an import and a function body
- **THEN** the boilerplate paths are dropped by `Gate.BOILERPLATE`, the `.py` permalink anchors on the function body line rather than the import, and `brain.reference_relevance` receives that matched snippet
