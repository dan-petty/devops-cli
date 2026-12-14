## ADDED Requirements

### Requirement: The listing gives the issue lead time at the 50th and 85th percentiles by nearest rank
The shipped review catalog SHALL define `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` on the shared `repos/{repo}/issues?state=all` listing read, computing the nearest-rank 50th and 85th percentiles in hours over issues closed as `completed` inside the window and leaving out pull requests, `not_planned` closes, and closes outside the window.

#### Scenario: Twenty completed issues and excluded records
- **WHEN** the `jq` value and `n` programs of `listing.issue_lead_time_p50` and `listing.issue_lead_time_p85` run over 20 completed issues with lead times of 1 h to 20 h plus one `not_planned` close, one pull request, and one issue closed before the window
- **THEN** p50 is 10, p85 is 17, and `n` is 20 for each fact

#### Scenario: Empty window gives no value
- **WHEN** the `jq` value programs run over a listing with no completed issue closed in the window
- **THEN** each value program gives `empty` rather than 0, and `n` is 0
