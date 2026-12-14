# Design

## Decisions

- **Planning role only.** A chat client uses `/planning/mcp`. A job reads the diff and the checks of a pull request, and it needs no Grafana search. Only the planning list has the cost limit of #9767.
- **The role server leaves out the output options.** `pr view` has `--json` and `--jq`. The role server leaves out `json_fields` and `jq_expr`, as for each role tool, so the published schema holds `number`, `repo` and `comments`.
- **No alert rules tool.** The command `devops grafana alert-rules list` reads the Grafana provisioning API. On the homelab cluster it returns an empty list, so a tool would add cost to each chat and give no data.

## Rejected alternatives

- **Add `grafana_alert_rules_list` for a cluster with Grafana alert rules.** No such cluster is known, and each listed tool costs characters in each chat.
- **Add a tool for `devops prometheus rules list`.** It prints about 320 rules with no state and no filter. #9957 tracks a tool with a state filter.
