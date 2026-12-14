## ADDED Requirements

### Requirement: Refusal result lines name the first open finding rule
When `refine_judge` refuses a proposal or `cannot_build` verdict, its `refine_judge` job result line SHALL include the name field `finding` set to the `DefectType` value of the first open finding. When `refine_judge` approves, its result line SHALL omit `finding`.

#### Scenario: Refusal records the leading rule of the first open finding
- **WHEN** `refine_judge` refuses a proposal with open findings `[false_premise, ignores_existing_code]`
- **THEN** the logged `refine_judge` result line has `result=refused` and `finding=false_premise`

#### Scenario: Approval omits the finding field
- **WHEN** `refine_judge` approves a proposal with zero open findings
- **THEN** the logged `refine_judge` result line has `result=approved` and does not include a `finding` key
