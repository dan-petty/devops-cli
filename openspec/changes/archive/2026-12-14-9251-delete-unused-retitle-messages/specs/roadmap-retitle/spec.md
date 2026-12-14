## REMOVED Requirements

### Requirement: Dry run lists title changes
**Reason**: The standalone `devops roadmap retitle` command was removed; `devops roadmap step retitle` only evaluates rules and sets marks without posting comments (#9251).

### Requirement: Confirmed repair keeps type and scope
**Reason**: The standalone `devops roadmap retitle` command and its comment were removed; `intake` rewrites faulted titles instead (#9251).

### Requirement: Planned item uses its plan pull request title
**Reason**: Removed with the standalone `devops roadmap retitle` command (#9251).

### Requirement: Planned item without a usable plan title is left
**Reason**: Removed with the standalone `devops roadmap retitle` command and its comment (#9251).

### Requirement: Item without a plan uses the model
**Reason**: Removed with the standalone `devops roadmap retitle` command; `step retitle` makes no model call (#9251).

### Requirement: A changed title is not overwritten
**Reason**: Removed with the standalone `devops roadmap retitle` command; intake checks `retitle.checked` instead (#9251).

### Requirement: Retitle corrects an unlisted title type
**Reason**: Removed with the standalone `devops roadmap retitle` command and its comment; `step retitle` records `retitle.fault` and `intake` rewrites titles (#9251).

### Requirement: Retitle shortens a corrected long title
**Reason**: Removed with the standalone `devops roadmap retitle` command (#9251).

### Requirement: Retitle comments on a type with no correction
**Reason**: Removed with the standalone `devops roadmap retitle` command; no code posts retitle comments (#9251).

### Requirement: The retitle comment omits the After line
**Reason**: No code posts a retitle comment after the standalone `devops roadmap retitle` command was removed (#9251).
