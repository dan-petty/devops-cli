# Tasks

## 1. A token for the repository of a part (behavior)

- [x] 1.1 Write the failing test of a token request, a REST request and a `gh` child inside and outside the scope.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py`
- [x] 1.2 Add `token_repository_scope` and give the repository of the scope to `configured_app` and to the key of the token cache.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_app_identity.py tests/core/test_process.py`

## 2. The filing of a part (behavior)

- [x] 2.1 Write the failing tests with the settings of a refine pod: each write with a token of its repository, a refused comment, a rate limit after the create, and a round with a second item.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py`
- [x] 2.2 Scope each read and write of a part in another repository, record each new issue before its later writes, and fail the attempt when a write fails.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py`

## 3. Documents

- [x] 3.1 Update `docs/roadmap/refine.md` and ADR 0059, and regenerate the reference documents.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, read the result lines and the `refine.deferred` record of the next item that defers a part to another repository, and post one comment on the item with the new issue and its Priority.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
