# Spec Delta

## ADDED Requirements

### Requirement: A key replacement deletes the old key after the rollout

In a key replacement, `devops k8s bootstrap-roadmap-key` SHALL send the first `POST /key/delete` only after `kubectl rollout status` of `deployment/roadmap-service` has passed. A failed rollout SHALL stop the run before any delete or alias update, and the error SHALL name the step `push the Secret`.

#### Scenario: The delete waits for the rollout

- **WHEN** the command replaces a key with `--force`
- **THEN** the `kubectl rollout status` call for `deployment/roadmap-service` comes after the `kubectl rollout restart` call and before the first request to `/key/delete`

#### Scenario: A failed rollout stops the replacement

- **WHEN** the command replaces a key with `--force` and `kubectl rollout status` exits non-zero
- **THEN** the command exits with a status that is not 0, the error names the step `push the Secret`, and the gateway receives no request to `/key/delete` and no request to `/key/update`

### Requirement: The key bootstrap docs state the wait

The `devops/roadmap-service-llm-key` bullet of `k8s/README.md` SHALL state that the command waits for the rollout of the Deployment before it deletes the old key, and SHALL NOT state that the command does not wait for the new pod.

#### Scenario: The README states the wait

- **WHEN** a reader looks for the wait in the `devops/roadmap-service-llm-key` bullet of `k8s/README.md`
- **THEN** the bullet says that the command waits for the rollout, and `git grep "does not wait for the new pod" -- k8s` prints nothing
