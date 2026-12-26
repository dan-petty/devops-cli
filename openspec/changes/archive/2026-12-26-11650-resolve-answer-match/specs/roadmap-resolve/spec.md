# Spec Delta: roadmap-resolve

## REMOVED Requirements

### Requirement: A gold answer matches in class, file and content

**Reason**: The rule failed answers that say the same as the gold answer (#11650). The owner chose a match by what the texts say.

**Migration**: "A gold answer matches by what it says" and "The gold report shows the class and the file" replace it.

## ADDED Requirements

### Requirement: A gold answer matches by what it says
An answer case SHALL match when the match judge finds that the live answer gives the same decision or fact as the gold answer. More detail in the live answer SHALL be no reason for a miss. The live answer SHALL cite a source that holds its quote at the `base_commit`, and a source of the kind `command` SHALL run at the `base_commit`. The challenger SHALL NOT decide the match.

#### Scenario: An answer gives more detail
- **WHEN** a live answer holds more detail than the gold answer, and the match judge finds the same fact
- **THEN** the case matches, and the scorer does not ask the challenger about the match

#### Scenario: An answer that says another thing
- **WHEN** the match judge finds that a live answer does not give the decision or the fact of the gold answer
- **THEN** the case misses with the result `WRONG_ANSWER`

#### Scenario: A quote that the base commit does not hold
- **WHEN** a live answer cites only quotes that their sources do not hold at the `base_commit`
- **THEN** the case misses with the result `NO_SOURCE`, and the scorer does not ask the match judge

### Requirement: The gold report shows the class and the file
The class and the file of a live answer SHALL NOT decide the match. The command SHALL print the class and the files of an answer when they are not the ones of the gold answer.

#### Scenario: Another class and another file
- **WHEN** a live answer has another class than the gold answer and cites a quote that another file holds at the `base_commit`, and the match judge finds the same fact
- **THEN** the case matches, and the output names the class and the file of the answer and of the gold answer

### Requirement: A gold replay compares the two texts
With `--replay`, `devops roadmap eval resolve` SHALL compare an answer with its gold answer after each run of spaces becomes one space, and SHALL ask no judge.

#### Scenario: Other spaces and another text
- **WHEN** `--replay` replays one reply that differs from the gold answer in its spaces only, and one reply with one more sentence
- **THEN** the first case matches, the second case misses, and no model gets a call

### Requirement: Each gold answer tells what its base commit holds
A gold answer SHALL tell what the repository holds or does at its `base_commit`. It SHALL NOT tell what the change of its item will do.

#### Scenario: The source check runs on the gold set
- **WHEN** a test runs `verify_gold_sources` on the gold set
- **THEN** it reports no failure, and the set holds 58 answer cases

### Requirement: Planted pairs test the match judge before a live run
Before the first gold case of a live run, `devops roadmap eval resolve` SHALL ask the match judge for the verdict on four planted pairs of the kinds same, more detail, opposite and other subject. When a verdict is wrong, the command SHALL stop with an error that names the kind of each wrong pair, SHALL ask no gold case, and SHALL write no score.

#### Scenario: The judge marks the opposite pair as a match
- **WHEN** a test runs the command with a judge that marks the opposite pair as a match
- **THEN** the command fails and names the pair `opposite`, no gold case gets a call, and no score file exists

#### Scenario: The judge is right on each pair
- **WHEN** a test runs the scorer with a judge that is right on the four pairs
- **THEN** the run asks the gold cases after the four pairs

### Requirement: The match judge uses the client and the cap of the gold run
The match judge SHALL run on the model of the task `refine` through the client of the answer step. Each request of the judge SHALL write a spend record and SHALL count in the spend cap of the gold run.

#### Scenario: A verdict writes a spend record
- **WHEN** a test asks the match judge for one verdict on a hosted model
- **THEN** the spend ledger holds one record of the request type `judge`, and the spend of the cap is the cost of that record

#### Scenario: The cap stops the judge
- **WHEN** the spend of the run and its largest call reach the cap before a verdict
- **THEN** the judge sends no request, and the run stops with `spend_cap`

### Requirement: The gold score holds the text and the sources of each answer
The score file SHALL hold one entry for each case that ended: the result, the gold class, the gold file, the class and the text of the answer, the reason of the match judge, and each source. A source SHALL hold its reference, its file, its quote, and a mark that tells if the source holds the quote at the `base_commit`. An answer that a check drops SHALL keep its text and its sources in the entry. The command SHALL print the path of the file.

#### Scenario: A person reads why a case fails
- **WHEN** a test runs the scorer and reads the written score
- **THEN** the entry of the case holds the text of its answer, its sources with their files, and the reason of the judge

#### Scenario: An answer that the source check drops
- **WHEN** a live answer cites a quote that its source does not hold at the `base_commit`
- **THEN** the entry holds the text of the answer and marks the source as not verified
