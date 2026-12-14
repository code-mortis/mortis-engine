# The cancelled run

Run `f259b5df42d046bc88e93b93e7725ad1` was cancelled after about two hours. This file
records where its time and its tokens went.

Evidence status: **Reported**. The numbers come from `mortis runs` and from read-only SQL
on the run history. The code references in "Why assessment was slow" are **Checked**.

## Inputs

| Item | Value |
| --- | --- |
| Change | 8 commits, 66 files, +2842/−10443 lines, in a private repository |
| First-pass batches | 29, with 162 completed units |
| Provider | One profile and one model for every stage, OpenAI protocol |
| `second_pass` | `candidates` (the default) |
| `effort` | `high`, so each discovery batch can use 4 source rounds |
| `concurrency` | 8 (the maximum) |
| `review_sensitivity` | `broad` |
| Token budgets and stage timeouts | None |
| Engine version | Not saved in the plan |

The settings come from the trusted `mortis.toml` at the base commit.

## Timeline

| Event | Time | Source |
| --- | --- | --- |
| Run start | 15:09:10 | `runs.started` |
| First assessment input pinned | 15:46:24 | Modification time of the object pack |
| Last database write | 17:08:49 | Modification time of the state directory |

- Discovery, both passes: about 37 minutes.
- Assessment: at least 82 minutes, not finished.
- Total: at least 120 minutes.

The stage times are approximate, because they come from file times.

## Requests and tokens

| Stage | Requests | Done / failed / running | Input | Output | Cache read | Total |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Discovery pass 1 (29 batches) | 116 | 116 / 0 / 0 | 3.31M | 0.82M | 1.66M | 4.13M |
| Discovery pass 2 (10 batches) | 36 | 34 / 2 / 0 | 0.99M | 0.29M | 0.49M | 1.28M and 2 unknown |
| Assessment round 0 | 121 | 121 / 0 / 0 | 9.10M | 0.59M | 565 | 9.69M |
| Assessment round 1 | 47 | 46 / 0 / 1 | 4.15M | 0.29M | 339 | 4.44M |
| Assessment round 2 | 16 | 16 / 0 / 0 | 1.81M | 0.11M | 113 | 1.91M |
| Assessment repair | 1 | 1 / 0 / 0 | | | | 0.05M |

- Known total: 21.50M tokens.
- Assessment: 16.09M tokens, 75% of the total, in 185 requests.
- Second discovery pass: 1.28M tokens, 6% of the total. This share is low because the
  pass stopped early (see below). It is not the usual cost of the pass.
- 47 of 121 candidates (39%) asked for more source after round 0.
- Assessment had almost no prompt cache reads. Discovery had about 50%.
- No retry, no rate limit and no provider error is recorded.
- Background, verification and summary sent no request.

## Candidates

| Item | Count |
| --- | ---: |
| Candidates from pass 1 (27 of 29 batches had one or more) | 147 |
| Candidates from pass 2 (4 completed batches) | 19 |
| Total candidates | 166 |
| Pinned and dispatched to assessment | 121 |
| Assessed / running / not started at the cancel | 120 / 1 / 45 |

Verdicts of the 120 assessed candidates: 52 confirmed, 58 rejected, 6 uncertain, and
4 uncertain at the round limit.

## Why assessment was slow

- The rows of the three stages are in strict order in the database: pass 1, then pass 2,
  then assessment. The stages did not overlap.
- Assessment dispatches one member of each connected group at a time
  (`src/mortis_engine/review/workflows.py:425-457`).
- In the 121 pinned inputs, 94 candidates formed one group with a dependency chain 44 deep.
- The last 65 assessment requests all belonged to that group. They ran one at a time.
- Each context carries `prior_candidates` and `history`. At candidate 120 these were about
  705 KB and about 390 KB.

| Candidates | Round-0 input |
| --- | --- |
| 35 candidates with more than 50 predecessors | 6.91M of the 9.10M tokens, median 199k for each request |
| Candidates with no predecessor | Median 11k for each request |

The running request at the cancel had a reservation of 1,294,209 tokens.

**Projection (estimate).** The average rate was 120 candidates in 82.4 minutes. The 45
remaining candidates needed at least 31 minutes more. Most were in the serial group with
inputs of about 200k tokens, so the real time was longer, with 9M to 14M more tokens.

A later analysis of all saved runs ([7-saved-runs.md](7-saved-runs.md)) gives a better
estimate: the full run needed about 170 to 190 minutes, against an ideal time of 37 to 50
minutes for the work that ran.

## The second pass stopped early

- Two second-pass requests timed out with unknown consumption.
- After that, the engine refused every new discovery request with `usage_unknown`
  (`src/mortis_engine/workflow.py:175-178`). Refused requests are not saved.
- 4 batches stopped during evidence reads.
- Only 10 of about 27 eligible batches sent a request. The 27 is inferred from the batches
  that had candidates.
- The unknown consumption did not block assessment, because the check is for each stage.

Open point: the investigation reported a 120-second limit for these two requests. The code
gives a review 300 seconds by default (`src/mortis_engine/review/service.py:40-42`, applied
at `:184`). The saved data has no request times, so the real duration is not known.

## Other runs in the same history

No other review was cancelled after it sent requests.

| Run | Status | Elapsed | Batches | Candidates (from pass 2) | Tokens, discovery / assessment |
| --- | --- | ---: | ---: | --- | --- |
| `b24c63ca` | completed | 27.3 min | 7 | 16 (8) | 0.67M / 0.67M |
| `69c4cbe0` | completed | 19.3 min | 27 | 56 (26) | 2.58M / 2.18M |
| `26f126cf` | partial | 19.7 min | 18 | 24 (13) | 1.76M / 2.09M |
| `8d895df2` | completed | 10.9 min | 15 | 25 (11) | 1.18M / 0.62M |

In these runs, the second pass supplied 44% to 54% of the candidates, so it caused about
half of the assessment work. Small runs stay below 30 minutes. The time grows much faster
than the candidate count.

## What the saved data does not record

- The start time and the end time of each request. Thus there is no duration median,
  no 95th percentile, no measured overlap and no idle gap.
- The cancel time.
- The engine version.
- The time split between the two discovery passes.

Proposal M1 in [6-proposals.md](6-proposals.md) removes the first gap.
