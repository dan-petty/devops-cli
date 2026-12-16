# Design: #10048

## Decisions

1. **Sum over `row`, and keep `toolset`.** A tool is unused when no row calls it. A tool name that two toolsets hold stays two series, because each toolset has its own description of the tool. The expression is:

   ```promql
   sum by (tool, toolset) (increase(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+"}[7d])) == 0
   and on (tool, toolset)
   count by (tool, toolset) (count_over_time(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+"}[7d] offset 7d)) > 0
   and on (toolset)
   sum by (toolset) (histogram_count(increase(devops_cli_roadmap_tool_calls_per_run{job=~"roadmap-service|roadmap-.+"}[7d]))) > 0
   ```

   On live Prometheus, 2026-12-16, this expression returns one series: `read_comment` of the toolset `alternatives`.

2. **Read each roadmap Job.** A list of 4 jobs does not hold `roadmap-alternatives`, and a new Job kind would leave the list again. A workstation (`job="devops-cli"`) stays outside.

3. **Do not change `read_comment`.** The check offers it only when the request lists older comments by index (`openspec/specs/roadmap-alternatives/agent/spec.md`). Without the tool, the model cannot read those comments whole, and the job inputs keep each comment. No run offered the tool after #9225 went live, so there is no evidence that its description is wrong.

## Rejected alternatives

- **Remove `write_file` from the row `fix_checks`.** The tool comes from the shared Coder capability, so one row cannot drop it without code that only quiets an alert.
- **Remove `read_comment` from the alternatives check.** An older comment that the request indexes would have no tool to read it.
- **Exclude `read_comment` by name in the selector.** The rule needs no list of tool names, and the alert for this tool ends when its old series leaves the 7 days.
- **Raise a threshold or the window.** The window of 7 days is not the fault.

## Risks / Trade-offs

- **[A tool that one row needs and never calls no longer alerts.]** The dashboard row "Planner Tools" keeps the calls of each row.
- **[A tool that a run offers rarely can alert again.]** `read_comment` can fire when a run offered it in each of the last two 7-day windows and no run called it. That is then a fact about the tool, and a person decides.
