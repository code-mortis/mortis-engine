# Goals

**Proposed on 2026-12-12.** The numbers are provisional until request times are saved
(goal 0).

## Why the goals have this form

A fixed time ("less than 30 minutes") has no meaning, because a review can cover 3 files
or 300. The size in files or lines does not predict the time: minutes for each 1,000
lines vary by more than 100 times between saved runs. The work predicts it: the longest
sequential chain of output tokens. Thus the main goal compares a run with its own ideal
time. The data is in [7-saved-runs.md](7-saved-runs.md).

## Definitions

- **Request time**: about 7.7 to 10.5 seconds for each 1,000 output tokens (model A,
  `effort = high`). A typical request takes 20 to 60 seconds.
- **Ideal time**: the time of the same work at the full `concurrency`, with no serial
  groups. For each stage, take the larger of two values: the output tokens of the longest
  sequential chain, and the total output tokens divided by `concurrency`. Add the stages.
  Multiply by the request time for each 1,000 output tokens. When request times are
  saved, calculate the ideal from the measured durations.

## Goal 0: measurement

Each request saves its start time and its end time. Today: no request time exists.
Proposal M1.

## Goal 1: efficiency (the main goal, for every size)

Observed time is at most 1.25 times the ideal time.

- Today: 1.4 to 3.2 when a run has candidates; 0.75 to 1.2 when it has 0 or 1 candidates.
- It is realistic, because runs with no candidates already meet it.
- It does not depend on the model or on the size.

| Run | Today | Ideal | Today ÷ ideal |
| --- | --- | --- | --- |
| Cancelled run (29 batches, 166 candidates) | 170 to 190 min, projected | 37 to 50 min for the work that ran; about 40 to 54 min with all candidates | 2.4 to 3.2 |
| `b24c63ca` (3 batches, 16 candidates) | 27.3 min | 13 to 18 min | 1.5 to 2.1 |
| `d4db649a` (1 batch, 3 candidates) | 10.2 min | 5.5 to 7.4 min | 1.4 to 1.8 |
| Runs with 0 or 1 candidates | 2.4 to 7.8 min | The same | 0.75 to 1.2 |

## Goal 2: constant cost for each candidate

- (a) The largest token use of a candidate is at most 3 times the median. Today: 1.5 to 10
  times. In the cancelled run: median 64k tokens, maximum 658k.
- (b) At most 1.5 requests for each candidate. Today: 1.2 to 1.9.

A large input costs tokens but little time: prefill adds 1 to 6 seconds at 200k input
([8-latency-references.md](8-latency-references.md)). The serial order costs the time.

## Goal 3: reliability

One failed request affects only its own batch or its own candidate. Today: in the
cancelled run, 2 failed requests left 17 of about 27 second-pass batches without a
request.

## Goal 4: time by amount of work

Goal 1 in minutes, for model A, `effort = high`, second pass on, `concurrency = 8`. Each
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
  Goal 1 stays valid.
- The "other tools" column is mostly vendor claims.

## What the goals do not achieve

With all goals met, the engine is about 2 times slower than other tools for small and
medium reviews. The cause is the number of sequential steps: up to 4 source rounds for
each batch, then the second pass, then assessment. In the benchmark, a review of one
batch takes a median of 4.8 minutes with no second pass and 11.0 minutes with it. A
shorter time needs a shorter chain or less output for each request. Each option can
change quality and needs a benchmark first.

The earlier idea of "less than 30 minutes" for the cancelled run was not realistic. Its
ideal is 40 to 54 minutes at `effort = high`.

## Wait classes

From [8-latency-references.md](8-latency-references.md):

| Class | Wait | Meaning | Rows of goal 4 |
| --- | --- | --- | --- |
| Watch | Up to 1 to 2 min | The developer watches the command | None. No row reaches it |
| Short pause | 2 to 10 min | The "ten-minute build" rule | 1 batch (8 min) |
| Asynchronous | 10 to 60 min | Acceptable only if the result arrives before human review | 2 to 8 batches (15 to 20 min); 9 to 32 batches with few candidates (20 min); more than 100 candidates (60 min) |

Reviews of more than 32 batches have no class, because they have no time target.

## Proposals for each goal

IDs are from [6-proposals.md](6-proposals.md).

| Goal | Proposals |
| --- | --- |
| 0: measurement | M1 |
| 1: efficiency | A1 (serial groups), D1, B1, B2 (barriers) |
| 2: constant cost | A1 (compact context), A7 |
| 3: reliability | R1, R2 |
| Below the ideal time (less output or a shorter chain) | A4, A5, A2, A3, D3, G2 |
| Very large reviews | G3 |

## Limits

- Almost all local evidence is one model at `effort = high`. Medium effort has 3 runs.
- Ideal times are estimates, because no request time is saved.
- Numbers of other tools are mostly vendor claims.
- No test and no benchmark ran.
