## ADDED Requirements

### Requirement: The project-brain skill names its triggers and its sources
The `project-brain` skill SHALL name the search triggers, the add triggers and the source requirement of each entry, and each agent skill root SHALL hold the same text.

#### Scenario: Skill text check
- **WHEN** A test reads the `project-brain` skill of each agent root and compares the three texts.
- **THEN** The three texts are equal, and the text names planning a change, choosing a tool and filing an issue as search triggers, names a cross-item insight, a tool decision with an ADR and a checked reference implementation as add triggers, and requires a source for each entry.
