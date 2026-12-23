# Discovery without the sequential second pass

This file records the design that replaces the sequential second pass, after the user's
decision of 2026-12-13 ([README](README.md#decided-no-sequential-second-pass)), and its
measurement on ReviewBench `dev`.

Evidence status: **Measured**, live engine runs and a live LLM judge, recorded in the
companion `mortis-benchmarks` project (`reviewbench/results/README.md`, the 2026-12-13
sections "parallel second look and context package" and "duplicate merge instruction v2").
The code was measured on the engine branch `feat/parallel-discovery` and merged to `main` on
2026-12-14.

## The design

All parts are new-run defaults or policies since the merge; they were opt-in
when measured. Saved runs keep their own behavior.

| Part | What it does | Commit |
| --- | --- | --- |
| `second_pass = "parallel"` | Every discovery batch gets a second, independent look at the same time as the first. No wait for the whole first pass. First looks take slots and budget first. A unit is covered when either look completes | `67317fd`, `0c32d56` |
| `context_package = true` | Nearest build manifests, relative imports and test support of the changed files are added to each discovery request, up to 24 KiB per batch | `67317fd` |
| Unknown consumption | A request with unknown consumption stops its stage only when a token budget applies. Without a budget only its own batch or candidate fails; the request keeps its reservation and is never sent again (proposal R1 in [6-proposals.md](6-proposals.md), explicit user decision) | `0c32d56` |
| `dedupe/v2` | After assessment, one request per cluster of confirmed findings within 5 lines groups those that one code change would fix. The most severe finding stays; the others get `duplicate_of` | `0c32d56`, `7997887` |
| `independent/v1` | Assessment without the candidates of the same run ([20-measured-baseline.md](20-measured-baseline.md)) | `5baa9d7` |

## Measurement on `dev`

Model A, `effort = high`, `concurrency = 4`. The baseline is the sequential second pass
with independent assessment (B2 in [20-measured-baseline.md](20-measured-baseline.md)).

| Run | Golden TPs (of 126) | Grounded precision | Golden TPs with duplicate findings | Median case wall time | Run time | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B2 a, sequential second pass | 38 | 75.0% | 0 | 965 s | 106 min | 8.64M |
| B2 b, sequential second pass | 43 | 78.8% | 0 | 1004 s | 99 min | 7.97M |
| Exploratory, no merge (`67317fd`) | 53 | 77.2% | 33 | 652 s | 79 min | 10.32M |
| Confirmation b, `dedupe/v1` | 46 | 75.9% | 7 | 669 s | 82 min | 10.90M |
| Confirmation c, `dedupe/v1` | 42 | 72.9% | 9 | 660 s | 78 min | 9.68M |
| Confirmation b with `dedupe/v2` merges | 45 | 74.1% | 4 | 669 s | 82 min | 10.90M |
| Confirmation c with `dedupe/v2` merges | 40 | 70.8% | 5 | 660 s | 78 min | 9.68M |

- **Quality** stays in the range of the sequential second pass: a mean of 42.5 golden TPs
  against 40.5. The 53 of the exploratory run was a high draw; no recall gain is claimed.
- **Time** falls by about a third: the median case from 965–1004 s to 652–669 s, a run of
  12 PRs from 99–106 minutes to 78–82.
- **Tokens** rise by about 25%: two full looks of every batch, and the context package.
- **New defects:** the runs find 5 to 10 golden TPs that none of four earlier runs found.
- **Duplicates:** two independent looks report one defect twice in other words (33 in the
  exploratory run). `dedupe/v1` cut that to 7 and 9; `dedupe/v2` to 4 and 5. In a labelled
  replay, v2 merged 5 of 8 known duplicate pairs and 0 of 29 pairs of different defects.
- **Reliability:** no request had unknown consumption in the confirmation runs. In one run
  the second look covered 2 units whose first look returned an invalid result.

The rows with `dedupe/v2` are a derived evaluation: the v2 merge groups were applied to the
saved output of the confirmation runs and judged again. No fresh engine run used v2.

## Against the rule set before the runs

The confirmation rule (benchmark protocol `arms_note_2026_12_13b`): at least 38 golden TPs,
precision at or above 70%, median case below 965 s, at most 5 golden TPs with duplicate
findings, in each run.

- With `dedupe/v1`: not confirmed. Only the duplicate limit failed (7 and 9).
- With `dedupe/v2` merges: both runs pass every condition. Precision of run c is at the
  limit (70.8%).

## Holdout

One run on the 13-PR holdout set (216 golden TPs) with engine `7997887`, against the only
holdout run with the sequential second pass (engine 0.1.14), judged again with the same
judge. The engine generations differ, so this is a quality floor, not a clean comparison.

| Run | Golden TPs (of 216) | Grounded precision | Golden TPs with duplicate findings | Median case wall time |
| --- | ---: | ---: | ---: | ---: |
| 0.1.14, sequential second pass | 49 | 84.3% | 1 | 1073 s |
| `7997887`, this design | 90 | 82.8% | 15 | 1910 s |

- Not passed by its rule: quality passes (floor 39, precision at or above 70%), duplicates
  fail (15 against a limit of 8). `dedupe/v2` merged 169 duplicates; 8 of the 15 left are
  two findings of one file more than 5 lines apart, which the merge never compares.
- The recall of 90 is not attributed to the design: the current engine reviews more files
  and nominates far more candidates than 0.1.14.
- In a 375-file PR the two looks produced 484 candidates; assessment at `concurrency = 4`
  made it the longest case (3 h 20 min). Large changes multiply assessment work.
- A provider outage (HTTP 503 from 01:06 on 2026-12-14) hit only that case: 287 of its 959
  requests failed. It is counted as it is.

## Wider duplicate window (`dedupe/v3`)

A replay of the merge step only, on the holdout and dev findings, compared cluster windows
of 20 and 50 lines with the v2 instruction. No window merged a pair of different defects
(0 of 116 labelled pairs). The 50-line window merged 6 of 13 known duplicate pairs and is
`dedupe/v3` in commit `49741cb` (runs saved with v1 or v2 keep 5 lines). It is expected to
leave about 11 golden TPs with duplicates on holdout, still above the limit of 8; the limit
stays an open goal. No engine run used v3.

## Limits

- 12 PRs and one judge pass per run. The judge varies by 1 to 2 golden TPs between passes
  of the same findings.
- One run on the holdout set, against an older engine. No controlled comparison on a large change.
- The design does not separate the effect of the parallel look from the context package.
- No fresh engine run with `dedupe/v2`.
