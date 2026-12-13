## MODIFIED Requirements

### Requirement: Kept categories
The command MUST fail the `json-` row of a category in `DEFAULT_SEARXNG_CATEGORIES` that returns no hit, and the output MUST name the category. The command MUST also fail the row `json-general` when no hit of its reply comes from an engine outside `wikipedia` and `wikidata`, and the output MUST name both engines.

#### Scenario: A category has no hit
- **WHEN** the service returns no hit for the category `science`
- **THEN** the command exits 1 and the output names `science`.

#### Scenario: The general category has only an article
- **WHEN** the reply of the row `json-general` holds one hit, whose engine is `wikipedia`
- **THEN** the command exits 1 and the output names `wikipedia` and `wikidata`.

#### Scenario: The general category has a web hit
- **WHEN** the reply of the row `json-general` holds a hit whose engine is `wikipedia` and a hit whose engine is `duckduckgo`
- **THEN** the row passes.

### Requirement: Engines that stay off
The command MUST fail a row whose reply names an engine that must stay off in `results` or in `unresponsive_engines`. The engines are `brave`, `braveapi`, `google`, `bing`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`, matched as a prefix. The output MUST name the engine.

#### Scenario: A keyed engine is on
- **WHEN** a reply holds a hit whose engine is `google`
- **THEN** the command exits 1 and the output names `google`.

#### Scenario: A suspended engine is listed as unresponsive
- **WHEN** `unresponsive_engines` of a reply holds the engine `bing`
- **THEN** the command exits 1 and the output names `bing`.

#### Scenario: A Stack Exchange engine is listed as unresponsive
- **WHEN** `unresponsive_engines` of a reply holds the engine `stackoverflow`
- **THEN** the command exits 1 and the output names `stackoverflow`.

#### Scenario: The kept general engine is not off
- **WHEN** a reply holds a hit whose engine is `duckduckgo`
- **THEN** the command exits 0 and the output names no engine that must stay off.
