## ADDED Requirements

### Requirement: Private tmpdir cleanup removes all remaining folders when one fails
`_remove_private_tmpdirs` SHALL attempt `cleanup()` on every recorded private `TMPDIR` folder even if one folder raises `OSError`, and SHALL re-raise the first `OSError` after attempting all folders.

#### Scenario: First folder raises ENOTEMPTY while second folder still cleans up
- **WHEN** two private `TMPDIR` folders are recorded and the first raises `OSError(ENOTEMPTY)` during `_remove_private_tmpdirs`
- **THEN** the second folder is removed from disk and `_remove_private_tmpdirs` raises the `OSError`
