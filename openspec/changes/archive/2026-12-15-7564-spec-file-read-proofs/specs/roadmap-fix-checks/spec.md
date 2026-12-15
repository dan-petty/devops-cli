## MODIFIED Requirements

### Requirement: The fix-checks panel draws 3 series and Other
The panel `Service Fix-Checks Jobs by Result` SHALL draw one series for each of Started (created, resumed), Repaired (repaired, ready) and No result line (none, error, deadline), and one series Other for each other result, each with a fixed legend.

#### Scenario: The panel has 4 fixed series
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the panel has the targets Started, Repaired, No result line and Other, and no legend that names a label
