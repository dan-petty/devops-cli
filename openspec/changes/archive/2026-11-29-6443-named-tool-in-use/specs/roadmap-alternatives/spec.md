## MODIFIED Requirements

### Requirement: A check writes a comment, a block and a record
With `--confirm`, a check SHALL replace the block `devops-roadmap-alternatives:start` to `:end` in the body (or add it at the end), write `reply.tool_name` in the `Tool:` line when set, and record `checked_at`, `body_hash`, `verdict`, `tool`, and `tool_name` under `alternatives`. The block SHALL hold the check result, and the comment (when posted) the result-change event. The check SHALL NOT change labels or close the issue.

#### Scenario: A marker with no partner
- **WHEN** the body holds the start marker of the block as an HTML block on a line of its own with no end marker, or the end marker as an HTML block with no start marker before it
- **THEN** the item is skipped with a named reason, no comment and no block is written for it, and the person's text is not changed

#### Scenario: Refine ignores the job's writes
- **WHEN** the job has written its block and its comment on an item that refine left waiting on a person
- **THEN** refine hashes the body without the block, takes the comment as no reply, and the item still waits and no model call is made

#### Scenario: A covering tool
- **WHEN** a run with `--confirm` checks an item and the reply names a maintained covering tool whose facts were read
- **THEN** the issue has one comment with the marker, its body has one block with the verdict, the tool, the reason, the covers and the lacks, its job record has the four keys, its labels are unchanged and it is open

### Requirement: The model proposes in-use and the job confirms it
The reply MAY hold `in_use`, and `src/devops_cli/ai/tasks/roadmap_alternatives.md` SHALL state that `in_use` covers tools named as the proposed solution. The job SHALL set `in-use` via `item_names_tool` when the verdict is `covers` or `partly`, no ADR rejected the tool, and either the text names the tool URL/`reply.tool_name` or `in_use` is true with inventory matching. The job SHALL ignore its block and refine section, and name the tool in the check.

#### Scenario: The body names the tool
- **WHEN** the reply gives `covers` for `https://github.com/example/scanner` with `in_use` true, and the body says "Run example/scanner on each file."
- **THEN** the check has the verdict `in-use` and records the tool URL

#### Scenario: A partly verdict
- **WHEN** the reply gives `partly` for a tool that the item names, with `in_use` true
- **THEN** the check has the verdict `in-use`

#### Scenario: Only the block of the check names the tool
- **WHEN** the title and the body outside the block name no tool, and the block of an earlier check names `example/scanner`
- **THEN** the check keeps the verdict `covers`

#### Scenario: Only the refine section names the tool
- **WHEN** the body outside the refine section names no tool, and the refine section holds an open question that names the tool
- **THEN** the check keeps the verdict `covers`

#### Scenario: A common word for a name
- **WHEN** the body says "Just add the file." and the tool is `casey/just`
- **THEN** the check keeps the verdict `covers`
- **AND** a body that says "Run `just` for the build." gives the verdict `in-use`

### Requirement: The job drops an in-use flag that the text does not back
The job SHALL give `in-use` via `item_names_tool` when `title` or `_person_text(body)` names the tool URL repository/package name or `reply.tool_name`, even when `in_use` is false. If `in_use` is true and the title and the body name no tool of the reply, the job SHALL drop the flag, keep the verdict of the reply, and write the check, unless the inventory holds the tool.

#### Scenario: The model gives no flag
- **WHEN** the body names the tool, the reply holds `in_use` false, and the inventory does not hold the tool
- **THEN** the check gets the verdict `in-use` via `item_names_tool`, while unnamed tools keep `covers`

#### Scenario: The text does not name the tool
- **WHEN** the reply holds `in_use` true, the title and the body name no tool of the reply, and the inventory does not hold the tool
- **THEN** the check keeps the verdict `covers`, and refine asks its question
