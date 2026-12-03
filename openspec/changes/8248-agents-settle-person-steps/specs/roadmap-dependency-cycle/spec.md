## MODIFIED Requirements

### Requirement: The shared dependency reason names a dependency cycle
`open_dependency` SHALL give a reason that names the full cycle when a dependency of the item leads back to the item. The reason SHALL name each issue of the cycle and SHALL say that an agent removes one edge with `devops gh issue edit` and a second agent checks it. An open dependency outside a cycle SHALL give the open-issue reason and SHALL NOT name a cycle. An item whose body and quoted titles name no open issue SHALL get no reason.

#### Scenario: The reason of an item in a cycle
- **WHEN** a test calls `open_dependency` for item A of a store where the Dependencies section of A names the open item B and the record of B names A
- **THEN** the reason names `#A → #B → #A` and not only the open issue `#B`

#### Scenario: An open dependency outside a cycle
- **WHEN** a test calls `open_dependency` for item A whose Dependencies section names the open item B and whose B names no open item
- **THEN** the reason names the open issue `#B` and names no cycle

#### Scenario: An item whose body names no open issue
- **WHEN** a test calls `open_dependency` for item A whose body names no open issue and whose record names the open item B
- **THEN** the reason is None and no cycle reason is given
