## ADDED Requirements

### Requirement: Service job artifacts
The store module SHALL register content kind `artifacts` for private bucket `reports-private` with prefix `artifacts/`, and `publish_artifact` MUST refuse, with a reason and before any request, when `artifacts.enabled` is false, when the job is not in `artifacts.jobs`, or when the masked text is over `artifacts.max_bytes`.

#### Scenario: Published artifact
- **WHEN** A test publishes text that holds a secret for an enabled job.
- **THEN** The object key is `artifacts/<owner>/<name>/<job>/<item>/<file>` in `reports-private` and the uploaded bytes hold no secret.

#### Scenario: Disabled setting
- **WHEN** A test publishes with `artifacts.enabled` false.
- **THEN** The call raises an error that names `artifacts.enabled` and the store gets no request.
