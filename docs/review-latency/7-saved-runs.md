# Saved runs and request time

This file records the local evidence of the second investigation. It shows what the saved
runs and the benchmark results say about the time of one request and the time of a review.
Source references like `history.py:190-195` are relative to `src/mortis_engine/`.

Evidence status: **Reported**. One read-only investigation on 2026-12-12 produced these
numbers from read-only SQL on the run history, file times, `git diff --shortstat`, and the
result files of the companion `mortis-benchmarks` project. No provider was called and no
test ran.

## Summary

- No saved data records when a request starts or ends.
- Request time follows output tokens. Model A takes 7.7 to 10.5 s per 1,000 output tokens.
  The fixed cost per request is almost 0.
- Review time is set by the longest sequential chain of output tokens. Files, lines,
  batches or candidate counts alone do not set it.
- Observed time is 1.4 to 3.2 times the ideal time when a run has candidates. It is about
  1.0 when a run has 0 or 1 candidates.
- The cancelled run would have needed about 170 to 190 minutes. Its ideal is 37 to 50
  minutes.

## Run inventory

34 runs have attempts. 11 of them are failed starts. Each failed start has 2 to 9 requests,
mostly failed with unknown consumption, and no report. One run is an unfinished security
scan, which is out of scope.

**Model A** is the model of the cancelled run and of the benchmarks. **Model B** is a
different model. Effort is high and concurrency is 8, unless noted.

Column key:

- El: elapsed minutes.
- Disc: minutes to the first assessment pin, taken from the pack file birth time.
- Req: requests in pass 1 / pass 2 / assessment rounds 0+1+2 / summary.
- Out: output tokens for discovery / assessment. Reasoning is 85-95% of output.

| Run | Model | Status | El | Disc | Settings | Files / lines | Batches (max chain) | Req | Out (k) | Candidates (pass 2) | Verdicts C/R/U |
|---|---|---|---|---|---|---|---|---|---|---|---|
| f259b5df | A | cancelled | ≥119.7 | 37.2 | 2nd pass candidates, broad | 66 / 13,285 | 29 (5) | 116/36/121+47+16+1 repair/0 | 1,106 / 980 | 166 (19), 121 pinned | 52/58/10 |
| b24c63ca | A | completed | 27.3 | 14.5 | candidates | 7 / 230 | 3 (5) | 15/10/16+7/1 | 154 / 114 | 16 (8) | 6/10/0 |
| a4eaea15 | A | completed | 28.2 | 19.2 | off, full tree | 125 units | 27 (5) | 72/0/8+7/1 | 646 / 74 | 8 | 6/2/0 |
| 11b92961 | A | partial | 13.7 | 9.0 | off, full tree | 92 units (23 failed) | 14 (6) | 37/0/7+2+1/1 | 425 / 51 | 7 | 6/1/0 |
| 6e6beb4b | A | partial | 16.4 | 10.3 | medium, off, full tree | 118 units | 24 (3) | 46/0/13+7+2/1 | 332 / 87 | 13 | 10/2/1 |
| d4db649a | A | completed | 10.2 | 6.9 | candidates | 2 / 17 | 1 (5) | 5/1/3+1/1 | 32 / 15 | 3 (2) | 3/0/0 |
| 2141d80e | A | completed | 7.8 | 6.8 | off | 51 / 7,321 | 11 (5) | 22/0/1/1 | 113 / 3 | 1 | 1/0/0 |
| 2801092a | A | completed | 7.3 | 5.9 | off | 56 / 8,076 | 12 (5) | 35/0/1/1 | 153 / 5 | 1 | 1/0/0 |
| ce00191f | A | completed | 6.7 | 5.6 | candidates | 22 / 363 | 6 (5) | 22/5/1/1 | 106 / 6 | 1 (0) | 1/0/0 |
| 4e2501ed | A | completed | 6.6 | – | off, broad | 17 / 819 | 7 (5) | 32/0/0/1 | 177 / 0 | 0 | – |
| c1bbd70d | A | completed | 2.4 | – | medium, off | 17 / 786 | 7 (3) | 17/0/0/1 | 54 / 0 | 0 | – |
| a261b41b, 31513a83 | A | completed | 2.5, 2.7 | – | off / candidates | 6 and 5 files | 2 (3–5) | 4–9/0/0/1 | 21–31 / 0 | 0 | – |
| 69c4cbe0 | B | completed | 19.3 | 11.3 | candidates | 27 / 794 | 7 (5) | 35/34/56+10+2/1 | 394 / 239 | 56 (26) | 52/4/0 |
| 26f126cf | B | partial | 19.7 | 8.2 | candidates | 18 units / 731 | 6 (6) | 28/21/24+4+1/1 | 251 / 100 | 24 (13) | 16/8/0 |
| 8d895df2 | B | completed | 10.9 | 5.8 | candidates | 15 / 218 | 4 (6) | 18/20/25+4/1 | 151 / 95 | 25 (11) | 21/4/0 |
| 8529e995 | B | completed | 7.8 | 5.8 | candidates | 6 / 56 | 2 (5) | 10/5/5+1/1 | 73 / 25 | 5 (1) | 5/0/0 |
| 5 incremental runs | B | completed | 2.5–4.9 | 2.0–3.9 | off | 1–7 reviewed, 8–14 reused | 1–2 (4–5) | 4–10/0/1–4/1 | 30–51 / 3–13 | 1–4 | – |

Notes:

- Failures:
  - f259b5df: 2 second-pass timeouts and 1 running request, all with unknown consumption.
  - 69c4cbe0 and 26f126cf: 2 to 3 failed discovery requests each.
  - ff5b4f55 (model A, medium, concurrency 2, legacy report) has no elapsed time.
- Cache reads are about 40-50% of discovery input and about 0 for assessment.
- The changed-lines column is the raw `git diff --shortstat` between the saved base and
  head, with no exclusions applied. It includes excluded files.

## Timestamps that exist

No timestamp is per request.

- `runs.started` is `time.time()` at `begin` (`history.py:190-195`). A resume keeps it
  (`review/service.py:165`).
- `report.elapsed_seconds` counts only the **last invocation** (`service.py:97,334`). No
  finish column exists.
- `attempts` has no time column (`history.py:124-128`). Its record holds status, usage,
  reservation and the unknown flag. Reservations are token counts, not times.
- `<run>.lock` mtime is the first claim time. It equals `started` within 0.0 s for every
  run.
- **Pack birth** marks the first `pack-objects` at the first assessment pin
  (`assessments.py:79-84`). This gives the "Disc" column.
- **Admission `n.lock` birth** marks the first time slot n was needed
  (`admission.py:57-62`):
  - Cancelled run: 8 parallel requests at +8 s.
  - b24c63ca: slot 3 first used 1 s after its pack.
  - 8d895df2: slots 4-7 first used 1 s after its pack. Assessment started with 5 or more
    parallel requests, so predecessor groups overstate early serialization.
- The database mtime is usable only for a database that holds one run. The cancelled
  run's last write was at 17:08:49.
- Benchmarks record `wall_seconds` and `elapsed_seconds` per case. The stderr files have
  no timestamps.

## Time of one request

Source: 885 **live** benchmark cases from the companion `mortis-benchmarks` project. Most
cases use model A, effort high, concurrency 4. Mocked or offline sources give no latency
evidence. Examples are the `review-improvements` scripted replays and the `engine-eval`
fixtures.

| Fit | Cases | Formula | R² | Note |
|---|---|---|---|---|
| Fully sequential (1 batch, no assessment) | 78 | `el = 13 s + 7.7 s × kOut` | 0.89 | Per-request term is about 0 |
| Clean completed, critical path | 564 | `el = 4 s + 10.1 s × kOut` | 0.68 | Median absolute residual 53 s |
| Request count | – | `-59 + 43 s × discovery steps + 72 s × assessment steps` | 0.59 | Fits less well |

- Elapsed per request in the 78 sequential cases: median 24 s, P10 14 s, P90 43 s,
  max 57 s.
- Typical model A request durations:
  - Discovery request (median 2.7-5k output tokens): about **20-50 s**.
  - Largest discovery request (24-28k): **3-5 min**.
  - Assessment request (3-6k output, up to 11k): **25-60 s**, up to 2 min.
- Benchmark throughput: elapsed/requests median 32 s (P10 17, P90 54). Output tokens per
  wall second: median 133.

## Model of review time

Critical output (critical kOut) is the sum per stage of the larger of two values: the
longest chain, and the total divided by concurrency.

| Model | Runs | Fit | R² | Residuals |
|---|---|---|---|---|
| A | 10 | `el ≈ 10.5 s × kOut` | 0.86 | Minutes: −0.3, −1.2, +1.5, **+9.3 (a4eaea15, 27 batches)**, −1.1, −1.0, 0.0, −2.0, −0.8, −4.4 |
| B | 8 | `el ≈ 49 s + 5.0 s × kOut` | 0.98 | Within ±1.6 min |

Cancelled run, completed part only:

- Critical path: 162k discovery + 847k (the 94-member group) = 1,009k. The model predicts
  **130-176 min**. Observed is at least 120 min (37 + 82).
- The group overstates the serial chain. The last 65 serial requests carry 380k output
  tokens. This is **49-66 min** of the 82 min.

Projection for the full run:

- 45 candidates remained. At about 1.5 requests × 6k output each, mostly serial, that is
  52-71 min more.
- A full run would take about **170-190 min**.

## Ideal time

Ideal time is the time of the same work at full concurrency with no group serialization.
The observed/ideal ratio is 1.0 when the run uses full concurrency.

| Run | Ideal (min) | Observed/ideal |
|---|---|---|
| f259b5df | 37–50 | **2.4–3.2** |
| b24c63ca | 13–18 | 1.5–2.1 |
| a4eaea15 | 14–19 | 1.5–2.0 |
| d4db649a | 5.5–7.4 | 1.4–1.8 |
| 69c4cbe0 | 11.9 | 1.6 |
| 8d895df2 | 6.2 | 1.75 |
| 26f126cf | 7.4 | 2.7 |
| Runs with 0–1 candidates | – | 0.75–1.2 |

Coordinator's extrapolation: with all 166 candidates of the cancelled run, the ideal is
about 42 to 58 minutes (assessment output scaled by 166/121). By stage: discovery 21 to
28 minutes (the longest chain, 162k output tokens), and assessment 22 to 29 minutes.

## Metrics normalized by size

| Run | Min/batch | Min/candidate | Min per 1k lines | Requests/batch | Requests/candidate | Tokens/candidate median / max | Candidates/batch |
|---|---|---|---|---|---|---|---|
| f259b5df | 4.1 | 0.99 (of 121 pinned) | 9.0 | 11.6 | 1.53 | 64k / 658k | 4.2 |
| b24c63ca | 9.1 | 1.71 | 119 | 16.3 | 1.44 | 39k / 86k | 5.3 |
| 69c4cbe0 | 2.8 | 0.34 | 24 | 19.7 | 1.21 | 29k / 132k | 8.0 |
| 8d895df2 | 2.7 | 0.44 | 50 | 17.0 | 1.16 | 25k / 77k | 6.3 |
| 26f126cf | 3.3 | 0.82 | 27 | 13.2 | 1.21 | 94k / 137k | 4.0 |
| a4eaea15 | 1.0 | 3.5 | – | 3.3 | 1.88 | 211k / 310k | 0.3 |
| d4db649a | 10.2 | 3.4 | 598 | 11.0 | 1.33 | 21k / 35k | 3.0 |
| 2141d80e / 2801092a | 0.6–0.7 | 7.3–7.8 | 0.9–1.1 | 2.2–3.1 | 1.0 | 8–13k | 0.1 |

Minutes per line and minutes per batch vary by more than 100 times. Candidates per batch
and assessment serialization explain the variation.

## A review of one batch

Case: a 1-batch review with defaults (medium effort, `second_pass = candidates`,
concurrency 2).

From the code:

- Pass 1: 1-3 sequential requests (`ROUNDS medium = 2`, `review/engine.py:35`; rounds 0..2
  in `review/execution.py:84-91`), plus 1 repair if needed.
- Pass 2: another 1-3 requests, only when candidates exist (`engine.py:677-700`).
- Assessment: about 1.0-1.9 requests per candidate. Candidates in the same file run one
  at a time (`review/workflows.py:425-457`).
- Summary: 1 request.

With 3 candidates, the review needs about 6-12 requests and **6-10 sequential steps**. At
model A rates that is about **4-8 min**.

Evidence (all effort high, so medium is an extrapolation):

- Smallest saved runs: d4db649a, 1 batch, 11 requests, 10.2 min. Model B incremental
  runs, 1 batch: 2.5-4.9 min.
- Benchmark 1-batch cases, model A:
  - Without a second pass: median 4.8 min (P90 10.0, 8 requests).
  - With `candidates`: median 11.0 min (P90 15.9, 16.5 requests, n=12).

## Limits

- Without per-request start and end times, these cannot be known:
  - true request duration percentiles, queueing and idle gaps;
  - the split between pass 1 and pass 2, and the true dispatch groups.
- The rate of 7.7-10.5 s per 1k tokens is reliable for model A at effort high, from 78 +
  564 cases. The model B rate comes from only 8 runs.
- Almost all evidence is one model at effort high. Medium effort has 3 runs and no clean
  timing.
- `elapsed_seconds` hides resumes, if any happened. Pack and lock times are consistent
  with no resumes.
- The `engine-eval` live timing files were not checked in depth, because they are retired
  fixtures.
- The changed-line counts include excluded files.

The goals that use this evidence are in [9-goals.md](9-goals.md).
