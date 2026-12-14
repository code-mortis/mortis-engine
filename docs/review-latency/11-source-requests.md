# Source requests and token use

This file records measured evidence of what the model asks for in its source rounds. It
also shows where the input and output tokens go in discovery and assessment. The numbers
come from saved run histories.
Source references like `history.py:124-128` are relative to `src/mortis_engine/`.

Evidence status: **Reported**. One read-only investigation on 2026-12-12 produced these
numbers from read-only SQL on the run histories and read-only Git object reads. No
provider was called and no test ran.

## Summary

- The data holds 953 review runs, 18,279 attempts and 5,727 pinned assessment inputs.
  Benchmark rows dominate. Almost all runs are model A at effort high.
- 39.8% of discovery tool calls re-read lines that the request already contains.
  Definitions of used symbols are 22.3% of the calls and imported files are 17.8%.
- 36% of first-pass batches use 5 requests.
- 88% of tool rounds ask only for categories a-e. The figure is 61% without category d.
- Each discovery round resends a median of 98% of the previous input. 73% of discovery
  input tokens are in rounds 1 and later.
- 38.5% of candidates need assessment round 1. 7.2% need round 2.
- Final citations cover a median of 6.4% of the supplied lines.
- `history` and `prior_candidates` are 37.6% and 35.9% of assessment round-0 bytes. The
  whole current file is 14.0%.
- Assessment marked 231 of 5,649 candidates as duplicate. Later rounds produce more
  output, not less. No usable graph evidence exists.

## Data used

- 646 history databases: 4 saved state directories and 642 benchmark databases. The
  benchmark databases are the local run data of the companion `mortis-benchmarks` project.
- 953 review runs, 18,279 attempts and 5,727 pinned assessment inputs.
- Benchmark rows dominate:
  - Discovery batches: 2,057 benchmark and 257 saved.
  - Assessed candidates: 5,382 benchmark and 267 saved.
- Almost all runs are model A at effort high.

## What is stored

| Store | Saved | Not saved |
|---|---|---|
| `attempts` (`history.py:124-128`) | `input` is a hash only. `record` holds status, usage (input, output, reasoning, cache read), reservation and the unknown flag. `result` holds the parsed result: discovery `tool_calls` (`read_source` path and lines, `search_source` symbol) or the final output. For assessment it holds `verdict`, `relationship`, `required_paths`, `required_base_paths` and `evidence` (path, lines, quote). | Request body, instructions, raw response, **tool results (the returned source)**, timestamps |
| `assessment_inputs` | The full **round-0** context: finding, whole current file, diff, `history`, `prior_candidates`, background, rules, changed paths. Also `retained_objects`. | The expansions of rounds 1 and 2. The investigation rebuilt them from Git at head. |
| `runs.report` | `units` (key, path, lines), candidates, findings, the `usage.requests` list, `code_graph` | Batch to unit map. The investigation rebuilt it from `"pr:"+fingerprint(unit keys)[:32]` (`review/engine.py:281`) and matched 2,165 of 2,314 batches. |
| `review_graphs` | Graph JSON (graph runs only) | - |
| Benchmark `runs/<arm>/<case>.{json,meta.json,stderr.txt}` | Report, wall seconds and arm. The stderr file has progress text but no timestamps. | Transcripts and tool logs |

The round counts exclude 1,168 requests: 1,089 output-limit recovery requests (`:unit:`
keys) and 79 lens-arm requests.

## Discovery source rounds

Requests per batch, first pass:

| Effort | Batches | 1 request | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| High | 2,016 | 383 | 291 | 333 | 283 | **724 (36%)** | 2 |
| Medium | 43 | 19 | 8 | 16 | - | - | - |

Medium effort counts are for 1, 2 and 3 requests.

- 5,368 request rounds had tool calls. Calls per round: median 2, P90 4, maximum 10.
- 8,718 calls were reads (`read_source`) and 2,256 were symbol searches
  (`search_source`).

Each target is compared with the batch's own files. 10,387 calls are in mapped batches.

| Category | All calls | Reads | Searches |
|---|---|---|---|
| a0: lines that the shown unit already contains | **39.8%** | 50% | - |
| a: same file, outside the unit (or a search for a symbol defined there) | 6.9% | 5% | 15% |
| b: file imported by the changed file | 17.8% | 22% | - |
| c: caller (a file that imports the changed file) | 3.8% | 5% | - |
| d: definition of a symbol used in the unit | 22.3% | 10% | 70% |
| e: tests | 0.9% | 1% | - |
| f: config, build, docs | 2.2% | 3% | - |
| g: unrelated, or same directory with no link | 5.5% | 3% | 15% |
| x: unreadable | 0.8% | 1% | - |

- **Re-reads (a0) are real, not a mapping error.** The request already carries each
  unit's source (`review/engine.py:233-242`).
- The re-read share is 52% in round 0 and 60% in round 3. It shows in both prompt
  versions: 1,468 of 2,717 reads in legacy runs and 2,670 of 5,517 in v3 runs.
- A read returns median 80 lines (P90 280) and 2.7 KB (P90 10.8 KB). 29% of reads ask
  for a whole file.
- Bytes returned per round, capped at 64 KiB: median 6.1 KB, P90 19.6 KB.

**Rounds that could be avoided:**

- 4,468 of 5,074 tool rounds (**88%**) asked only for categories a-e. Without the
  heuristic category d, the figure is 3,101 (61%).
- 1,346 of 1,742 batches (77%) asked only for a-e in every round.

## Assessment evidence rounds

The sample is 5,649 candidates in 783 runs.

- **38.5%** of candidates needed round 1 and **7.2%** needed round 2.
- 2,700 requests asked for 4,997 paths: median 2 paths per request, P90 3, maximum 8.
- Each request added median 14.2 KB (P90 44.8 KB).

Requested paths, compared with the finding's file:

| Category | Share |
|---|---|
| d: symbol definitions | 37.6% (base revision included) |
| b: imported by the finding's file | 29.6% |
| g: unrelated or same directory | 11.8% |
| c: callers | 9.1% |
| e: tests | 7.3% |
| f: config | 2.8% |
| Base revision of the same file | 1.1% |

2,140 of 2,700 requests (79%) asked only for a-e. Without d, the figure is 1,122 (42%).

Final verdict by number of rounds:

| Rounds | Confirmed | Rejected | Uncertain |
|---|---|---|---|
| 1 (n=3,472) | 78% | 19% | 2% |
| 2 (n=1,772) | 61% | 33% | 5% |
| 3 (n=405) | 31% | 29% | **40%** |

**Citations in final results.** Citations cover only a small part of the source that is
sent:

- Cited lines divided by supplied lines: median **6.4%**, P10 1.9%, P90 20.8%, mean 9.5%.
- Each citation spans median 7 lines (P90 17), n=20,842.
- The candidate gets median 272 lines of source (P90 662).
- 9,167 cited paths: the finding's file 62%, other files 36%, tests 2%.

## Token composition

**Assessment round 0** (pinned bytes, n=5,649):

| Part | Median | P90 | Share of all bytes |
|---|---|---|---|
| history | 5.7 KB | 104 KB | **37.6%** |
| prior_candidates | 5.1 KB | 92 KB | **35.9%** |
| whole current file | 9.9 KB | 27 KB | 14.0% |
| diff | 3.4 KB | 16.5 KB | 7.4% |
| finding | 2.7 KB | 4.6 KB | 3.0% |
| rules, background, metadata | ~1.3 KB | 2.4 KB | 2.1% |
| graph | 0 | 0 | 0 |
| Total | 37.9 KB | 242 KB | - |

- The instructions are not stored. A fit gives
  `input_tokens ≈ 2,368 + 0.255 × context bytes` (n=5,628). The intercept, about 2.4k
  tokens, is approximately the instructions plus the schema.
- The whole file is median 26% of a request's bytes.
- From one round to the next, median 75% of the input tokens are resent unchanged
  (P10 36%, n=2,569).

**Discovery:**

- Round-0 input: median 22.7k tokens (P90 29.3k).
- Unit source: median 51 KB. This is about **59%** of round-0 input. It is an estimate
  from the fit `8,058 + 0.258 × unit bytes` (n=2,109).
- Each round resends median **98%** of the previous input (P10 81%). Each round adds
  median 381 tokens (P90 4.1k).
- **73%** of all discovery input tokens (125.7M of 172.5M) are in rounds 1 and later.
  72% of those tokens were cache reads.
- The diff and instructions are not separable, because the request body is not stored.

## Redundancy

**Assessment, whole files:**

- 111.7 MB sent over all rounds and 77.8 MB in round 0, against 31.9 MB unique per run.
  That is 3.5 times the unique bytes.
- 4,166 candidates share a file with at least one other candidate.
- `history` and `prior_candidates` are 407 MB of the 554 MB of round-0 context.

**Discovery reads:**

- 641 of 4,249 (run, path) pairs were read by more than one batch.
- 36.6 MB were read in total. The unique-byte lower bound is 20.3 MB.

## Output

Reasoning is 86-93% of output in every stage and round.

| Stage | Round | Median output tokens | P90 |
|---|---|---|---|
| Discovery | 0 | 2,676 | 8.0k |
| Discovery | 1 | 3,286 | 10.3k |
| Discovery | 2 | 4,029 | 11.0k |
| Discovery | 3 | 4,648 | 11.1k |
| Discovery | 4 (final) | 10,526 | 16.4k |
| Assessment | 0 | 4,446 | 6.9k |
| Assessment | 1 | 5,304 | 8.0k |
| Assessment | 2 | 6,096 | 9.2k |

**Later rounds produce more output, not less.**

Assessment output by final verdict:

| Final verdict | Share of output | Share of input |
|---|---|---|
| Rejected | 28.6% (11.7M tokens) | 32.1% |
| Confirmed | 61.4% | - |
| Uncertain | 9.9% | - |

## Clustering

- Candidates per (run, file): 1,483 files had 1 candidate, 610 had 2, 322 had 3, 135 had
  4, 84 had 5, and 134 had 6 or more.
- 1,535 of 5,649 candidates overlap another candidate's lines in the same file.
- Assessment marked 231 candidates `duplicate`. Only 113 of these overlap by location.
- The investigation did not map candidates to functions or classes.

## Runs with the code graph

Only `dev-0.1.16-graph-a` and `graph-b` (12 cases each) and one smoke run exist.

- The graph enriched only 0-3 paths. 8 of 12 cases got a graph of about 210 bytes.
- Matched completed cases, graph vs baseline:

| Comparison | Cases | Discovery requests | Tool calls | Findings | Rounds per batch |
|---|---|---|---|---|---|
| a vs a | 8 | 47 vs 48 | 45 vs 63 | 23 vs 22 | 3.42 vs 3.27 |
| b vs b | 11 | 60 vs 58 | 66 vs 76 | 28 vs 22 | 2.89 vs 3.64 |

- In b vs b, discovery input was +19% with the graph.
- Baseline a vs baseline b alone differ by 99 vs 87 tool calls, so these differences are
  inside the noise.
- The results README of the benchmarks project (`reviewbench/results/README.md:139`)
  calls the gain noise.
- Graph-enabled requests: re-reads 31% and callers 7%, against 40% and 4% without the
  graph (n=147 vs 10,240 calls).
- **No usable graph evidence exists.**

## Limits

- Categories b, c, d and g come from regex heuristics: import lines that contain the
  target's file stem, and definition keywords. Category d is the weakest.
- Read bytes are the requested ranges at head, cut at end of file. The investigation did
  not apply the 400-line paging. The bytes that searches return are unknown.
- The investigation did not map candidates to symbols. It did not check the request-body
  layout beyond `engine.py:233-242`.
- Treat d and the "avoidable" percentages as upper-bound estimates.

To measure this directly, log per request:

- the request body size by part (instructions, units, diff, supporting source, history,
  graph);
- the tool results, with byte counts and paths;
- start and end times.

The proposals that use this evidence are in [6-proposals.md](6-proposals.md). The state
of the code graph is in [10-code-graph.md](10-code-graph.md).
