## ADDED Requirements

### Requirement: The period record of an SLO counts events
The renderer SHALL record `slo:sli_error:ratio_rate4w` of each Sloth SLO as the error events of the
period over the events of the period. A 5-minute window with no event SHALL NOT change it.

#### Scenario: An idle window leaves the ratio a number
- **WHEN** the callers of the gateway send no request for 30 minutes, and then send requests again
- **THEN** the 4-week error ratio of SLO 3 and SLO 4 is a number
