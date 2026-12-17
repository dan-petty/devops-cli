# Proposal: #10501

## Why

The panel title rule of `devops grafana dashboards lint` reports `PCIe` and the `Tunnel` of
`Cloudflare Tunnel` as Title Case. Both are correct words.

## What Changes

`PCIe` joins the allowed words. `Cloudflare Tunnel` joins a list of allowed product names, so
`Tunnel` alone still warns.

## Capabilities

No change of a requirement. `grafana-dashboard-lint` already permits acronyms and proper names.

## Impact

Two correct panel titles give no warning.

## Feasibility

Reproduced by the new test on 2026-12-17: both titles warned.

## Existing Tool Considered

The rule of the project linter (#7358). No new tool.
