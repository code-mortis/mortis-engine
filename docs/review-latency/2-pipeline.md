# Pipeline, barriers and the second discovery pass

This file maps one `mortis review` run from start to finish and shows where it waits.
Paths are relative to `src/mortis_engine/`.

Evidence status: **Checked** for `review/execution.py:84-92,219-233`,
`review/run_policy.py:47`, `review/service.py:40-42,296,322-330`,
`review/engine.py:35`, `review/settings.py:37-52` and `review/workflows.py:546,610-613`.
All other references are **Reported**.

## Stage order

1. CLI `run` (`cli/review.py:224`) calls `review_local` (`review/service.py:93`).
2. Snapshot, settings and policy markers (`review/service.py:52,112-181`,
   `run_policy.new_run`). Local work only.
3. `comparison.decide`, then `history.begin` saves the plan (`review/service.py:212-237`).
4. Planning: `planning.plan_review` (`review/planning.py:610`). Affected-caller discovery
   is local Git and AST work inside planning (`review/planning.py:533`).
5. Optional `--graph` enrichment with the Docker parser (`review/service.py:266-281`).
   **Barrier** before discovery.
6. `engine.run` (`review/service.py:296`). It prepares all batches, then dispatches.
7. First discovery pass: `run_batches` (`review/execution.py:226`), with `concurrency`
   batches at a time.
8. **Barrier.** Then the second discovery pass (`review/execution.py:227-231`), then the
   merge and the report.
9. **Barrier.** `postprocess` starts only after `engine.run` returns
   (`review/service.py:322-330`).
10. Optional verification with `auto_resolve`. It completes before assessment
    (`review/workflows.py:505-510`). The default is off.
11. Assessment `dispatch` (`review/workflows.py:599`). See [3-assessment.md](3-assessment.md).
12. **Barrier.** Summary, one provider request (`review/workflows.py:610-613`). Then local
    steps: decisions, fix prompts and status.
13. `history.finish` (`review/service.py:335`).

A review sends no background request. It only reads the `background` text.

## Planning: how many discovery requests

- Files are processed in sorted path order. `split_units` cuts each file at
  `max_unit_bytes` (default 49152).
- Units are packed across files up to `max_batch_bytes = 98304` (`review/planning.py:611`).
- A batch is halved when the provider context reservation fails.
- The number of batches is about the total unit bytes divided by 96 KiB. It does not
  depend directly on the file count.

## Discovery: cost of one batch

- The source round limit is `ROUNDS = {"low": 1, "medium": 2, "high": 4}`
  (`review/engine.py:35`).
- The rounds of one batch run in sequence. Each round is a new request that sends the full
  context again, with all supporting sources collected until then
  (`review/engine.py:639-641`).
- An invalid result gets one repair. A malformed response gets one repair.
- Output-limit recovery splits a batch into one request for each unit, with a doubled
  output limit (`review/engine.py:644-674`).
- Worst case for a batch of k units: about L + 2 + k requests, where L is the round limit.
  This count is an inference from the loop.

In the cancelled run, 29 batches used 116 requests: 4 requests for each batch on average,
in sequence. With `effort = high`, discovery time depends on this chain, not on `concurrency`.

Over 2,016 first-pass batches at `effort = high`, 36% use 5 requests. 39.8% of the tool
calls read lines that the request already contains, and most of the other calls ask for
source that can be predicted ([11-source-requests.md](11-source-requests.md)).

## The three barriers

| Barrier | Code | Why it exists |
| --- | --- | --- |
| Second pass waits for all of pass 1 | `review/execution.py:226-231` | `second_pass_batches` takes all first outcomes |
| Assessment waits for all discovery | `review/service.py:296` then `:330` | Candidate IDs use the index in the final findings list (`review/workflows.py:546`) |
| Summary waits for all assessment | `review/workflows.py:610-613` | Stage order only. The summary reads the report from before assessment |

## Second discovery pass

Measured effect is in [../second-pass.md](../second-pass.md): the best results, with
about 6 points more recall and higher precision, for about 2 times the tokens. Most of
the added cost is assessment of the added candidates.

The objectives keep the results of the pass ([README.md](README.md#objectives)). The two
checklists below are a reference of the code that the pass touches. They are not proposals.

### How it is selected

- CLI flag: `cli/review.py:322-324`, mapped at `:229-230`.
- Setting: `second_pass: StrictBool | Literal["candidates"] | None = None`
  (`review/settings.py:40`).
- Default for a new run: `"candidates"`, or `False` for a comparison review
  (`review/run_policy.py:47`).
- Resume: a plan without the key gets `False` (`review/service.py:180-181`).
- Hosts that call `engine.run` directly get no second pass unless they set it.

### What it does

- It runs after all first-pass batches finish.
- `second_pass_batches` (`review/engine.py:677-707`) sends the full first message again,
  with the completed units, the previous candidates and the context units.
- Its task key is the batch key plus `:discovery:2`.
- It removes exact repeats by fingerprint (`review/execution.py:244-253`).

### Checklist: default to off (reference only)

- `review/run_policy.py:47`
- Comment at `review/settings.py:38-40`
- Help text at `cli/review.py:323`
- `tests/review/test_run_policy.py:16,32-45`
- `tests/review/test_second_discovery.py:269-319`
- `tests/review/test_command.py:91-103`
- `tests/review/test_affected_caller_workflow.py:71`
- `README.md:217,305-317`
- `docs/second-pass.md:1-15`
- `CHANGELOG.md`

### Checklist: delete the feature (reference only)

All of the items above, and:

- `engine.second_pass_batches` and `review/execution.py:23,31,50,57,224-265`.
- The `discovery_pass` argument of `on_outcome`. This is a public host API (`README.md:684`).
- The `second_pass` report section and the `second_pass_*` errors
  (`review/execution.py:257-265`, `review/service.py:311-312`).
- The plan key `second_pass` (`review/service.py:173,179-181,212,232`, `review/comparison.py:27`).
- The `new_run(second_pass=)` parameter (`README.md:653`).
- Preview guards at `cli/review.py:227-228,249-250` and `tests/review/test_preview.py:171`.
- `docs/review-improvements/2-scope-preview.md:61` and all of
  `tests/review/test_second_discovery.py`.

### Compatibility constraints

- Keep the `RepoSettings.second_pass` field. Saved overrides are applied again on resume,
  and `mortis.toml` files are validated against the strict model.
- A finished run returns its saved report.
- A run in progress keeps its saved `:discovery:2` records. Unknown-consumption
  reservations must not be replayed or released.

## Settings that reduce work today

| Setting | Default | Effect |
| --- | --- | --- |
| `--second-pass=off` or `second_pass = false` | `candidates` | No second pass. Recall and precision decrease |
| `effort` | `medium` | `medium` gives 2 source rounds, `high` gives 4 |
| `concurrency` | 2, range 1 to 8 | Batches and candidates in flight |
| `review_sensitivity` | `balanced` | `low_noise` adds a refute request for each confirmation |
| `incremental`, `skip_unchanged` | `False` | Review less, in commits mode only. They disable the default second pass |
| `exclusions`, file policy | Empty | Fewer files |

No setting disables the summary.
