## REMOVED Requirements

### Requirement: The scoped refine of a comment submits the unit of its item
**Reason**: `submit_refine_unit` is gone (#11132).
**Migration**: A trusted comment makes the row `refine` due in a sweep, and the row creates the units of its round (`roadmap-scoped-updates`).
