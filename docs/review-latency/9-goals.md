# Goals

**Proposed on 2026-12-12.** The numbers are provisional until request times are saved
(goal M).

The goals are in two groups, one for each problem: discovery and assessment. A third
group gives the result for the whole review.

| Group | Goals |
| --- | --- |
| Condition | M: measurement |
| Discovery | DG1 efficiency, DG2 the second pass does not wait, DG3 failure isolation, DG4 bounded chain, DG5 fewer source rounds |
| Assessment | AG1 efficiency, AG2 constant cost for each candidate, AG3 failure isolation, AG4 evidence in the first request |
| Whole review | RG1 efficiency, RG2 time by amount of work |

## Why the goals have this form

A fixed time ("less than 30 minutes") has no meaning, because a review can cover 3 files
or 300. The size in files or lines does not predict the time: minutes for each 1,000
lines vary by more than 100 times between saved runs. The work predicts it: the longest
sequential chain of output tokens. Thus the main goals compare a stage with its own ideal
time. The data is in [7-saved-runs.md](7-saved-runs.md).

## Definitions

- **Request time**: about 7.7 to 10.5 seconds for each 1,000 output tokens (model A,
  `effort = high`). A typical request takes 20 to 60 seconds.
- **Ideal time of a stage**: the time of the same work at the full `concurrency`, with no
  serial groups and no waits. Take the larger of two values: the output tokens of the
  longest sequential chain, and the total output tokens divided by `concurrency`.
  Multiply by the request time for each 1,000 output tokens.
- **Ideal time of a review**: the sum of the ideal times of its stages.
- When request times are saved, calculate each ideal from the measured durations.

## The two problems in numbers

The two problems are of different kinds. The values are for the cancelled run.

| | Discovery | Assessment |
| --- | --- | --- |
| Kind of problem | The work is long: one long sequential chain for each batch | The work waits: connected candidates run one at a time |
| Today | 37 min | 134 to 153 min, projected |
| Ideal | 21 to 28 min | 22 to 29 min |
| Today ÷ ideal | 1.3 to 1.8 | About 5 to 7 |
| Most affected | Small reviews. The chain sets their minimum time | Large reviews. The queue takes them to hours |
| Risk for quality | None for the removal of waits. Real for a shorter chain | Low: duplicate findings |

The ideal of each stage is the coordinator's calculation from the output tokens in
[7-saved-runs.md](7-saved-runs.md). Discovery: the longest chain has 162k output tokens.
Assessment: 980k output tokens for 121 candidates, scaled to 166 candidates, divided by
`concurrency = 8`.

## Condition

### M: measurement

Each request saves its start time and its end time. Today: no request time exists. All
other goals need this to be verified. Proposal M1.

## Discovery goals

### DG1: efficiency

Discovery time is at most 1.25 times the ideal discovery time.

- Today: 1.3 to 1.8 in the cancelled run (37 minutes against 21 to 28).
- Causes of the difference: the second pass waits for all of the first pass, and two
  timeouts stopped the stage.
- It is realistic. It changes when requests start, not what the model does.

### DG2: the second pass does not wait

The second pass of a batch starts when the first pass of that batch ends.

- Today: it starts only after all batches finish their first pass.
- Measurement, with goal M: the time between the end of the first pass of a batch and
  the start of its second pass.

### DG3: failure isolation

One failed discovery request affects only its own batch.

- Today: in the cancelled run, 2 timeouts stopped the stage. Only 10 of about 27
  second-pass batches sent a request.

### DG4: bounded chain

The longest chain of a batch sets the discovery time. This goal has two parts.

**(a) Balance.** The longest chain of a batch is at most 2 times the average chain.

- Today: 4.2 times in the cancelled run. The longest chain has 162k output tokens. The
  average batch has 38k. That one batch needs 21 to 28 minutes.
- Basis: the designs that scale well keep each parallel unit small and bounded. The open
  project most similar to this engine reports that its longest group sets the time
  ([8-latency-references.md](8-latency-references.md)).
- The value of today comes from one run. The target of 2 times is provisional.

**(b) Time that the second pass adds.** In a review of one batch, the second pass adds at
most about 70% to the time.

- Today: about 130%. In the benchmark, a review of one batch takes a median of 4.8
  minutes with no second pass and 11.0 minutes with it.
- The target is 8 minutes against 4.8. It is the one-batch row of goal RG2. It keeps the
  second pass as it is, with the waits and the assessment queue removed.
- A lower value needs a shorter second pass or two passes at the same time. Both can
  change the results, so they need a benchmark first.

### DG5: fewer source rounds

At least 75% of the first-pass batches finish in at most 2 requests.

- Today: 33% (674 of 2,016 batches at `effort = high`). 36% use 5 requests.
- Basis: 77% of the batches ask only for source that the request already has, or that
  can be predicted: the rest of the file, imported files, definitions, callers and tests
  ([11-source-requests.md](11-source-requests.md)).
- Effect on time: the exploration rounds produce 58% of the output tokens of a chain of 5
  requests.
- Effect on tokens: 73% of the discovery input tokens are in round 1 and later.
- The 77% is an upper bound, because the categories come from heuristics.
- This goal changes what the model receives. It can change quality and needs a benchmark
  first.

## Assessment goals

### AG1: efficiency

Assessment time is at most 1.25 times the ideal assessment time.

- Today: about 5 to 7 times in the cancelled run (134 to 153 minutes projected, against
  22 to 29).
- The last 65 assessment requests of that run ran one at a time with `concurrency = 8`.
- It is realistic. Runs with 0 or 1 candidates are already at 0.75 to 1.2 for the whole
  review.

### AG2: constant cost for each candidate

- (a) The largest token use of a candidate is at most 3 times the median. Today: 1.5 to 10
  times. In the cancelled run: median 64k tokens, maximum 658k.
- (b) At most 1.5 requests for each candidate. Today: 1.2 to 1.9.

A large input costs tokens but little time: prefill adds 1 to 6 seconds at 200k input
([8-latency-references.md](8-latency-references.md)). The serial order costs the time.
Thus AG2 is a cost goal, and AG1 is the time goal.

### AG3: failure isolation

One failed assessment request affects only its own candidate.

- Today: after one assessment request with unknown consumption, every later assessment
  request of the run fails ([4-transport.md](4-transport.md#unknown-consumption-stops-the-stage)).

### AG4: evidence in the first request

At most 20% of the candidates need a second request.

- Today: 38.5%. 7.2% need a third request.
- Basis: 42% to 79% of the second requests ask only for source that can be predicted
  ([11-source-requests.md](11-source-requests.md)). Without those, 8% to 22% of the
  candidates still need a second request.
- A metric to record, with no target yet: the share of the supplied lines that the final
  result cites. Today: a median of 6.4%.

## Goals for the whole review

These goals are the result of the discovery goals and the assessment goals.

### RG1: efficiency

Observed time is at most 1.25 times the ideal time of the review.

| Run | Today | Ideal | Today ÷ ideal |
| --- | --- | --- | --- |
| Cancelled run (29 batches, 166 candidates) | 170 to 190 min, projected | 37 to 50 min for the work that ran; about 42 to 58 min with all candidates | 2.4 to 3.2 |
| `b24c63ca` (3 batches, 16 candidates) | 27.3 min | 13 to 18 min | 1.5 to 2.1 |
| `d4db649a` (1 batch, 3 candidates) | 10.2 min | 5.5 to 7.4 min | 1.4 to 1.8 |
| Runs with 0 or 1 candidates | 2.4 to 7.8 min | The same | 0.75 to 1.2 |

### RG2: time by amount of work

RG1 in minutes, for model A, `effort = high`, second pass on, `concurrency = 8`. Each
target is about 1.25 times the ideal, rounded.

| Work | Today | Target | Other tools |
| --- | --- | --- | --- |
| 1 batch (up to about 5 files) | 10 to 11 min | 8 min or less | 1 to 4 min |
| 2 to 8 batches (about 6 to 30 files) | 7 to 27 min | 15 min or less; 20 min or less with more than 15 candidates | 5 to 8 min |
| 9 to 32 batches, few candidates | 7 to 28 min | 20 min or less | 10 to 20 min |
| 9 to 32 batches, more than 100 candidates | 170 to 190 min, projected | 60 min or less | No comparable data |
| More than 32 batches | No data | No time target. Use a time budget and report partial coverage | Every tool caps the size or the time |

- No saved run of 9 to 32 batches with few candidates had the second pass on. The "today"
  values of that row come from runs with the pass off.
- A batch holds up to 96 KiB of unit bytes, so the file counts are approximate.
- A different model or effort changes the minutes in proportion to its request time.
  RG1 stays valid.
- The "other tools" column is mostly vendor claims.

## What the goals do not achieve

The targets of RG2 keep the work of today. With them, the engine is about 2 times slower
than other tools for small and medium reviews. The cause is in discovery: up to 4 source
rounds for each batch, then the second pass. DG4 limits this chain. DG5 makes it shorter,
and it is the goal that moves the engine toward the times of other tools. The targets of
RG2 do not include the effect of DG5. A shorter chain or less output for each request can
change quality and needs a benchmark first.

The earlier idea of "less than 30 minutes" for the cancelled run was not realistic. Its
ideal is about 42 to 58 minutes at `effort = high`.

## Wait classes

From [8-latency-references.md](8-latency-references.md):

| Class | Wait | Meaning | Rows of RG2 |
| --- | --- | --- | --- |
| Watch | Up to 1 to 2 min | The developer watches the command | None. No row reaches it |
| Short pause | 2 to 10 min | The "ten-minute build" rule | 1 batch (8 min) |
| Asynchronous | 10 to 60 min | Acceptable only if the result arrives before human review | 2 to 8 batches (15 to 20 min); 9 to 32 batches with few candidates (20 min); more than 100 candidates (60 min) |

Reviews of more than 32 batches have no class, because they have no time target.

## Proposals for each goal

IDs are from [6-proposals.md](6-proposals.md).

| Goal | Proposals |
| --- | --- |
| M: measurement | M1 |
| DG1: discovery efficiency | D1, R1 |
| DG2: the second pass does not wait | D1 |
| DG3: discovery failure isolation | R1, R2 |
| DG4: bounded chain | C1, D4, D2 |
| DG5: fewer source rounds | C1, D4, C2 |
| AG1: assessment efficiency | A1 (serial groups), B2 |
| AG2: constant cost | A1 (compact context), A6, A7, C2 |
| AG3: assessment failure isolation | R1, R2 |
| AG4: evidence in the first request | C3, C2 |
| RG1 and RG2: whole review | The proposals above, and B1 |
| Below the ideal time (less work or less output) | A2, A3, A4, A5, C4, C5, G2 |
| Very large reviews | G3 |

## Limits

- Almost all local evidence is one model at `effort = high`. Medium effort has 3 runs.
- Ideal times are estimates, because no request time is saved.
- The ideal of each stage is the coordinator's calculation, not a reported value.
- DG4 (a) has one run as evidence.
- The shares of predictable source in DG5 and AG4 are upper bounds from heuristics.
- Numbers of other tools are mostly vendor claims.
- No test and no benchmark ran.
