## MODIFIED Requirements

### Requirement: Shadow mode records the band only
The `alternatives.reply_fixable` decision point SHALL run in mode `shadow` and record the band of its rule with no change to the job behavior: the off-path return follows the `fixable_codes` table of `alternatives_cuts.json`, as in mode `off`, and the band recorded is `review` when the reason code differs from the earlier code and `continue` when it repeats. In mode `on` the rule alone decides.

#### Scenario: Shadow records a band and keeps the 3-day wait
- **WHEN** the mode of `alternatives.reply_fixable` is `shadow` and the run stops with a code that the `fixable_codes` table does not list, such as `schema_broken`
- **THEN** the result line holds the band `continue`, the job makes no second model call and sets the next try 3 days later

#### Scenario: Shadow keeps the off-path return on a repeated fixable code
- **WHEN** `alternatives.reply_fixable` runs in mode `shadow` with `earlier_code` equal to a code of the `fixable_codes` table, and the reply is refused with that code again
- **THEN** the job executes the one return as in mode `off`, records `band` as `continue` when the second reply is also refused, and in mode `on` executes zero returns

#### Scenario: Shadow records the band of a fixable refusal and returns once
- **WHEN** the mode is `shadow`, a reply is refused with a code that the `fixable_codes` table lists, the job record holds no earlier refusal with that code, and the second reply is valid
- **THEN** the result line holds the band `review` and `returns=1`, and the check is written
