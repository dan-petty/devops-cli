## MODIFIED Requirements

### Requirement: The report and the reason comment name the possible original
For a candidate that the model judges a duplicate, the report SHALL give the indented line `- possible duplicate: #<n>. The model names <change> as the change that both ask for. <reason>`. The reason comment SHALL give the line `- Possible duplicate: #<n>, which may ask for the same change.`, then the same reason, then the step that settles it: if that is so, an agent closes one of the two as not planned with a comment that names the other, and a second agent checks it in one comment.

#### Scenario: A true duplicate of the evaluation set
- **WHEN** the model gives the answer of a case that a person closed as a duplicate
- **THEN** the report line and the comment line name the item and the change of that answer, and the candidate stays open
