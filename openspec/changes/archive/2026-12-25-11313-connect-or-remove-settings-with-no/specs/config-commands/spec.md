# Spec Delta

## ADDED Requirements

### Requirement: A setting has a reader
The settings model SHALL declare no setting whose field name no `.py` file of `src/devops_cli` outside `config/settings.py` names, other than the keys of the allowlist of `tests/config/test_every_setting_has_a_reader.py`. Each key of the allowlist SHALL name its reader outside those files, or the open item that adds its reader.

#### Scenario: A setting with no reader fails the guard
- **WHEN** a test walks each dotted key of `Settings` and searches each `.py` file of `src/devops_cli` outside `config/settings.py` for the field name as a whole word
- **THEN** every key with no match is a key of the allowlist, and each key of the allowlist is a declared key of `Settings`
