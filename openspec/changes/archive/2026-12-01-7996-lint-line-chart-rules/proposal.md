# Proposal: #7996

## Why

The design lint refused each fill, so a state timeline and a status history showed no blocks, and it refused the default palette, so a time series with one line for each pod or GPU drew shades of one grey.

## What Changes

- The zero fill holds a time series that draws lines only.
- A time series with one series for each value of a label can use `palette-classic`.
- The suspension panel of the Roadmap Service dashboard has its fill again.

## Capabilities

- `grafana-design-colors`: the color mode and fill rules.

## Impact

The default palette does not follow the contrast rules of the design tokens. A reader with a color vision deficiency can select the Grafana theme `deut_prot` or `tritanopia`.

## Feasibility

Grafana renders of the dan-petty/homelab cluster on 2026-12-01 showed both faults: no block in a state timeline with fill 0, and 9 GPUs in one grey.

## Existing Tool Considered

The existing dashboard linter takes the rules. The default palette is part of Grafana. No new dependency.
