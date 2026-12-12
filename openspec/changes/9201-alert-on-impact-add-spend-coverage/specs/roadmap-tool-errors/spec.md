## MODIFIED Requirements

### Requirement: Tool error alert

A Prometheus rule `RoadmapToolErrorsRise` SHALL fire when the 24-hour error ratio of a tool in a row is at least 2 times its 7-day ratio of the day before, and the 24 hours hold at least 50 calls, at least 10 errors and a ratio of at least 0.05. It SHALL wait 1 hour before it fires.

#### Scenario: Rule fires and stays quiet

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a 3-times rise with 60 calls, and of the same rise with 40 calls
- **THEN** the command exits 0, the rule is quiet at the 187th hour and fires at the 188th hour for the 60-call case, and it stays quiet at the 192nd hour for the 40-call case

#### Scenario: 3 refused calls in 312 calls stay quiet

- **WHEN** the promtool case holds a baseline of 0.23 % that rises to 0.96 %, with 3 refused calls in 312 calls
- **THEN** the rule stays quiet at the 192nd hour, because the 24 hours hold fewer than 10 errors and a ratio under 0.05

#### Scenario: 10 errors of 4 percent stay quiet and 14 errors of 6 percent fire

- **WHEN** the promtool case holds a baseline of 1 % that rises to 4 % with 10 errors in 240 calls, and the same rise to 6 % with 14 errors in 240 calls
- **THEN** the rule stays quiet at the 192nd hour for the first, because its 24-hour ratio is under 0.05, and fires at the 193rd hour for the second
