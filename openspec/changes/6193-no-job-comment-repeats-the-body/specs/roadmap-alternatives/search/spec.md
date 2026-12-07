# Spec Delta

## MODIFIED Requirements

### Requirement: The references setting holds off, plan and on
The setting `roadmap.alternatives.references` SHALL hold `off`, `plan` or `on`, and SHALL default to `plan`. Mode `off` SHALL run no step. Mode `plan` SHALL write the verified links to the log and add the counter points only, and SHALL change no issue text and no job record. Mode `on` SHALL write the verified links in the block of the body, and SHALL record them in `alternatives.refs` of the job record. The comment of the check SHALL hold none of the links, because the block holds them (#6193).

#### Scenario: The default setting
- **WHEN** the setting is not set
- **THEN** the loader gives `plan`, and a value outside the three is refused

#### Scenario: A plan run that verifies two permalinks
- **WHEN** the setting is `plan` and the step verifies 2 permalinks
- **THEN** the log holds the 2 permalinks, the counter has 2 points with the result `verified`, and the fake store records no write

#### Scenario: Three verified permalinks
- **WHEN** the setting is `on` and the step verifies 3 permalinks
- **THEN** the block and `alternatives.refs` hold the 3 permalinks of the form `https://github.com/<owner>/<repo>/blob/<sha>/<path>#L<a>-L<b>`, and the comment holds none of them and no line `Reference implementations:`

#### Scenario: A source that the block lists
- **WHEN** a source of the check is listed in the block as a link of official documentation
- **THEN** the folded list of sources in the comment leaves it out
