## MODIFIED Requirements

### Requirement: Single knowledge-base source
The indexer SHALL index knowledge base files solely from the repository tree copy under the repository's Qdrant project and SHALL NOT index a separate bundled knowledge base copy.

#### Scenario: Tree-copy-only knowledge base
- **WHEN** a fixture tree copy containing a knowledge base document is indexed with a bundled knowledge base directory also present
- **THEN** the collection holds points for the knowledge base document only under the tree-copy project.
