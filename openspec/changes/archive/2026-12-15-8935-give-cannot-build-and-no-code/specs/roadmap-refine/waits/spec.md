## ADDED Requirements

### Requirement: A trusted reply ends a cannot_build wait
A wait that holds `refine.next_step=person` and `refine.cannot_build=true` SHALL end when the owner, a member or a collaborator replies after the comment of the round that recorded the wait, or after `refine.read_at` when the record holds it. A reply of an unknown account or of a bot SHALL keep the wait, and the round SHALL record the count of comments that it read. The round SHALL read no comment of the item while the count of its comments is the count that the record holds.

#### Scenario: A reply by the owner after the cannot_build comment
- **WHEN** an item holds `refine.next_step=person` and `refine.cannot_build=true` with the present `refine.rules`, and the owner replies after the comment of the round that recorded the wait
- **THEN** the next round refines the item again and the round before it made no model call

#### Scenario: The round records the count and then reads no comment
- **WHEN** a round reads the comments of an item that holds a `cannot_build` wait of the present rules and finds no trusted reply, and the next round runs while the count of comments is the same
- **THEN** the first round records that count in `refine.comments_seen`, and the next round reads no comment of the item

#### Scenario: A reply by an unknown account or a bot
- **WHEN** an unknown account and a bot reply to an item that holds a `cannot_build` wait, and no trusted person replies
- **THEN** the round keeps the item waiting with the line that names the trusted reply and the body edit, and it makes no model call

### Requirement: The latest start uses the shortest retention window
The `agent` route MUST set `refine.agent_latest_start` to the date of `refine.read_at` plus the shortest retention window of the commands in its list, which `agent_retention_days` gives for each command.

#### Scenario: Two commands with different retention windows
- **WHEN** a `cannot_build` reply holds a command with the 30-day window and a command with the 7-day window
- **THEN** `refine.agent_latest_start` is the date 7 days after `refine.read_at`

## RENAMED Requirements

- FROM: `### Requirement: One-command items record next_step=agent`
- TO: `### Requirement: An agent route records an ordered command list`

## MODIFIED Requirements

### Requirement: A person wait that older rules set gets one new look
A round that writes a proposal SHALL record `CONST_ROADMAP_REFINE_RULES_SINCE` as `refine.rules`. A round SHALL refine an unchanged item that waits on a person when its `refine.rules` is older than that constant, or, when the record holds none, when refine's last comment is older. A wait on a person that the current rules set SHALL stay. A wait that holds `refine.cannot_build=true` SHALL count as older when its record holds no version.

#### Scenario: A wait from before the rules
- **WHEN** an item waits on a person since a refine comment older than the rules, its record holds no version, and its body is unchanged
- **THEN** the next round refines it and records the current version, and a round after it that gets the same question again makes no model call

#### Scenario: A wait with the current version
- **WHEN** an item waits on a person, and its record holds the current version while refine's comment is older than the rules
- **THEN** the next round leaves it waiting on a person and makes no model call

#### Scenario: A cannot_build wait with no version and with an older version
- **WHEN** one item holds `refine.next_step=person`, `refine.cannot_build=true` and no `refine.rules`, a second item holds the same wait with a `refine.rules` older than the constant, a third item holds the same wait with the current version, and the body of each is unchanged
- **THEN** the round refines the first two items and records the current version in `refine.rules` of each, and it leaves the third item waiting

### Requirement: An agent route records an ordered command list
A `cannot_build` reply that gives an ordered list of commands SHALL record the list in `refine.agent_command`, one command on each line in order, and SHALL record `refine.next_step=agent` without setting `refine.cannot_build`. The list SHALL hold at most `CONST_ROADMAP_REFINE_MAX_AGENT_COMMANDS` commands, and each command SHALL be one line of text.

#### Scenario: An agent route with two commands
- **WHEN** `plan_refine` receives a `cannot_build` reply whose `agent_command` list holds two commands
- **THEN** refine records `refine.next_step=agent`, `refine.agent_command` with the two commands in order, and no `refine.cannot_build`, and the comment of the round names both commands in order

#### Scenario: One-command agent item
- **WHEN** `plan_refine` receives a `cannot_build` reply with an `agent_command` list of one command
- **THEN** refine records `refine.next_step=agent`, `refine.agent_command`, and `refine.agent_latest_start` without `refine.cannot_build`
