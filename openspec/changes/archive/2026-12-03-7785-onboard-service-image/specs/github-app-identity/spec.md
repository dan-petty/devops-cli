## ADDED Requirements

### Requirement: The onboard round of the Service asks for its own permissions
As the App, each token request inside `run_onboard_for_repo` SHALL ask for `CONST_GITHUB_APP_ONBOARD_TOKEN_PERMISSIONS`: each permission of `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and `issues`, `pull_requests` and `workflows` with the level `write`. A token request after the round SHALL ask for the set of the Service again.

#### Scenario: The token requests of one round and of the request after it
- **WHEN** a test in `tests/github/onboard/test_service_onboard.py` runs `run_onboard_for_repo` as App 1001 on installation 42 over the onboard fakes, and then asks for a token outside the round
- **THEN** the fake GitHub receives 2 token requests: the first asks for `actions`, `checks`, `environments`, `metadata` and `secrets` read and `administration`, `contents`, `issues`, `pull_requests` and `workflows` write, and the second asks for the set of the Service

### Requirement: Each permission set keeps its own token
The process SHALL keep one installation token for each permission set that it asks for. A change of the phase scope SHALL mint no token while the kept token of the new scope is not due for renewal.

#### Scenario: Two scopes in turn
- **WHEN** a test in `tests/github/test_github_app_identity.py` acts as the App and asks for a token outside a phase scope, inside the `prepare` scope, outside it, and inside it again
- **THEN** the fake GitHub receives 2 token requests, and the tokens alternate: the token of the Service, then the token of the scope, two times
