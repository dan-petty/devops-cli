## MODIFIED Requirements

### Requirement: The roadmap file holds a review table
`.devops/roadmap.toml` SHALL accept an optional `[review]` table with `tag_pattern` (default `v*`). A table that this version does not read, such as `[project]`, SHALL be left out with no error.

#### Scenario: A roadmap file with a review table
- **WHEN** the file holds `[project]` and `[review] tag_pattern = "release-*"`
- **THEN** the review reads the tag pattern, and no error is raised

#### Scenario: An empty tag pattern
- **WHEN** the file holds an empty `tag_pattern`
- **THEN** the read raises a configuration error that names the file

## REMOVED Requirements

### Requirement: Toolchain preset read
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Default preset neutral
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: devops-cli parity
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: neutral scoped checks
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Unknown preset refused
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Docs step gated
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Archive step gated
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Step gates gated
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: implement-steps removed
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: devops-cli declares preset
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Python preset exists
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Python test selection
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Shell preset exists
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Shell test selection
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.

### Requirement: Preset programs are runner tools
**Reason**: The Job has no toolchain preset: the agent runs the commands of the repository (#8040).
**Migration**: None.
