## ADDED Requirements

### Requirement: A safe write that GitHub did not apply is sent again
`run_gh` SHALL read back a `gh api` REST PATCH, PUT or DELETE that failed with stderr `unexpected end of JSON input`, with one GET of the same endpoint, and SHALL send the write again only when the read-back shows that GitHub did not apply it: a PATCH or PUT whose answer differs in a comparable field, or a DELETE of a path with a GET route whose read-back answers HTTP 200. It SHALL stop after `max_retries` resends.

#### Scenario: The read-back answers another title
- **WHEN** a fake `gh` answers `gh api -X PATCH repos/octo/repo/issues/7 -f title=x` with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET answers the issue with `"title": "y"`
- **THEN** `run_gh` sends the PATCH one more time and returns the second answer, and `uv run pytest tests/github -k "truncated_reply"` passes

#### Scenario: The deleted object is still there
- **WHEN** a fake `gh` answers `gh api -X DELETE repos/octo/repo/issues/comments/5` with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET of `repos/octo/repo/issues/comments/5` answers the comment with exit 0
- **THEN** `run_gh` sends the DELETE one more time and returns the second answer

### Requirement: A safe write that GitHub applied is not sent again
`run_gh` MUST NOT send the write again when every comparable field of the read-back answer equals the field that the write sent. It SHALL return the read-back body with exit 0.

#### Scenario: The read-back answers the written title
- **WHEN** a fake `gh` answers the PATCH with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET answers the issue with `"title": "x"`
- **THEN** `run_gh` sends the PATCH once and returns the read-back body with return code 0

### Requirement: A read-back that proves nothing stops the write
`run_gh` MUST NOT send a safe write again when the read-back fails, when the answer holds no comparable field, or when the write sent no field to compare. It SHALL return the failure of the write.

#### Scenario: The read-back cannot be read
- **WHEN** a fake `gh` answers the PATCH with the truncated reply and the read-back GET with exit 1 and stderr `gh: Server Error (HTTP 502)`
- **THEN** `run_gh` sends the PATCH once and returns the failure

#### Scenario: The read-back holds no comparable field
- **WHEN** a fake `gh` answers `gh api -X PUT repos/octo/repo/actions/secrets/NAME --input -`, whose body is `{"key": "k", "encrypted_value": "v"}`, with the truncated reply, and the read-back GET answers `{"name": "NAME"}`
- **THEN** `run_gh` sends the PUT once and returns the failure

### Requirement: A PATCH or PUT whose read-back answers 404 is not sent again
`run_gh` MUST NOT send a PATCH or a PUT again when its read-back answers HTTP 404.

#### Scenario: The read-back of a PATCH answers 404
- **WHEN** a fake `gh` answers `gh api -X PATCH repos/octo/repo/issues/7 -f title=x` with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET answers 404
- **THEN** `run_gh` sends the PATCH once and returns the failure

### Requirement: A DELETE whose object is gone is not sent again
`run_gh` MUST NOT send a DELETE again when its read-back answers HTTP 404. It SHALL return exit 0 with empty stdout.

#### Scenario: The deleted object is gone
- **WHEN** a fake `gh` answers `gh api -X DELETE repos/octo/repo/issues/comments/5` with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET of `repos/octo/repo/issues/comments/5` answers 404
- **THEN** `run_gh` sends the DELETE once and returns exit 0 with empty stdout

#### Scenario: A deleted git ref is read at the exact path
- **WHEN** a fake `gh` answers `gh api -X DELETE repos/octo/repo/git/refs/heads/topic` with exit 1 and stderr `unexpected end of JSON input`, and the read-back GET of `repos/octo/repo/git/ref/heads/topic` answers 404
- **THEN** `run_gh` sends the DELETE once, sends no GET of `git/refs/heads/topic`, and returns exit 0 with empty stdout

### Requirement: A DELETE of a path with no GET route is not sent again
`run_gh` MUST NOT send a read-back for a DELETE whose path has no GET route of the same object, and MUST NOT report it as applied. It SHALL send the DELETE once and return the failure.

#### Scenario: A truncated reply to a label removal
- **WHEN** a fake `gh` answers `gh api -X DELETE repos/octo/repo/issues/7/labels/bug` with exit 1 and stderr `unexpected end of JSON input`
- **THEN** `run_gh` sends one request, sends no read-back, and returns the failure with exit 1

### Requirement: A REST POST is not sent again after a truncated reply
`run_gh` MUST NOT send a REST POST again after a truncated reply, whether gh takes the method from `-X POST` or from fields with no method. It SHALL send no read-back for it.

#### Scenario: A truncated reply to a POST
- **WHEN** a fake `gh` answers `gh api -X POST repos/octo/repo/issues -f title=x` with exit 1 and stderr `unexpected end of JSON input`
- **THEN** `run_gh` sends one request and returns the failure

### Requirement: A GraphQL mutation is not sent again after a truncated reply
`run_gh` MUST NOT send a GraphQL mutation again after a truncated reply. It SHALL send no read-back for it.

#### Scenario: A truncated reply to a mutation
- **WHEN** a fake `gh` answers `gh api graphql -f query=mutation { addStar(input: {}) { clientMutationId } }` with exit 1 and stderr `unexpected end of JSON input`
- **THEN** `run_gh` sends one request and returns the failure
