# Spec Delta

## REMOVED Requirements

### Requirement: Recorder runs in-process without python dash c
**Reason**: The check read docstrings of the test tree and counted the tests of a module. It failed only for a correct change of that text.
**Migration**: None. `Opt-in record module` holds how a record run starts, and `test_record_marker_deselects_record_items_unless_explicitly_selected` in `tests/security/test_scanner_recording_route.py` tests it.
