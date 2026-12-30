# Spec Delta

## REMOVED Requirements

### Requirement: A generated AGENTS.md routes no task to a review guards file
**Reason**: The requirement states that a deleted file name stays absent from the output. No code writes the name.
**Migration**: `test_a_generated_agents_md_routes_only_to_documents_that_exist` of `tests/invariants/test_agents_md.py` checks each route of the generated file.
