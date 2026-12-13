## ADDED Requirements

### Requirement: The AI counter texts name their labels

The text of `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total` SHALL name the label `request_type`, and the text of `devops_cli_ai_model_answers_total` SHALL name the label `served`.

#### Scenario: The instrument texts name the new labels

- **WHEN** a test reads the descriptions of the four AI instruments in `INSTRUMENTS`
- **THEN** the text of the three counters holds `request_type`, and the text of the answer counter holds `served`
