# Spec Delta

## ADDED Requirements

### Requirement: The warning of a reply that failed the schema names its first violations
When the reply of a refine model call failed the schema, the warning SHALL give the path, the type and the message of at most `CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN` violations. It SHALL hold no text of the reply.

#### Scenario: A reply that fails the schema names its first violations
- **WHEN** the reply for an item holds the key `leaked_model_key`, which the schema forbids
- **THEN** the warning holds `First violations:` and `leaked_model_key (extra_forbidden)`, and no text of the reply
