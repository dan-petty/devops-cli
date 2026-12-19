# Design

## Decisions
- Two new review facts beside the Traefik facts, because both proxies serve traffic.
- With no 5xx series, the share is 0.

## Rejected alternatives
- A configuration setting for the tunnel Service: `--service` already sets it.
