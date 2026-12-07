# Spec Delta

## ADDED Requirements

### Requirement: No job comment repeats a content line of the issue body
The store fake `InMemoryRoadmapStore.job_comment` SHALL fail a test when a job comment holds a content line of the body of its issue. A blank line, a hidden marker, an HTML tag, a heading, a table rule and a fence are no content line. A person comment and an old comment SHALL not be judged.

#### Scenario: A comment that holds a line of the body
- **WHEN** a test posts a job comment that holds a content line of the body of its target issue
- **THEN** the store fake fails the test and names the line

#### Scenario: A comment that holds structure only
- **WHEN** a test posts a job comment that holds a heading, a table rule, a marker and an HTML tag that the body holds too
- **THEN** the post succeeds
