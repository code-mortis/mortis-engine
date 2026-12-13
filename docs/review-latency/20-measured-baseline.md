# Measured baseline and independent assessment

This file records the first measurement of request times in the review pipeline, and one
change measured against it: independent assessment. Both ran on the ReviewBench `dev`
set on 2026-12-13.

Evidence status: **Measured**. The values come from live engine runs and a live LLM judge,
recorded in the companion `mortis-benchmarks` project
(`reviewbench/results/README.md`, section "Dev set, timed baseline and independent
assessment (2026-12-13)", results `reviewbench-2026-12-13-dev-*.json`). The code is on the
engine branch `feat/request-timing`. It is not merged and not released.

## What was built

| Commit | Change | Process step |
| --- | --- | --- |
| `726e949` | Each request record has `queued_at`, `started_at` and `finished_at` (`workflow.py`). The records are in the report `usage` and in the saved attempts | Step 2: make measurement possible (M in [9-goals.md](9-goals.md)) |
| `5baa9d7` | New assessment order policy `independent/v1`, the default for new reviews (`review/workflows.py`, marker `_assessment_order_policy`) | A form of proposal A1 in [6-proposals.md](6-proposals.md) |

`independent/v1` differs from A1 as written:

- A1 keeps two candidates connected when their anchors are equal or their lines overlap,
  and gives each candidate a compact form of the earlier ones.
- `independent/v1` gives no candidate or finding of the same review to any candidate.
  Findings and candidates of earlier reviews are still supplied. No candidate waits for
  another.
- After dispatch, findings are placed in candidate order, so the report does not depend on
  the order in which requests finish. Only exact repeats merge: the same path, lines,
  text, quoted code, source revision and suggestion. Other duplicates within one review
  stay separate findings.
- Saved runs without the marker resume with the earlier order.

The benchmark harness now reports, from the request records, the span, the wait and the
request time of each stage (`rb.py`, `timing` in each run row).

## Method

- Set: ReviewBench `dev`, 12 PRs, 126 golden TPs. Judge: muse, one pass per run.
- Model A through one connection, `--effort high`, `--concurrency 4`, second pass
  `candidates`, two cases at a time.
- Arm A: commit `726e949` (the 0.1.21 pipeline with request times). Arm B2: commit
  `5baa9d7`. Two runs each, one after another.
- The rule to adopt B2 was written in the benchmark protocol before the runs: golden TPs
  within the noise of A (at least 9), grounded precision at or above 70%, and lower
  assessment time and known tokens.

## Baseline of the pipeline of today (arm A)

These are the first measured request times. Before, every time in these files came from
the model of output tokens in [7-saved-runs.md](7-saved-runs.md).

| Value | Run a | Run b |
| --- | ---: | ---: |
| Median case wall time | 1274 s | 1273 s |
| Median span: first discovery pass | 246 s | 252 s |
| Median span: second discovery pass | 375 s | 405 s |
| Median span: assessment | 517 s | 542 s |
| Assessment requests in flight, median (range) | 1.4 (1.0–2.9) | 1.4 (1.0–2.7) |
| Admission waits | about 0 s | about 0 s |

- With `concurrency = 4`, assessment has a median of 1.4 requests in flight. In the case
  with the most candidates of run a (29), 2160 s of assessment requests ran in a 2016 s
  stage. This measures the serial chain that [3-assessment.md](3-assessment.md) describes.
- Assessment is the longest stage in 10 of 12 cases in each run. Its span is a median of
  48% to 50% of a case (29% to 70%).
- The stages follow one another. In every case the second pass starts when the first pass
  ends, and assessment starts 1 to 37 s after the second pass ends. The barriers of
  [2-pipeline.md](2-pipeline.md) are visible in the spans. 8 of the 12 `dev` cases
  have one batch, so these runs show little of the wait of one batch for the others.
- Admission waits are about 0 s: two cases with `concurrency = 4` rarely fill the 8 slots.
  The delay of the serial groups is not a wait, because the run holds those requests back
  before admission. It shows as a span much longer than the request time divided by
  `concurrency`.

## Independent assessment against the baseline (arm B2)

| Value | A a | A b | B2 a | B2 b |
| --- | ---: | ---: | ---: | ---: |
| Golden TPs (of 126) | 38 | 40 | 38 | 43 |
| Grounded precision | 77.5% | 72.9% | 75.0% | 78.8% |
| Candidates | 173 | 218 | 181 | 155 |
| Assessment tokens for each candidate | 36.2K | 41.9K | 19.9K | 20.1K |
| Largest assessment input of one request | 73K | 119K | 40K | 52K |
| Known tokens | 10.97M | 15.06M | 8.64M | 7.97M |
| Median assessment span | 517 s | 542 s | 249 s | 253 s |
| Assessment requests in flight, median | 1.4 | 1.4 | 3.3 | 3.2 |
| Median case wall time | 1274 s | 1273 s | 965 s | 1004 s |
| Sum of case wall times | 288 min | 327 min | 205 min | 198 min |

- **Decision by the rule set before the runs: B2 is adopted** on `dev`. Quality stays in
  the range of A, and assessment time and tokens fall.
- Assessment tokens for each candidate fall by about 48%. Discovery tokens do not change
  (4.6M to 6.0M in all four runs).
- The assessment stage falls by about 53%, and the median case by 22% to 24%. Assessment
  is now a median of 26% to 27% of a case and the longest stage in only 1 and 3 of 12
  cases. Discovery is now the larger part of a case.
- Assessment uses about 3.2 of the 4 slots. The rest is the tail of each stage: the last
  candidates finish one by one.

## What this settles and what it does not

Settled, on `dev` with model A, `effort = high` and `concurrency = 4`:

- Request times can be measured, and the stage spans confirm the serial chain and the
  barriers that the earlier files inferred.
- Removing the context and the order of the same review from assessment does not lower
  quality beyond the noise, and it halves the time and the tokens of assessment.

Not settled:

- A large change. No `dev` case is near the cancelled run (66 files, 166 candidates). The
  projection of [6-proposals.md](6-proposals.md) A1 (from 170–190 minutes toward 42–58)
  is still not measured.
- The holdout set (13 PRs, 216 golden TPs) and Martian. No run.
- The default configuration, `effort = medium` and `concurrency = 2`.
- Duplicates within one review were not counted separately. The finding counts (132 and
  105 against 115 and 142) show no rise.
- A gain in recall. B2 b finds 43 golden TPs, but two runs do not separate that from the
  noise.

## Effect on the goals of the pipeline of today

[9-goals.md](9-goals.md) is reference only; these values replace its estimates where they
apply.

| Goal | Arm A | Arm B2 |
| --- | --- | --- |
| M: each request saves its start and end time | Done (`726e949`) | Done |
| AG1: assessment uses the configured concurrency | 1.4 of 4 in flight | 3.2 to 3.3 of 4 |
| AG2 (a): the input of a candidate does not grow with earlier candidates | Largest input 73K–119K | Largest input 40K–52K |

## Next steps

These are proposals, not decisions.

1. Merge `726e949` (request times) on its own merit. It changes no behavior.
2. Run B2 on the holdout set and on one large change before `independent/v1` becomes the
   default of a release.
3. Measure the default configuration once, with request times.
4. With these times, discovery is the larger stage. The two discovery passes and their
   barrier are the next target: B2 in [6-proposals.md](6-proposals.md) (assessment during
   discovery) and the second pass that waits for all of the first pass.
