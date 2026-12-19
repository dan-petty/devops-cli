# Design

## Decisions
- `type/task` is not offered to the intake model (the rule of #10722). Intake takes the type from the title.
- Prompt text sits only where a filer reads it: split and refine. An intake prompt line lowered the type match of build items.
- warning alert and drift issues keep `fix`: they can end in a code or manifest change.
