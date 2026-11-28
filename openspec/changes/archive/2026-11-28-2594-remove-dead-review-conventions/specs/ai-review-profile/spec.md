## ADDED Requirements

### Requirement: Profile holds no conventions digest
The review profile SHALL NOT define `conventions_digest`, and `ReviewProfiler` SHALL NOT define `set_conventions`.

#### Scenario: Profile fields and an old profile file
- **WHEN** a test builds a profile with `ReviewProfiler` and loads a saved `profile.json` that still holds `conventions_digest`
- **THEN** the profile has no `conventions_digest` attribute, `ReviewProfiler` has no `set_conventions` attribute, and the saved file loads without error
