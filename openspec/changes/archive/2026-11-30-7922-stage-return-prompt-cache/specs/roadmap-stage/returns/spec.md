## ADDED Requirements

### Requirement: A stage return reads the Claude prompt cache
A plan run of a model of a Claude gateway group SHALL send the plan request as two text parts with `cache_control` on the first. The first part SHALL be the same in each plan run of an item, and the joined parts SHALL be the request. Each other model SHALL get the request as one text.

#### Scenario: A return of a Claude plan run
- **WHEN** the checks refuse a reply and the request goes back with `previous` and `problem`
- **THEN** the first part is the first part of the first plan run, and the second part holds `previous` and `problem`

#### Scenario: A model that takes no cache break
- **WHEN** a plan run uses a model of another group
- **THEN** the user prompt is the request as one text
