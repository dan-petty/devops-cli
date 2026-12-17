# Proposal: #10470

## Why

The error budget records are NaN after one idle 5-minute window. Sloth records the ratio of the
period as the mean of the 5-minute ratios, and 0/0 is NaN.

## What Changes

The period record divides the events of the period.

## Capabilities

- `product-monitoring-content`: the period record of each Sloth SLO.

## Impact

Each SLO with events gets a budget. The value is the share of the events, not the mean of the
5-minute ratios. The record reads 28 days of raw series on each evaluation.

## Feasibility

Prometheus of one cluster, 2026-12-17: 162 of 162 series of the rounds budget are NaN. With the new
query, 215 of 231 series have a value, and the rows with no round stay NaN. The slowest of the four
queries takes 3.2 s. Prometheus keeps 30 days.

## Existing Tool Considered

Sloth has the option `disableOptimized`. No new code.
