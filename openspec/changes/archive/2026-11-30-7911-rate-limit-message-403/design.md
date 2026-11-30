# Design

## Decisions

- `is_rate_limited` also reads the message of a 403 through `names_rate_limit`, over `CONST_GITHUB_RATE_LIMIT_PATTERNS` and `CONST_GITHUB_SECONDARY_RATE_LIMIT_PATTERNS`. The session retry, the hold of the identity and the error class all call `is_rate_limited`, so one condition corrects the three.
- The rate limit stays first in `_HTTP_CLASSES`, so the rule of #2474 applies only to an answer that names no rate limit.
- The wait is the one of `retry_delay`: with no header and quota left, at least `DEFAULT_GH_SECONDARY_RATE_WAIT`, 60 s, which is the minute GitHub asks for.

## Rejected alternatives

- Halt only on a message that names a suspension, and delete `_refused_write`: GitHub documents no message for a suspended installation, so an unknown refusal text would let the Service continue to send writes (#2474).
- Exempt App JWT requests from the refusal rule: the token mint `POST /app/installations/<id>/access_tokens` uses the App JWT, and a suspended installation must halt there (`tests/github/test_github_app_identity.py`).
- Catch the error in `redeliver_failed_deliveries`: it hides the answer for one row, and each other write still halts on it.
