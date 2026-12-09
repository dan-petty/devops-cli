# Design

## Decisions
- Add `/etc/mime.types` to `_ALLOWED_FILES`. The list already holds the other system files that the Python standard library reads, such as `/etc/os-release`.
- The new test resets the state of `mimetypes` with `monkeypatch`, so it makes a first lookup in any test order and restores the state after it.

## Rejected alternatives
- Import `mimetypes` and call `mimetypes.init` in the conftest before the guard is installed. It depends on the order of the conftest and hides the cause, and the next library change can break it again.
- Fake `mimetypes` in each test that reaches `detect_language`. It adds a fake to many tests for one read-only system file.
