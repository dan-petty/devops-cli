# Design: Correct stage Job shared-budget texts (#9798)

## Decisions

- Reference `service.github_requests_per_hour` across `settings.py`, generated configuration docs, `roadmap-stage/job` spec, and Prometheus alert rule tests.
- Keep quiet concurrent stage Jobs in the alert rule fixture at 420 requests/hour (below 90% of 500 = 450) while the firing instance sends 960 requests/hour.
