# roadmap-investigation-compaction Specification

## Purpose

A tool-using agent run compacts its history and keeps its tools.

## Requirements

### Requirement: A run compacts its history
A run with a context window SHALL compact its history when it fills 60% of the window, and SHALL keep its tools while `tool_stop` has not taken them.

#### Scenario: A small window run reads many large files
- **WHEN** a run with a small window reads many large files
- **THEN** old tool results are cleared and the run ends with a structured reply with no `window` limit
