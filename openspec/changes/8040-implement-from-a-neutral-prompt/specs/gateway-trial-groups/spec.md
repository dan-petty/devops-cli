## MODIFIED Requirements

### Requirement: Hosted group constants include the three trial groups

`CONST_AI_GATEWAY_HOSTED_MODELS` SHALL include `qwen3.8-flash`, `qwen3.8-max-0902`, `auto-code`, and their OpenRouter route strings so requests classify them as hosted gateway groups.

#### Scenario: Settings validate hosted trial groups

- **WHEN** tests check `CONST_AI_GATEWAY_HOSTED_MODELS` in `tests/config/test_settings.py`
- **THEN** all three trial groups are present in `CONST_AI_GATEWAY_HOSTED_MODELS`
