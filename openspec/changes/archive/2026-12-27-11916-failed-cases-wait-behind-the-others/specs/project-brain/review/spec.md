# project-brain/review Specification Delta

## ADDED Requirements

### Requirement: A case with a failed try waits behind the other cases
A call that gives no valid reply about its case, also because of its time limit or a model that does not answer, SHALL be a failed try. The next runs SHALL judge such a case after the other cases of all classes, the oldest try first, with the slots, the requests and the spend that these leave. A valid reply SHALL clear the failed try, also when it gives no verdict. A new text of an entry SHALL have no failed try.

#### Scenario: Entries that never get a valid reply
- **WHEN** 3 entries that wait get no valid reply, and a good entry that waits, a due entry and a topic are cases of the same runs
- **THEN** each of the 3 good cases gets its verdict on the second day at the latest, in mode `plan` too

#### Scenario: A second try
- **WHEN** no other case waits, and the call of a case with a failed try gives a valid reply
- **THEN** the case gets its verdict, and the run line counts no failed case

#### Scenario: The failed cases take turns
- **WHEN** 3 entries that wait never get a valid reply, and a due entry had one failed try
- **THEN** the due entry gets its second call within the next 2 days

#### Scenario: A model that does not answer for one entry
- **WHEN** each call of one entry ends with no answer of the model, which ends the run
- **THEN** the next run asks for the other entries first

### Requirement: A class ends after its first failed try of a run
After the first failed try of a class in a run, the review SHALL go to the next class. The other cases of that class SHALL come after the last class and before the cases with a failed try of an earlier run. They SHALL get the slots, the requests and the spend that the classes leave. After a failed try in these two rounds, the round SHALL go on. A case that gets no call SHALL have no failed try.

#### Scenario: Many new entries with no valid reply
- **WHEN** 30 new entries that wait never get a valid reply, and a due entry and a topic are cases of the first run
- **THEN** the run asks for one of the 30 entries, for the due entry and for the topic, and then for more of the 30 entries until the spend cap stops it, in mode `plan` too

#### Scenario: A day of timeouts
- **WHEN** each call of a run has a timeout, and 2 entries that wait, 2 due entries and a topic are its cases
- **THEN** the run makes 3 calls, one for each class, and the next run with a model that answers judges all 5 cases, the 2 with no call first

### Requirement: The run record of the review keeps the failed tries
The run record of the review of each repository SHALL hold the ids of all cases with a failed try, of the owner scope too, in the field `failed`, in mode `plan` as in mode `on`. It SHALL hold no text of an entry and no case that is gone. The line `brain_review_run` SHALL count these cases by class in `failed`.

#### Scenario: The next run
- **WHEN** the calls of an entry of each of 2 repositories and of the owner scope give no valid reply
- **THEN** the run record of each repository holds the 3 ids, and the line of the run holds `failed` with 3 for `approval`

#### Scenario: A new text of an entry
- **WHEN** an entry with a failed try gets a new text
- **THEN** its case comes in the order of the day, and the record of the next run does not hold the old id

## MODIFIED Requirements

### Requirement: The order of the cases comes from the date and the ids
In each class the review SHALL order the cases that have no failed try by a hash of the UTC date and the ids of the case. Two runs of one day SHALL have the same order, and the order SHALL change with the date.

#### Scenario: The next day
- **WHEN** a test runs the review two times on one day and one time on the next day, with fewer slots than cases
- **THEN** the two runs of one day judge the same cases in the same order, and the run of the next day has another order

### Requirement: The topics come after the approvals and the claims
The order of the classes SHALL be `approval`, `conflict`, `due`, `topic` and `pair`, so a topic takes no slot, no spend and no request of an entry that waits or of a claim. The one exception is the rest of a class that ended after a failed try, which comes after the last class.

#### Scenario: Topics with no valid reply
- **WHEN** the model gives no valid reply for 9 topics, and an entry that waits, a conflict and a flagged entry are cases of the same run
- **THEN** the other three cases get their calls, and the topics use only the spend that these leave
