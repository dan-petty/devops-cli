## ADDED Requirements

### Requirement: Rule mode returns each code of the fixable table once
The alternatives job SHALL send a refused reply back to the model exactly once, with the retry message of its reason code, when the point's mode is not `on` and the reason code is in the `fixable_codes` table of `alternatives_cuts.json`. `_OutputChecker.check` MUST NOT list returnable codes apart from that table, and the job MUST NOT send a refusal back when the table does not list its reason code.

#### Scenario: A `no_tool` reply gets one return in rule mode
- **WHEN** the mode of `alternatives.reply_fixable` is `rule`, a reply gives the verdict `covers` with no tool, and the job record holds no earlier refusal with that code
- **THEN** `output_check` sends the `alternatives_retry_no_tool` message back once, the model receives one more request, a valid second reply writes the check, and the result line holds `returns=1`

#### Scenario: A `url` reply gets one return in rule mode
- **WHEN** the mode is `rule`, a reply cites `https://example.com/invented`, no tool returned that URL, and the job record holds no earlier refusal with that code
- **THEN** `output_check` sends the `alternatives_retry_url` message back once with that URL, the model receives one more request, a valid second reply writes the check, and the result line holds `returns=1`

#### Scenario: A code the table does not list gets no return
- **WHEN** the mode is `rule`, the `fixable_codes` table holds no `url`, and a reply cites `https://example.com/invented` that no tool returned
- **THEN** the rule gives the band `continue`, the job makes no second model call and sets the next try 3 days later

### Requirement: A fixable code has a retry message of its own
The alternatives job SHALL send on its one return a retry message of the refused code, and MUST NOT send the `alternatives_reason_*` refusal text as that message. The `no_tool` message SHALL name the verdict of the reply, and the `url` message SHALL name a URL of the reply that no tool returned.

#### Scenario: The retry message of `no_tool` names the verdict
- **WHEN** the mode is `rule` and a reply gives the verdict `covers` with no tool
- **THEN** the message sent back is `alternatives_retry_no_tool` with the verdict `covers`, and it is not `alternatives_reason_no_tool` with that verdict

#### Scenario: The retry message of `url` names the refused URL
- **WHEN** the mode is `rule` and a reply cites `https://example.com/invented` that no tool returned
- **THEN** the message sent back is `alternatives_retry_url` with `https://example.com/invented`, and it is not `alternatives_reason_url` with that URL

### Requirement: A schema-broken run is no fixable refusal
The `fixable_codes` table of `alternatives_cuts.json` MUST NOT list `schema_broken`. A run that stops on a reply that broke the output schema SHALL get the band `continue` and no return, and the failure SHALL keep the 3-day wait.

#### Scenario: A run that breaks the output schema
- **WHEN** the mode of `alternatives.reply_fixable` is `rule` and the reply of the model breaks the output schema until the output retries are spent
- **THEN** the failure has the reason code `schema_broken`, the result line holds `band=continue` and `returns=0`, the model received 3 requests, and the job makes no second run and sets the next try 3 days later
