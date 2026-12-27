## ADDED Requirements

### Requirement: An archived decision passage cites its change folder and section
Each hit of the decisions tier of a brain search SHALL hold the name of its change folder in `folder` and its headings from the decision heading down in `section`, beside the citation. The citation SHALL have the fields of a docs passage and no other field. The plain output SHALL print the folder and the section before the text.

#### Scenario: A decision with a number
- **WHEN** a search finds the section `### 1. One` below `## Decisions` in `openspec/changes/archive/2026-01-01-1-example/design.md`
- **THEN** the hit has the source `decisions`, the folder `2026-01-01-1-example` and the section `Decisions > 1. One`, and its citation has the path, the lines, the commit, the class `decision` and the permalink
