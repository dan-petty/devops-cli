# Design

## Decisions

### Change the text, not the count

#5450 chose a fast group help on purpose. A description that matches the code is the smaller change, and no start-up cost returns.

### The intake row in the maximum

The step metric has three rows now. The maximum is the sum of the series of each: 4 for stage, 2 for implement and 12 for intake.

## Rejected alternatives

- Count group help. Rejected: the OTel SDK would start on each `devops gh -h`.
- Leave the descriptions as they are. Rejected: the generated page tells a reader that group help counts.
