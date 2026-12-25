## MODIFIED Requirements

### Requirement: The stage job reads a dependency named by its title
The stage job SHALL leave out an item whose Dependencies section names an open issue by its quoted Conventional Commit title, as it does for `#N`. A title SHALL name the one open Item of a trusted account with that exact title, else the one closed Item of a trusted account with it (`roadmap-author-trust`). A closed issue SHALL hold nothing back.

#### Scenario: An open and a closed issue named by their titles
- **WHEN** one Ready item names an open issue and a closed issue by their quoted titles, and another Ready item names only the closed issue
- **THEN** the job leaves out the first item with the reason that names the open issue, and it stages the second item

#### Scenario: An outside account copies the two titles
- **WHEN** one Ready item names an open issue and another names a closed issue, each by its quoted title, and an outside account opens an issue with each title
- **THEN** the job leaves out the first item with the reason that names the open issue, and it stages the second item
