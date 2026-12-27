# Design

## Context

The gate runs on the workstation before a write and again in the store. Both read their private rules through `gate_text`. Three kinds of process call it: a command of a workstation, a job, and the pod of the brain endpoint. The setting names the ConfigMap `brain-private-rules` for a job and for the pod.

## Decisions

### D1. The gate uses the lookup of the hook

`private_rule_file` gives the path of the setting, or the result of `find_gitleaks_domain_config`. The hook and the gate then agree on the file: the variable `GITLEAKS_DOMAIN_CONFIG`, the checkout, its main checkout, or a folder above that belongs to the user. A second default path could differ from the hook.

### D2. A set value stands alone

The mount of the ConfigMap is optional, so the file of the setting can be missing. The gate then reads no other file and gives `public_allowed` false, as before. With a fallback, a file in a checkout could permit a public entry in a pod that lost its rules.

### D3. The status says what the gate has, and not which file exists

A file with no rule, or with a text that is no TOML, gives the gate nothing. So `gate_rule_file` has a value only when the gate gets a rule. The field `private_rule_file` keeps its meaning for the hook, because the two can differ: with the setting, the gate can have rules while the hook has no file.

The plain output has the line `gate_rules:` last, also with no URL and after a call that failed. The warning goes to standard error and names the two ways to repair it.

### D4. A test never reads the file of the workstation

Many tests call the gate from the checkout, and the lookup would find the file of the person who runs them. The fixture that gives each test its own configuration sets `GITLEAKS_DOMAIN_CONFIG` to a file that does not exist. The lookup then stops there. A test of the lookup removes the variable and works in its own folder.

## Rejected alternatives

- **Mark each write as private when the gate has no rules.** A workstation with no private domain has no file, and each of its public notes would be private. The pod runs the gate again for the case of a missing file.
- **A default value for the setting.** `runner_job` adds the ConfigMap to a Job when the setting has a value, so a default would change each Job.
