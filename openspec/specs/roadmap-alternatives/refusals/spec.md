# roadmap-alternatives/refusals Specification

## Purpose
The refusal of an alternatives check: its reason code, its record, its return to an earlier Status, and the log of its refused URLs.

## Requirements

### Requirement: Refusal reason code on the result line
The alternatives job SHALL write a stable reason code of a refused reply in the `reason` field of its result line.

#### Scenario: A refused reply names its reason code
- **WHEN** the job refuses a reply whose reason is the message `alternatives_reason_no_search`
- **THEN** the result line holds `result=refused` and `reason=no_search`

### Requirement: Last refusal code in the job record
The alternatives job SHALL keep the reason code of the last refused reply in the item's job record.

#### Scenario: A refusal writes its code beside the error class
- **WHEN** the job refuses a reply with the reason code `no_search`
- **THEN** the job record holds `alternatives.failed_reason=no_search` and keeps `alternatives.failed_error=RefusedReply`

### Requirement: One return for a fixable refusal
The alternatives job SHALL send a fixable refusal back to the model exactly once, with the reason, when the point's mode is `on`.

#### Scenario: A form refusal returns once and a valid reply records a verdict
- **WHEN** the mode of `alternatives.reply_fixable` is `on`, the reply is refused with the form code `no_tool`, and the job record holds no earlier refusal with that code
- **THEN** the rule gives the band `review`, `output_check` sends the reason back once, and a valid second reply records a verdict

### Requirement: No return for a repeated reason
The alternatives job MUST NOT send a refusal back when its reason code equals the code in the item's job record.

#### Scenario: The same reason code twice
- **WHEN** the reply is refused with a code that the item's job record already holds
- **THEN** the rule gives the band `continue`, the job makes no second model call and sets the next try 3 days later

### Requirement: 3-day wait for a not-fixable refusal
The alternatives job SHALL keep the 3-day wait for a refusal whose reason is not a schema or form error.

#### Scenario: A timeout reason waits 3 days
- **WHEN** the run stops on `UsageLimitExceeded`, or the reply is cut by the output limit
- **THEN** the code is not fixable, the rule gives the band `continue`, the job makes no second model call and sets the next try 3 days later

### Requirement: Return inside the attempt budget
The alternatives job MUST keep the one return inside the 10 searches and 30 fact reads of the attempt.

#### Scenario: The return stops at the budget
- **WHEN** the job makes the one return after a fixable refusal and the model calls `search_web` past the 10th search
- **THEN** the tool answers the call as text with no search, and the attempt reports at most 10 searches and 30 fact reads

### Requirement: A failed check logs its answered searches and its returns
The alternatives job SHALL keep in each failure of an agent run the number of searches that a provider answered before the failure, and the number of times that the run sent a refused reply back to the model. It SHALL write the two numbers in the `searches` and `returns` fields of the result line of the failure. A search that no provider answered and a refused query SHALL NOT count. A skip-class failure SHALL log 0 for both.

#### Scenario: A refused reply after two answered searches
- **WHEN** the job refuses a reply for reason `url` after the run made two answered searches
- **THEN** the failure holds the count 2, and the result line holds `result=refused`, `reason=url` and `searches=2`

#### Scenario: One answered and one unanswered search
- **WHEN** no provider answers the first search of a run, a provider answers the second, and the job refuses the reply
- **THEN** the result line holds `searches=1`

#### Scenario: A run that stopped after a search
- **WHEN** the run makes one answered search and then stops at its usage limit
- **THEN** the result line holds `result=refused`, `reason=timeout` and `searches=1`

#### Scenario: Each other failure after a search
- **WHEN** the run makes one answered search, and then its model call fails, the item body holds an unpaired marker, or the read of the tools in use fails
- **THEN** the result line holds `searches=1`

#### Scenario: A refusal after a return
- **WHEN** the job sends a `not-applicable` reply back to the model, and then refuses the next reply for reason `url`
- **THEN** the result line holds `result=refused`, `reason=url` and `returns=1`

### Requirement: A url refusal logs each refused URL
When the alternatives job refuses a reply for reason `url`, it SHALL log one WARNING for each source URL of the reply that no tool of the run returned, with the item number, the reason code `url` and the URL. It SHALL log no such line for a source that a tool returned, or for a refusal for another reason.

#### Scenario: A reply cites two URLs that no tool returned
- **WHEN** a reply of item #1 cites a search result, `https://example.com/tool` and `https://example.com/other`, and no tool returned the last two
- **THEN** the log holds two WARNING lines with `#1` and `url`, one for each of the two URLs, and no line names the search result

#### Scenario: A tool with no facts
- **WHEN** the job refuses a `covers` reply for reason `no_facts`
- **THEN** the log holds no WARNING line for reason `url`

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
