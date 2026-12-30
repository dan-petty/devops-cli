# Spec Delta

## REMOVED Requirements

### Requirement: The index command holds no knowledge-base option
**Reason**: It demanded the absence of an option that is gone. Click refuses each unknown option, so that check finds no fault of the product.
**Migration**: The requirement "The index command indexes the knowledge base as files of the tree" keeps the behavior.

### Requirement: The RAG command group holds no knowledge-base index command
**Reason**: The requirement holds only the absence of a command that is gone. Click refuses each unknown command, so a test of a deleted name finds no fault of the product.
**Migration**: The requirement "The index command indexes the knowledge base as files of the tree" keeps the one way to index a knowledge base.

## ADDED Requirements

### Requirement: The index command indexes the knowledge base as files of the tree

`devops ai rag index` SHALL index the files of the knowledge base of the tree as files of the tree, like each other file that it collects.

#### Scenario: A tree that holds a knowledge base

- **WHEN** the indexer indexes a tree of the project `owner/tree-repo` that holds one article under `src/devops_cli/ai/knowledge_base/`
- **THEN** the collection holds one point for the article, and its project is `owner/tree-repo`
