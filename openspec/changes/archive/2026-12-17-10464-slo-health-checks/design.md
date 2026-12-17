# Design

## Decisions

Each selector of the two Sloth specs holds `api_key_alias!="litellm-internal-health-check"`. LiteLLM
sets this alias on the requests of its background health checks. A series with no `api_key_alias`
label still matches.

## Rejected alternatives

- Turn off `background_health_checks` of the gateway: routing uses the health state of each
  deployment.
- A recording rule that subtracts the health checks: it adds a rule group for what one matcher does.
