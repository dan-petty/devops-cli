## ADDED Requirements

### Requirement: The index command holds no knowledge-base option

`devops ai rag index` SHALL hold no `--include-kb` option. The command SHALL index the files of the knowledge base of the tree as files of the tree, like each other file that it collects.

#### Scenario: The removed option

- **WHEN** a user runs `devops ai rag index --include-kb <path>`
- **THEN** the command exits 2, names `--include-kb` as an option that it does not hold, and writes no point

### Requirement: The RAG command group holds no knowledge-base index command

`devops ai rag` SHALL hold no `index-kb` command. A knowledge base is indexed from the tree by `devops ai rag index`, so no second command indexes it.

#### Scenario: The removed command

- **WHEN** a user runs `devops ai rag index-kb`
- **THEN** the command exits 2, names `index-kb` as a command that it does not hold, and writes no point
