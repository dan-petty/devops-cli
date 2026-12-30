# Spec Delta

## MODIFIED Requirements

### Requirement: The model proposes in-use and the job confirms it
The reply MAY hold `in_use`. The job SHALL set `in-use` via `item_names_tool` when the verdict is `covers` or `partly`, no ADR rejected the tool, and either the text names the tool URL/`reply.tool_name` or `in_use` is true with inventory matching. The job SHALL ignore its block and refine section, and name the tool in the check.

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
