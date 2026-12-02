## MODIFIED Requirements

### Requirement: The tools register through the toolset path
The ask-mode tools SHALL register through the toolset path that refine's investigation, the alternatives check and the stage planner already build, and MUST be offered through no other path.

#### Scenario: The refine, alternatives and stage toolsets hold the new tools
- **WHEN** refine's round and the alternatives check build their tools with a page fetch, and the stage planner runs the `extended` toolset
- **THEN** each toolset holds `research_lookup` and `research_grep`, a refine or alternatives run with no page fetch holds neither, and the stage tools answer that the index is off when `browser.url` is unset
