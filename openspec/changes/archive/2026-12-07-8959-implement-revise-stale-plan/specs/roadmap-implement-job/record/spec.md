## ADDED Requirements

### Requirement: Publish records updated stage.text_hash for marked runs
When a run with `plan_older=True` publishes a commit, `_publish_done` SHALL write the run's `text_hash` to `stage.text_hash`, preventing `review_facts.read_facts` from flagging the same text as changed again.

#### Scenario: Marked run publish refreshes stage.text_hash
- **WHEN** `_publish_done` publishes a marked run with `text_hash` and `review_facts.read_facts` later evaluates the item
- **THEN** `stage.text_hash` holds `text_hash`, giving `text_changed=False` for that body and `text_changed=True` after another edit
