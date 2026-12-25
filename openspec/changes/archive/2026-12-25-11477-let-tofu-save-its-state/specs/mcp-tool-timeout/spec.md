## ADDED Requirements

### Requirement: The tf_apply tool waits until tofu has saved its state
The dispatcher SHALL run `devops tf apply` with the `interrupt_grace` of `DEFAULT_MCP_TF_INTERRUPT_GRACE_SECONDS`, which is longer than the grace that the nested `devops` gives `tofu` and the stop after it. So a timeout or a cancelled call interrupts the nested `devops` one time and waits for it. The command of each other tool SHALL run without a grace.

#### Scenario: A tf_apply call and a tf_plan call
- **WHEN** a test dispatches `devops tf apply --auto-approve .` and `devops tf plan .` over `process_fake`
- **THEN** the grace of the first call is longer than `DEFAULT_TF_INTERRUPT_GRACE_SECONDS` and `DEFAULT_SHELL_STOP_GRACE_SECONDS` together, and the second call has none
