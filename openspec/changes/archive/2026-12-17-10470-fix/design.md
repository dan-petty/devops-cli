# Design

## Decisions

`sloth_generate_command` passes `--slo-plugins` with `disableOptimized` to the plugin
`sloth.dev/core/sli_rules/v1`. The period record then divides the events of the period. One place
sets it for each spec, of the product and of an environment tree.

## Rejected alternatives

- Add `> 0` to each total query: it removes the NaN, but the period record stays the mean of the
  5-minute ratios. In one cluster that mean gives -531 % of the budget left for SLO 3, where the
  events give 22 %.
- A plugin chain in each spec: each new spec must then copy it.
