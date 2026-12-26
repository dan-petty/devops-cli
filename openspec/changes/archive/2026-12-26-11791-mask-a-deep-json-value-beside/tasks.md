# Tasks

## 1. Change the mask

- [x] 1.1 Add `test_nested_json_beside_an_export_line_is_masked` for depths 0 through 7, the two orders and the two ways to write a quote mark.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k nested_json`
- [x] 1.2 Mask the deepest document first in `_mask_nested_json_strings`, and read a run of backslashes as a whole in `_VALUE_CHAR`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py -k nested_json`
