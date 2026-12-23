## ADDED Requirements

### Requirement: The commands of the refine template refine the item
The commands that the containers of WorkflowTemplate `roadmap-refine` run SHALL call the model for an item that the rules of a round take, and SHALL write the result to the item. A test SHALL read these commands from the manifest.

#### Scenario: Commands of the template on a due item
- **WHEN** a test runs each `devops` command of the template, in order, for one New item that a round would take, with a model that gives a Ready proposal
- **THEN** each command exits 0, the model gets one proposal call, and the item is Ready with a refine section
