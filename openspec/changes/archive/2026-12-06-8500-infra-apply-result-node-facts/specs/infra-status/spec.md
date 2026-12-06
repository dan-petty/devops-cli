## ADDED Requirements

### Requirement: Show CPU, containerd, GPU labels, and runtime handlers in status
`devops infra status` SHALL show CPU capacity, allocatable CPU, containerd version, GPU product, total VRAM, GPU architecture, and runtime handlers in `status_table` (using the empty mark when absent) and name those columns in `--help` (#8500).

#### Scenario: Node with or without GPU labels and runtime handlers
- **WHEN** `status_table` formats nodes with populated values or missing GPU labels
- **THEN** populated values appear in the seven new columns and missing fields show `""`
