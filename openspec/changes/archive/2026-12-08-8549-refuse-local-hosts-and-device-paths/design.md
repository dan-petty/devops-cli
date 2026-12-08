# Design

## Decisions
1. **Three scoped gitleaks rules in `.gitleaks.toml`**:
   - `local-network-name`: matches host names ending in `.local` outside `.py` files, `CHANGELOG.md`, and `.gitleaks.toml`, allowlisting `cluster.local` domains.
   - `local-network-name-python`: matches `.py` files only when the `.local` host directly follows quotes, `//`, or `@`, so attribute accesses such as `threading.local()`, `self.local`, and `TrialReason.LOCAL` pass without per-symbol allowlist sprawl.
   - `device-path`: matches `/dev/...` paths while allowlisting Linux pseudo-devices, Bash socket prefixes (`/dev/tcp/`, `/dev/udp/`), `CHANGELOG.md`, and `.gitleaks.toml`.
2. **Policy doc alignment**: Update rule 8 of `SECURITY.md` to name `local-network-name` and `device-path` and drop the blanket person-review wording.

## Rejected alternatives
- **Whole-tree `private-data.yml` workflow**: Scans existing tree entries outside changed commits and would fail on unrelated pre-existing attributes and address defaults.
- **Extend `tests/invariants/test_committed_addresses.py`**: Whole-tree scans add custom code and fail on existing non-private attributes.
