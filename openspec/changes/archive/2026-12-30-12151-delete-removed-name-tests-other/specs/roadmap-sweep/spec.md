# Spec Delta

## REMOVED Requirements

### Requirement: The sweep handles SIGTERM through the stage Job helper
**Reason**: The check read the source text of two files. It failed for a correct change of an import and found no fault of the stop.
**Migration**: None. `A SIGTERM while the sweep holds the lock releases the sweep lock` holds the behavior, and `test_a_sigterm_while_the_lock_is_held_releases_the_lock` in `tests/roadmap/test_roadmap_sweep_sigterm.py` sends a real SIGTERM.
