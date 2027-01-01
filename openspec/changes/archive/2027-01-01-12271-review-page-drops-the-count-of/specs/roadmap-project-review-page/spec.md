# Spec Delta

## ADDED Requirements

### Requirement: Keep the fallback functional change paragraph for a nonzero count
When the narrative falls back to data-only paragraphs, the project review page SHALL show the paragraph `Recorded <count> functional change entries.` for the numeric count of functional change entries of the window, including a count of 10.

#### Scenario: Ten functional changes with no model prose
- **WHEN** A project review has 10 functional change entries and generates a fallback narrative with no model prose
- **THEN** The rendered review contains the paragraph `Recorded 10 functional change entries.`

### Requirement: Omit the fallback functional change paragraph for a zero count
When the narrative falls back to data-only paragraphs and the review has 0 functional change entries, the project review page SHALL hold no fallback paragraph that reports functional change entries.

#### Scenario: Zero functional changes with no model prose
- **WHEN** A project review has 0 functional change entries and generates a fallback narrative with no model prose
- **THEN** The rendered review has no paragraph that reports functional change entries
