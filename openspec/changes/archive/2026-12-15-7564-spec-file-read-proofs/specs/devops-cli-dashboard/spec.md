## MODIFIED Requirements

### Requirement: Each panel outside the Service rows names its signal and follows the step
Each panel of `devops-cli.json` SHALL have a description, a title in the form "Signal: measure", and no repeat. Only a stat SHALL fall back to `or vector(0)`. A time series target SHALL read only the windows `[$__interval]` and `[$__rate_interval]`, and SHALL NOT group by `command` or `sub_command`.

#### Scenario: The shipped dashboard is checked
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** it reports no problem

#### Scenario: The hourly core bars of the Service
- **WHEN** promtool adds up the bars of "GitHub quota: core requests per hour" over 24 h on a fixture counter that starts with a zero sample and adds 30 requests each 15 min
- **THEN** the sum is within 1 % of the 2,880 requests of the counter in the range
