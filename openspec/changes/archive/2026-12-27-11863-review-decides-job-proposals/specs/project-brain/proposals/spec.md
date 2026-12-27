# project-brain/proposals delta

## ADDED Requirements

### Requirement: A record of a topic says which texts it holds
Each later variant of a topic SHALL hold the title of its run. A run whose text has no place, because 3 variants are there, SHALL be in `unread` of the variant that it joins. The write of a run SHALL read the record again in its transaction, so that it loses no text of another run. When the record is gone at that moment, the text SHALL be a new proposal.

#### Scenario: A run whose text has no place
- **WHEN** 4 runs send 4 bodies for one topic
- **THEN** the first variant names the fourth run in `runs` and in `unread`

#### Scenario: Two runs write at the same time
- **WHEN** another run joins the topic between the scan and the write of a run
- **THEN** the record holds the texts of both runs

#### Scenario: The review takes the record away
- **WHEN** the field goes between the scan and the write of a run
- **THEN** the answer is `pending`, and a new field holds the text of the run for 7 days
