# Design

## Decisions

- **Colors from the template.** The overrides take their colors, dashes and widths from `devops_cli.grafana.service_dashboard`, so the product dashboards and the Service dashboard have the same values. An override matches its query by `byFrameRefID`, so a legend can change without a change to its color.
- **A rank over the whole range.** Query A is `(<query>) and on (<labels>) topk(1, R)`, query B is `(<query>) and on (<labels>) (topk(2, R) unless on (<labels>) topk(1, R))`, and query C is `sum((<query>) unless on (<labels>) topk(2, R))`, with `R = sum_over_time((<query>)[$__range:$__interval] @ end())`. The `@ end()` modifier gives the same rank at each step, so an entity keeps its line and its color for the whole range. A rank at each step would move a color from one entity to another.
- **Other of a ratio or a maximum.** A share is the ratio of the sums of the rest, and the oldest age or the highest share is the maximum of the rest. The fallback share ranks by the share over the range, so a point that fires the 20 % alert shows. The tokens per ready pull request rank by the tokens, because a repository with tokens and no ready pull request has an infinite ratio and would take the first line with no point to draw. The rate-limit share divides the use and the limit of one job before it takes the maximum, because the jobs use identities with different limits.
- **One unit for each panel.** Requests and tokens by caller become two panels. The rate limit panel shows the share of the limit, because the limits of the resources differ by 3 orders of magnitude.
- **The lint checks the overrides.** A per-label query must use `topk` of 1 or 2 over a window that `@ end()` pins. A query with its own color and no such rank still draws its lines in one color. A panel that states no color is drawn in the Grafana default palette, so the rule skips it.

## Rejected alternatives

- **`palette-classic` on each per-label time series.** The colors are not those of the Service dashboard, and red and orange are the colors of a state. Kept for a Loki query only.
- **`shades` of one color.** #7996 showed that shades of one color cannot tell 9 lines apart.
- **A Grafana variable that holds the 2 largest entities.** It needs one variable for each panel and label set, and the variable does not change when the panel filters change.
