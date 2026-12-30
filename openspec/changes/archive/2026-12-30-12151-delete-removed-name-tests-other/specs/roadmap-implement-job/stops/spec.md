# Spec Delta

## REMOVED Requirements

### Requirement: The clear rules hold no rule digest
**Reason**: The member list and the signature are copies of the code. The check passes for the same rule with another name, and it fails for a correct new member.
**Migration**: The requirement "A new runner image clears no stop" holds the behavior, and its scenario calls `clear_stops` with a recorded Job digest.

### Requirement: The stop clear module text names three rules
**Reason**: The check looks for words in the source. No program reads them.
**Migration**: The tests of `clear_stops` in `tests/roadmap/test_roadmap_stop_clear.py` clear a stop with each of the three rules.

### Requirement: The digest clear module is gone
**Reason**: An import of a deleted module fails at once, so the check finds no fault.
**Migration**: The requirement "A new runner image clears no stop" holds the behavior, and its scenario calls `clear_stops` with a recorded Job digest.

### Requirement: The clear limits and the settings hold no digest clear field
**Reason**: The field list is a copy of the code. The check fails for a correct new limit.
**Migration**: The requirement "A new runner image clears no stop" holds the behavior, and its scenario calls `clear_stops` with a recorded Job digest.
