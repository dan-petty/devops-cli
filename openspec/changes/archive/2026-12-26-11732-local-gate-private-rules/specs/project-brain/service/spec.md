## ADDED Requirements

### Requirement: Brain status names the private rule file of the gate
`devops brain status` SHALL print the path of the file whose private rules the local gate reads, as the last line `gate_rules:` and as `gate_rule_file` in the JSON. When the gate gets no rule, the line SHALL say `none`, the field SHALL be null, and a warning on standard error SHALL say that the gate has no private rules and how to repair it. No output SHALL hold the content of the file.

#### Scenario: File of the hook, file of the setting, and no rule
- **WHEN** a test runs the command with the file of the hook, with the setting on another file, with no file, and with a file that holds no rule
- **THEN** the first two runs name the file that the gate reads, and the other two print `gate_rules: none` with the warning
