## REMOVED Requirements

### Requirement: Notify-plan prints the comment and sends no request
**Reason**: Replaced by `tfcmt` pull request comments (#7503, #7576).
**Migration**: Run `tfcmt plan -- tofu plan` in CI workflows; `devops tf notify-plan` has been removed.

### Requirement: Notify-plan requires an existing plan file
**Reason**: Replaced by `tfcmt` pull request comments (#7503, #7576).
**Migration**: Run `tfcmt plan -- tofu plan` in CI workflows; `devops tf notify-plan` has been removed.
