# Spec Delta

## REMOVED Requirements

### Requirement: Remove the notify-plan command
**Reason**: The requirement holds only the absence of a command, a pattern and an MCP tool that are gone. Click refuses each unknown command.
**Migration**: None. `tfcmt` writes the plan comment of a pull request and its change counts (#7503).

### Requirement: Remove the HCL configuration parser
**Reason**: The check searched the source text of a file for four deleted names. A parser with another name passes it.
**Migration**: None. `Read the blast radius from plan JSON` holds the behavior, and `test_parse_plan_graph_and_blast_radius_open_no_hcl_files` in `tests/tf/test_tf_analysis.py` tests it.
