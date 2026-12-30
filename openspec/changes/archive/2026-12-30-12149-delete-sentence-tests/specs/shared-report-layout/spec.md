# Spec Delta

## REMOVED Requirements

### Requirement: Agent guideline
**Reason**: The requirement asks for words of a guideline page that no program reads. Its test found no fault of a report.
**Migration**: None. The requirements `Inline CSS bundle` and `Fonts link` hold the behavior of `report_css()` and of the font link. `test_the_index_lists_each_guideline` in `tests/invariants/test_guidelines.py` finds a guideline that the index does not list.
