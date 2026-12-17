## ADDED Requirements

### Requirement: Gateway SLOs count no health check
Each selector of the Sloth specs of SLO 3 and SLO 4 SHALL leave out the series whose `api_key_alias`
is `litellm-internal-health-check`. No caller makes these requests. The facts of the project review
for SLO 3 and SLO 4 SHALL leave out the same series.

#### Scenario: Health checks do not hide a failing gateway
- **WHEN** caller requests fail or end at 60 s or later above the objective, and many health checks
  end well
- **THEN** the burn rate alerts of the SLO fire
