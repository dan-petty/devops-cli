## ADDED Requirements

### Requirement: The period record of an SLO counts events
The renderer SHALL record `slo:sli_error:ratio_rate4w` of each Sloth SLO as the error events of the
period over the events of the period. A 5-minute window with no event SHALL NOT change it.

#### Scenario: An idle window leaves the ratio a number
- **WHEN** the callers of the gateway send no request for 30 minutes, and then send requests again
- **THEN** the 4-week error ratio of SLO 3 and SLO 4 is a number

### Requirement: The review facts of the gateway SLOs count no health check
The facts of the project review for SLO 3 and SLO 4 SHALL leave out the series whose
`api_key_alias` is `litellm-internal-health-check`, as the Sloth specs of the two SLOs do.

#### Scenario: One value for each SLO
- **WHEN** the project review reads SLO 3 and SLO 4
- **THEN** each selector of the two facts holds the matcher of the health checks
