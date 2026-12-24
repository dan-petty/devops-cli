# Tasks

## 1. Behavior: log the repository of a dropped unmanaged delivery

Kind: behavior.

- [x] 1.1 Add `test_an_unmanaged_repository_record_names_the_repository_only_after_a_valid_signature` to `tests/server/test_server_service.py`, next to `test_an_event_of_an_unmanaged_repository_is_acknowledged_and_starts_nothing`. Use `caplog` at `logging.INFO` for `ROUTER_LOGGER`, an app from `create_service_app` with `_make_settings(repos=[REPO_A])` and `webhook_secret="secret-1"`, and `JsonLogFormatter` as `test_one_delivery_writes_one_record_with_its_six_keys_and_no_secret` does. Send a validly signed `issues` delivery with id `unmanaged-record-1` and payload `_event_payload() | {"repository": {"full_name": "example-org/unmanaged"}}`. Assert that the answer is HTTP 200 with `{"status": "unmanaged_repository"}`, that the answer text contains no `example-org/unmanaged`, and that its formatted log record has `repo` `example-org/unmanaged`, `event` `issues`, `delivery` `unmanaged-record-1` and `outcome` `rejected`. Then call `caplog.clear()` to drop the record of the valid delivery, send the same payload with a signature of `secret-2` and with no signature header, and assert HTTP 401 and that no formatted record contains `example-org/unmanaged` and no record has `repo`.
  Verification: `$ uv run pytest -n 4 tests/server/test_server_service.py` (the new test fails on the tree before task 1.2)
- [x] 1.2 In `src/devops_cli/server/routes/webhooks.py`, add the `delivery: _Delivery` parameter to `_authenticated_payload` (`:660`) and set `delivery.repo = payload.repository.full_name if payload.repository is not None else None` right after `model_validate_json` succeeds and before `_installation_refusal` (`:678`). Pass `delivery` in the call from `_read_and_route` (`:816`), and remove the duplicate assignment at `:819`. Update the docstring of `_Delivery` (`:510`) and of `_authenticated_payload` to say that the repository name of the record comes only from a validly signed and validated payload. Keep the unmanaged reply `_acknowledged("unmanaged_repository", CONST_SERVICE_OUTCOME_REJECTED)` (`:684`) unchanged.
  Verification: `$ uv run pytest -n 4 tests/server/test_server_service.py`

## 2. Documents: find the dropped repositories in Loki

Kind: other.

- [x] 2.1 In the Webhook route subsection of `docs/CLUSTER.md`, after the paragraph that describes the 200 `unmanaged_repository` answer (`:142`), add a short paragraph in ASD-STE100 with the LogQL query `{namespace="devops"} | json | logger="devops_cli.server.routes.webhooks" | outcome="rejected" | repo != "" | line_format "{{.repo}} {{.event}} {{.delivery}}"`. Say that the query shows the repositories of the dropped deliveries, that `repo` comes only from a request with a valid signature, and that a reader compares each value with `service.repos` and `infra.repos`.
  Verification: `$ uv run devops docs check && uv run vale docs/CLUSTER.md`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11294-name-the-repository-of-a-dropped`.
- Pending an agent: run `uv run pytest -n 4 tests/server/test_server_service.py` on `origin/main` after the merge and post one comment on the item with the result.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
