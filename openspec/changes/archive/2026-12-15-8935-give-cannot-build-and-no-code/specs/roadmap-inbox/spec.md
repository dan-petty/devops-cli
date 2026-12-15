## MODIFIED Requirements

### Requirement: Agent inbox class lists open agent items and due plan bullets
The `agent` inbox class (`InboxKind.AGENT`) SHALL list each open item holding `refine.next_step=agent` with its item number, each command of `refine.agent_command` in order, and `refine.agent_latest_start`, and SHALL list each `Pending an agent:` bullet of a plan archived within 30 days whose item has no comment holding `<!-- devops-roadmap-agent-result -->`. It SHALL read comments ONLY for the items of archived plans holding a `Pending an agent:` bullet.

#### Scenario: Open agent item and due plan bullet
- **WHEN** `read_inbox` runs against an open `agent` item and a plan archive containing a 3-day-old `Pending an agent:` plan without `<!-- devops-roadmap-agent-result -->`, one with that marker, and a 31-day-old plan
- **THEN** `InboxKind.AGENT` lists the 3-day-old due plan bullet and the open `agent` item, omits the completed and 31-day-old plans, and reads comments only for the 3-day-old plans carrying `Pending an agent:`

#### Scenario: An agent line with two commands
- **WHEN** `read_inbox` runs against an open item whose record holds `refine.next_step=agent` and two commands in `refine.agent_command`
- **THEN** the inbox gives one line of class `agent` that names the item and both commands in order
