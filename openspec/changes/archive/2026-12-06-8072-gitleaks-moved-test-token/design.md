# Design

## Decisions

1. **Pass target `.` and optional `--config <tree>/.gitleaks.toml` for non-isolated directory scans in `GitleaksScanner.build_command`**: `BaseSecurityScanner._resolve_cwd` already sets `cwd` to the target directory. Passing `.` makes Gitleaks report tree-relative paths that match `.gitleaks.toml` allowlist patterns such as `^tests/`.
2. **Thread `_isolated=isolated` from `GitleaksScanner.scan` to `build_command`**: Guarantees isolated review scans (`isolated=True`) never read a scanned tree's `.gitleaks.toml` and continue using `CONST_REVIEW_SCAN_GITLEAKS_CONFIG` and an empty `--gitleaks-ignore-path`.
3. **Keep single-file `Path` targets unchanged**: Preserves existing `run_gitleaks_scan(file_path)` recordings in `tests/security/test_security_gitleaks.py`.

## Rejected alternatives

- **Keep absolute target path and pass `--config <tree>/.gitleaks.toml`**: Rejected because Gitleaks prefixes output paths with the absolute target path, preventing `^tests/` from matching.
- **Filter `tests/` findings in Python after `gitleaks` finishes**: Rejected because it duplicates `.gitleaks.toml` logic and masks configuration behavior.
- **Apply the scanned tree's `.gitleaks.toml` to isolated review scans**: Rejected because an untrusted tree could allowlist every path (`tests/review/test_review_untrusted_tree.py`).
