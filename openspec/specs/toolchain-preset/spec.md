# toolchain-preset Specification

## Purpose
The implement job runs toolchain checks that match the configuration of each target repository.

## Requirements

### Requirement: The roadmap file holds a review table
`.devops/roadmap.toml` SHALL accept an optional `[review]` table with `tag_pattern` (default `v*`). A table that this version does not read, such as `[project]`, SHALL be left out with no error.

#### Scenario: A roadmap file with a review table
- **WHEN** the file holds `[project]` and `[review] tag_pattern = "release-*"`
- **THEN** the review reads the tag pattern, and no error is raised

#### Scenario: An empty tag pattern
- **WHEN** the file holds an empty `tag_pattern`
- **THEN** the read raises a configuration error that names the file
