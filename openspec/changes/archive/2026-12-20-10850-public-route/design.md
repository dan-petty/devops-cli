# Design

## Decisions
- Add the route first and remove the Traefik objects later: the tunnel switch then loses no delivery.
- The timeout of 10 seconds follows the time that GitHub waits for an answer.

## Rejected alternatives
- Replace the Ingress in one change: the Gateway would hold no route when the Application moves, and Traefik would hold none either.
