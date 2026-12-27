## ADDED Requirements

### Requirement: A damaged pending record stops no other proposal
The accept step SHALL read a pending record only when each field has the form that `propose` writes, and when its id, scope and origin class name the field and the hash that hold it. A damaged record SHALL get no decision in the modes `on` and `plan` and SHALL count under no outcome. Each run SHALL write one `brain_left_out` log line with its id, origin, scope and damaged field, and with no text of the record. A record of a newer schema SHALL get no such line.

#### Scenario: A damaged record between two good ones
- **WHEN** the pending hash holds a record with `sources` of `null`, of `7` or of `[7]` between two good ones, and a plan run and an accept run read it
- **THEN** each run decides both good ones and raises nothing, the counter counts two accepted proposals, the damaged field is as before, and the log holds one line for each run that names `sources`

#### Scenario: The other fields of a record
- **WHEN** a record between two good ones has another field with no right form, names the id, the scope or the origin of another one, or is no JSON object
- **THEN** each run decides the two good ones only, and the log names the field and holds no text of the record

#### Scenario: A verdict that names a decision
- **WHEN** a waiting `retire` of the curator gets the kind `decision`, which `propose` refuses, and another proposal waits after it
- **THEN** the accept step refuses the verdict with the rule `decision`, leaves the entry as it is and decides the other proposal

### Requirement: A damaged pending record ends as a proposal does
A run of the accept step in mode `on` SHALL give the pending field of each damaged record an end after 45 days, unless the field ends before that. A run in mode `plan` SHALL change no field, and no run SHALL change the value of a damaged record. The field of a newer schema SHALL keep its end.

#### Scenario: Fields with no end, an earlier one and a later one
- **WHEN** three damaged fields have no end, an end in 1 hour and one in 10 years, beside a record of a newer schema with no end, and a plan run and then an accept run read them
- **THEN** the plan run changes no end, and the accept run leaves ends of 45 days, 1 hour and 45 days and none for the newer schema
