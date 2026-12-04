# Design

## Decisions

- **Raise the cap, and keep the options of the draft.** The entry of ADR 0051 holds 854 tokens. A fit under the cap of 10700 with a 1,000-token margin needs a cut of 577 tokens, and that removes most of the options. The options are the part of the record that the alternatives check reads. No record in force decides these concerns, so no record can be superseded to free tokens.
- **11300 tokens.** The total of the records in force is 10277. The total plus 1,000, rounded up to the next 100, is 11300, the rule that #7734 used. The ceiling is 16000 tokens, an eighth of the planner window (`tests/roadmap/test_roadmap_limit_classes.py`).
- **"About 1,400 lines" for `core/process.py`.** The draft says 1,358 lines, the count at edebaf0b3. Main has 1,397 lines, and the work of #8401 changes the file again. A rounded count stays true while the body hash holds the text.
- **The budget rule of the README states no number.** A number in the README goes out of date at each raise of the cap. The rule names the constant and the test that checks the margin.

## Rejected alternatives

- **Shorten the options until the record fits under 10700.** The cut removes most of the decisions of the record.
- **Keep the record proposed.** A proposed record does not reach the alternatives check, so the problem of #8501 stays.
- **Keep the old README line and change only its number.** The line goes out of date again at the next raise.
