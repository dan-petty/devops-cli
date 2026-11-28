# Delta Specification: configured-service-urls

## REMOVED Requirements

### Requirement: A URL error text never holds the configured URL
**Reason**: Removed unused helper `_parse_and_validate_scheme` from `src/devops_cli/core/validation.py` as part of dead-code cleanup (#5148).
**Migration**: No caller remains for `_parse_and_validate_scheme`; `normalize_ollama_base_url` and `QdrantClient` retain their direct error-masking checks.
