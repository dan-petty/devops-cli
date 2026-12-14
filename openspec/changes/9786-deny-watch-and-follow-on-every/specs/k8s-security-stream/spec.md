# Spec Delta

## ADDED Requirements

### Requirement: The CLI bounds the duration of security-stream

The CLI bound of `--duration` of `devops k8s security-stream` SHALL be 1 to 3600. The MCP tool `k8s_security_stream` SHALL publish no `duration` (see the capability `mcp-generated-tool-options`).

#### Scenario: The CLI keeps its own bound

- **WHEN** the `cli` fixture runs `k8s security-stream --duration 31 --simulate`
- **THEN** the exit code is 0, because the CLI bound is 1 to 3600

## REMOVED Requirements

### Requirement: The MCP tool bounds the duration of security-stream

**Reason**: The tool publishes no `duration`, because `duration` acts only with `follow` and the tool publishes no `follow`. A call that gives `duration` fails with `HALLUCINATED_PARAM`, not `OUT_OF_RANGE`, so the bound 1 to 30 and its scenario "A duration of 31 is refused" are no longer true. The scenario "The CLI keeps its own bound" moves to the new requirement above.

**Migration**: No action. The CLI keeps `--duration` with the bound 1 to 3600.
