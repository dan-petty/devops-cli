# Proposal: #10500

## Why

The latency panel of a service dashboard says "successful requests". A table can set a `latency`
selector that holds failed requests too, and then the title and the description are false.

## What Changes

`ServiceSpec` takes the boolean field `latency_holds_failed`. With `true`, the title and the
description do not say "successful".

## Capabilities

`service-dashboard-template`: one added requirement.

## Impact

No dashboard changes until a table sets the field.

## Feasibility

dan-petty/homelab#1718: the histogram of `devops-valkey` holds each command that ran.

## Existing Tool Considered

The Grafana Foundation SDK draws what the template gives it. It cannot know what a selector holds.
