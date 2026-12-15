## MODIFIED Requirements

### Requirement: Security section for dedicated resources and sandboxes
`SECURITY.md` SHALL hold a top-level section `Dedicated Development Resources and Sandboxes` (anchor `#dedicated-development-resources-and-sandboxes`) that states the default, the conditions, the never-changed rules and the approval rule, lists the dedicated development resources and sandboxes by role, and holds the control table with the header `Control`, `Scope`, `Compensating control`, `Evidence`, `Approved by` and `Reviewed`.

#### Scenario: The section holds each rule and the table
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs.
- **THEN** the test passes only when the section holds the `**Default.**`, `**Conditions.**`, `**Never changed.**` and `**Approval.**` lead-ins, names the owner as the approver, names the homelab, the devcontainer, the project-owned test namespaces and repositories, RuntimeClass `gvisor`, the review sandbox and the planner run Job, and holds the table header `Control | Scope | Compensating control | Evidence | Approved by | Reviewed`.

## REMOVED Requirements

### Requirement: Guideline links to the section
**Reason**: Asserted prose links inside guideline Markdown files (#7564, #7243).
**Migration**: Use the repository pre-commit hooks (`docs-check`, `openspec-validate`, `actionlint`, `kubeconform`, `argo-lint`, `check-jsonschema`) rather than file-reading tests.
