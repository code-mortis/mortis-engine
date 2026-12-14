# Proposals

**These are proposals. There is no plan.** No proposal is decided, none has an agreed
order, and none is implemented. Every effect is an estimate until it is measured.

The proposals are grouped by the objectives in [README.md](README.md#objectives). Paths
are relative to `src/mortis_engine/` unless they start with `tests/`, `docs/` or a root
file name.

The goals are in [9-goals.md](9-goals.md). Request time follows the output tokens
([7-saved-runs.md](7-saved-runs.md)): a proposal that removes a serial step or decreases
the output decreases the time; a proposal that only decreases the input decreases the
cost.

| ID | Proposal | Objective |
| --- | --- | --- |
| M1 | Save the start time and the end time of each request | Condition: measurement |
| D1 | Second pass for each batch | 1: discovery |
| D2 | Two discovery passes at the same time | 1: discovery |
| D3 | Rounds of a batch in sequence: see C1 and D4 | 1: discovery |
| D4 | Line numbers in the unit source | 1: discovery |
| A1 | Independent assessment | 2: assessment, and 1 |
| A2 | Reject-only triage for each file | 2: assessment |
| A3 | Batched judge in place of one request for each candidate | 2: assessment |
| A4 | Separate effort for assessment | 2: assessment |
| A5 | Verdict first | 2: assessment |
| A6 | Shared cache prefix | 2: assessment |
| A7 | Stale-anchor check before the request | 2: assessment |
| C1 | Context packet before the first discovery request | 1: discovery |
| C2 | Symbol slices in place of whole files | 1 and 2 |
| C3 | Assessment evidence before the request | 2: assessment |
| C4 | Review depth by risk | 1: discovery |
| C5 | Deterministic facts for assessment | 2: assessment |
| R1 | Unknown consumption stops only its own request | 3: reliability |
| R2 | Streaming responses with an idle timeout | 3: reliability |
| B1 | Summary at the same time as assessment | General: barriers |
| B2 | Candidates flow into assessment during discovery | General: barriers |
| G1 | Higher default `concurrency` | General |
| G2 | Separate model for a stage | General |
| G3 | Default time budget for very large reviews | General |

## Rules that every proposal must respect

- New behavior applies to new runs only, behind a saved policy marker. Saved runs replay
  with the policy they pinned. Follow the pattern of `_assessment_policy` in
  `review/run_policy.py:42` and `saved_assessment_policy` in `review/workflows.py:27-33`.
- Never replay a dispatched request with unknown consumption. Its reservation stays.
- Never switch the provider, the profile or the credentials without an explicit setting.
- Keep partial results, explicit errors and coverage labels.
- CLI JSON and Python results keep their versioned contract.
- Verify the cited lines before a change. Items marked **Reported** in the other files
  were not read a second time.
- Offline tests show that the wiring is correct. They do not show quality. Quality needs
  a benchmark run, and a live run needs explicit authorization.

## Condition: measurement

### M1: save request times

**Problem.** The saved data has no start time and no end time for a request
([1-cancelled-run.md](1-cancelled-run.md)). No objective can be verified without them.

**Change.** Add a start time and an end time to each saved attempt in `history.py`
(attempt writes are at `history.py:338-347`, reported).

**Constraints.**
- The schema upgrade must open existing databases. Old rows keep empty times.
- Do not add the times to a versioned report in this proposal.

**Tests.** An upgrade test on a database of the previous schema. A test that a mocked
request saves both times.

**Verification.** One SQL query gives the duration of each request and the number of
requests in flight for each stage.

## Objective 1: discovery

The second pass stays. Its results are part of the general objective. These proposals
decrease its time.

Most of the cost of the pass is the assessment of the candidates that it adds: 7.45M of
11.93M tokens in the benchmark were assessment ([../second-pass.md](../second-pass.md)).
Thus proposal A1 is also the largest contribution to objective 1.

### D1: second pass for each batch

**Problem.** The second pass starts only after all first-pass batches finish
(`review/execution.py:226-231`).

**Change.** Start the second pass of a batch when the first pass of that batch finishes.
Its requests use free slots while other first-pass batches run.

**Open questions.**
- Does a second-pass request depend only on the outcome of its own batch?
  `second_pass_batches` (`review/engine.py:677-707`) takes all first outcomes today.
- Can the task key stay `<batch key>:discovery:2`, so that saved records keep their identity?

**Constraints.** Saved `:discovery:2` records, the `second_pass` report section, partial
coverage labels, and the `discovery_pass` argument of `on_outcome`.

**Effect.** Not known. The time split between the two passes is not recorded. M1 gives it.

### D2: two discovery passes at the same time

**Change.** Run two independent discovery passes in parallel and merge the candidates.
Cursor and SWR-Bench use this pattern ([5-other-tools.md](5-other-tools.md)).

**Drawbacks for this engine.**
- The second pass today gets the first candidates as avoid-repeat context. Parallel passes
  do not have it, so they give more duplicate candidates and more assessment work.
- The `candidates` selection needs the first results. Parallel passes must cover all
  units, so discovery tokens double.
- The results of the pass are measured. The results of parallel passes are not.

**Assessment of the proposal.** Weaker than D1, unless a benchmark shows equal quality.

### D3: rounds of a batch in sequence (see C1 and D4)

**Problem.** A batch can use 4 source rounds with `effort = high`. The rounds run in
sequence, and each round sends the full context again (`review/engine.py:35,639-641`). In
the cancelled run, 29 batches used 116 requests, 4 for each batch on average. Discovery
time depends on this chain, not on `concurrency`.

**State.** Proposals C1 and D4 address this chain. In 2,016 first-pass batches at
`effort = high`, 36% use 5 requests ([11-source-requests.md](11-source-requests.md)).
This chain sets the minimum time of a small review: in
the benchmark, a review of one batch takes a median of 4.8 minutes with no second pass
and 11.0 minutes with it ([7-saved-runs.md](7-saved-runs.md)). The open project most
similar to this engine has the same limit: its longest group sets the time
([8-latency-references.md](8-latency-references.md)). M1 must first show how long each
round takes.

### D4: line numbers in the unit source

**Problem.** 39.8% of the discovery tool calls read lines that the request already
contains. For reads alone, the share is 50%
([11-source-requests.md](11-source-requests.md)). These calls use source rounds, and each
round is one more request in sequence.

**Hypothesis (not verified).** The unit source goes into the request as plain text with
only its first line number and its last line number (`review/planning.py:315-318`,
`review/engine.py:200-202`). A finding must cite exact lines, and a read of a short range
gives them. Assessment already numbers each source line (`workflow.py:48-61`).

**Change.** First find the cause: sample the calls that read known lines, and compare the
requested ranges with the lines that the findings cite. If the hypothesis is correct,
number the lines of the unit source in the discovery request.

**Constraints.** A new request layout changes every request digest. It applies to new
runs only, with a new prompt version (`review/run_policy.py:41`).

**Effect.** Not known until the cause is known. The upper bound is the share of these
calls: 39.8%.

**Verification.** The share of calls that read known lines, in the benchmark, before and
after.

## Objective 2: assessment

### A1: independent assessment

**Problem.** The serial chain and the growing context ([3-assessment.md](3-assessment.md)).
In 5,649 assessed candidates, `history` and `prior_candidates` are 73.5% of the round-0
input bytes. Assessment marked only 4% of the candidates as duplicates
([11-source-requests.md](11-source-requests.md)). The serial order exists to find those
duplicates.

**Change, for new runs.**
1. Connect two candidates of the same run only when their code anchors are equal or their
   line ranges overlap in the same path. A shared path alone, or a cited path, no longer
   connects them. Owners: `related_history` (`review/assessment.py:186-237`) and
   `_independent_batch` (`review/workflows.py:425-457`).
2. Put a compact form of each prior candidate into the context: ID, path, lines, title
   and verdict. Do not include the full snapshot and the full result. Owner:
   `build_context` (`review/assessment.py:308-320`).
3. Apply the same two rules to findings that this run confirmed
   (`review/workflows.py:575-578`). Findings from earlier runs keep the current rules.

**Open questions.**
- Which marker carries the change: a new value of `_assessment_history_policy`
  (`review/run_policy.py:39`) or a new assessment policy version.
- The exact line fields of a candidate snapshot.
- Whether the instructions (`review/assessment_policy.py:70-85`) need new text for the
  compact prior candidates.

**Constraints.**
- `replay_order` and saved predecessors (`assessment_dispatch.py:28-43`).
- Pinned inputs and `retry_assessment` (`assessments.py:89-135,283`).
- The `mortis.assessment/v1` report for each candidate.
- Request digests change, so the change must not apply to a saved run.

**Tests.**
- `tests/review/test_workflows.py:258` stays valid for the current policy.
- New: many candidates in one file with separate line ranges are dispatched up to
  `concurrency` at a time.
- New: two candidates with overlapping lines or an equal anchor still run in sequence, and
  the second one sees the first.
- New: the context size of a candidate does not grow with its position.
- New: a run saved with the current policy resumes with the current behavior.

**Verification.**
- With the times of M1, assessment of a large change uses the full `concurrency`.
- The input of a candidate stays near the size of a candidate with no predecessor.
- The benchmark shows no material loss of precision and no material increase of duplicates.

**Risk.** Duplicate findings in the report. A deterministic merge by fingerprint or
anchor after dispatch can limit them.

**Estimate.** Time: the serial groups disappear, so the cancelled run moves from 170 to
190 minutes toward its ideal of about 42 to 58 minutes. Tokens: about 3M assessment input
tokens instead of 25M to 30M (166 candidates at a median of 11k tokens, with the measured
share of second and third rounds). The smaller input decreases the cost, not the time.

### A2: reject-only triage for each file

**Change.** A new stage sends one request for each file with all its candidates. It can
only reject, and a rejection must cite evidence that passes validation. Survivors, and
all candidates of a failed triage request, get the full assessment without change.

**Basis.** 58 of 120 assessed candidates were rejected in the cancelled run. Batched
judges are the common pattern in other tools ([5-other-tools.md](5-other-tools.md)).

**Constraints.** A new stage name and a new saved marker. The stage name keeps its
unknown-consumption state apart from assessment.

**Risk.** A false rejection decreases recall. Two studies measured this effect for
verification stages.

### A3: batched judge in place of one request for each candidate

**Change.** One request judges all candidates of a file or a batch and gives all verdicts.
This is a change of strategy, not an adjustment.

**Basis.** Cloudflare, Qodo and CodeRabbit use one judge pass
([5-other-tools.md](5-other-tools.md)).

**Constraints.** It breaks the contracts for each candidate: one pinned input for each
candidate, `retry_assessment`, the `mortis.assessment/v1` report, and `stage_errors` for
each candidate. One request with unknown consumption affects all its candidates.

**Assessment of the proposal.** The largest change in this file. A2 gives part of the
effect inside the current contracts.

### A4: separate effort for assessment

**Change.** A new explicit setting for the assessment effort, saved in the pinned options.
`_ask` (`review/workflows.py:72-85`) reads it. The default equals the run effort, so a
run without the setting does not change.

**Constraints.** The model and the connection do not change.

**Verification.** The benchmark gives the precision at each assessment effort.

**Effect on time.** Direct: less output for each request means a shorter request
([7-saved-runs.md](7-saved-runs.md)).

### A5: verdict first

**Change.** The assessment output gives the verdict before the explanation.

**Basis.** BitsAI-CR measured 1.7 seconds against 31 seconds for each sample, with higher
precision ([5-other-tools.md](5-other-tools.md)).

**Constraints.** A change of the output schema changes the request digests.

**Effect on time.** Direct: less output for each request means a shorter request
([7-saved-runs.md](7-saved-runs.md)).

### A6: shared cache prefix

**Change.** Put the shared sources, the diff and the rules first in the request, and the
candidate last. Use one cache key for each file, not for each candidate
(`workflow.py:48-61,261`, `llm_http.py:291-301`).

**Basis.** 565 cache-read tokens against 9.10M input tokens in the cancelled run. Over all
runs, assessment sends whole files 3.5 times, and 4,166 of 5,649 candidates share a file
with another candidate ([11-source-requests.md](11-source-requests.md)). A request in
parallel cannot read a cache entry until the first response starts, so one request must
go first ([12-graph-references.md](12-graph-references.md)).

**Constraints.** The new order changes every request digest. After A1, the inputs are small.
The effect is on cost: prefill adds only seconds, so the time changes little.

### A7: stale-anchor check before the request

**Change.** Before the request, reject a candidate whose `existing_code` does not match
the cited lines of the current source. A check of the same kind runs after the request
today (`review/assessment.py:460-462`, reported).

**Constraints.** The result must be an explicit rejected result with a reason. It must
never remove a candidate silently.

## Context from the code graph

These proposals use the code graph to replace work of the model or to replace context.
They do not add context. The evidence is in [10-code-graph.md](10-code-graph.md),
[11-source-requests.md](11-source-requests.md) and
[12-graph-references.md](12-graph-references.md).

Rules for this group, from the evidence:

- The graph must replace source or rounds. Today it only adds whole neighbor files, and
  that text goes again in each source round.
- Assemble the context before the request. Do not give the graph to the model as an
  optional tool: in the references, that adds turns and tokens.
- Use one hop at most, and slices or signatures, not whole files. Flat context next to
  the diff lowers review quality in two studies.
- A missing edge proves nothing. An unresolved fact is "unknown", never "false".
- Graph text comes from untrusted source. Treat identifiers and comments as data.
- No usable measurement of the graph exists today. Each proposal needs a benchmark with
  the graph on and off, for quality, tokens, rounds and time.

### C1: context packet before the first discovery request

**Problem.** The source rounds of a batch run in sequence. In the measured data
([11-source-requests.md](11-source-requests.md)):

| What the model asks for in a source round | Share of tool calls |
| --- | ---: |
| Lines that the request already contains | 39.8% |
| The definition of a symbol that the unit uses | 22.3% |
| A file that the changed file imports | 17.8% |
| The same file, outside the unit | 6.9% |
| A caller of the changed code | 3.8% |
| Tests, configuration, build, documents | 3.1% |
| No relation | 5.5% |

- 88% of the tool rounds ask only for source that the request has or that can be
  predicted: the first five rows, and tests. Without the weakest category (definitions),
  the value is 61%.
- The exploration rounds produce 58% of the output tokens of a chain of 5 requests
  (medians: 2,676, 3,286, 4,029 and 4,648 tokens, then 10,526 for the last request).
- 73% of all discovery input tokens are in round 1 and later.

**Change.** Before the first request, assemble one packet for each unit:

- the definitions of the symbols that the unit uses, as a body or as a signature;
- the rest of the enclosing symbol, when the unit cuts it;
- with lower priority, callers and tests.

The packet replaces the whole neighbor files of the enrichment of today
(`code_graph/enrichment.py:118-143`). One bounded source round stays for what the packet
does not have.

**What the graph needs.**
- A lookup of a definition by name in the snapshot. Declared symbols with line ranges
  exist (`code_graph/contracts.py:134`).
- Import resolution for more than relative Python and JS/TS imports.
- The graph step must run before batch preparation. Today it runs after planning
  (`review/service.py:266`).

**Estimate.** Time: up to 58% less for a chain of 5 requests. Tokens: up to 73% of the
discovery input. Both are upper bounds, because the categories come from heuristics, and
72% of the later-round input is already cache reads.

**Risk.** Recall and precision can change. Context that the model did not ask for can
distract it, and fewer rounds can mean fewer checks. Several tools moved from prepared
context to an agent loop and report better quality
([12-graph-references.md](12-graph-references.md)).

**Constraints.** The parser stays isolated. A new extraction needs a new extractor
version and fresh snapshots. The graph needs Docker in a review today, so the packet is
optional or needs a second path. Exclusions and redaction apply before the parser.

### C2: symbol slices in place of whole files

**Problem.**
- Discovery cuts units by bytes, not by syntax (`review/planning.py:458-516`). The unit
  source is about 59% of the round-0 input (median 51 KB).
- Assessment sends the whole current file: a median of 272 lines. The final citations
  cover a median of 6.4% of the supplied lines, and one citation spans a median of 7 lines.

**Change.** Cut units at symbol boundaries. In assessment, send the enclosing symbol of
the finding, the diff hunk and the definitions that it uses, with numbered lines.

**Basis.** For review, the diff alone is too little and a slice anchored to the change is
the best measured context ([12-graph-references.md](12-graph-references.md)).

**What the graph needs.** Symbol ranges, which exist, and a lookup of the enclosing symbol
of a line.

**Effect.** Tokens: direct. Time: small, because input adds only seconds. An indirect
effect on the output is possible and not measured.

**Risk.** A slice can omit the line that matters. 36% of the cited paths are files other
than the file of the finding. The request for more source must stay.

**Constraints.** Unit keys and request digests change, so it applies to new runs only.

### C3: assessment evidence before the request

**Problem.** 38.5% of the candidates need a second request, and 7.2% need a third. The
paths that they ask for: definitions of symbols 37.6%, files that the finding's file
imports 29.6%, callers 9.1%, tests 7.3%. 79% of these requests ask only for such
categories. Without definitions, the value is 42%.

**Change.** Add slices of those categories to the round-0 context of the candidate. They
replace the `related_paths` list of names (`review/workflows.py:88-96`), which no
assessment instruction uses (reported as inferred).

**Estimate.** From the medians, a candidate uses about 6,900 output tokens today (4,446
for round 0, plus 5,304 for 38.5% and 6,096 for 7.2% of the candidates). Without the
predictable requests, that is 15% to 28% less. The upper bound is 36%.

**Risk.** Every request gets more input to save a round in 38.5% of them. The slices must
be small, or the cost increases.

**What the graph needs.** The same lookups as C1. Callers need reverse imports or call
edges. Call edges do not exist today.

### C4: review depth by risk

**Change.** Choose the effort and the second pass for each unit from deterministic facts:
generated files and documents, no inbound reference, a changed exported symbol, security
paths.

**Basis.** Other tools use tiers by size and path, and one reports a cost of 0.20, 0.67
and 1.68 dollars for each tier. Predictive test selection is the nearest measured
analogy: about one third of the work for more than 99.9% of the faulty changes
([12-graph-references.md](12-graph-references.md)).

**Risk.** Recall. No source publishes a miss rate for review depth by risk, and no source
uses inbound references for it. This proposal has the largest possible effect and the
least evidence.

**What the graph needs.** Reverse imports and export facts.

### C5: deterministic facts for assessment

**Change.** Attach graph facts to a candidate before the request: the symbol is defined,
the callers, an earlier check of the value. Reject a candidate only when a resolved fact
contradicts it.

**Basis.** In one study of static-analysis alarms, a prompt with path facts removed 94% to
98% of the false positives, against 26% to 52% for a plain prompt. Recall was 0.79 to 0.88
([12-graph-references.md](12-graph-references.md)). That domain is not the same as
findings from a model.

**What the graph needs.** Call edges and data flow. The graph has only a count of calls
for each file ([10-code-graph.md](10-code-graph.md)). This is the largest extraction work
in this file. Call graphs are incomplete: one Python tool has a recall of 69.9%.

## Objective 3: reliability

### R1: unknown consumption stops only its own request

**This proposal touches a project invariant and needs an explicit decision.**

**Problem.** One timeout or one 5xx response fails all later requests of the stage
([4-transport.md](4-transport.md#unknown-consumption-stops-the-stage)). In the cancelled
run, this stopped the second pass after 10 of about 27 batches.

**Change.** When the stage has no token budget, `Session._dispatch`
(`workflow.py:175-178`) lets other requests continue. The request with unknown
consumption stays unknown, keeps its reservation and is never replayed. With a token
budget, the current behavior stays.

**Reason.** The block protects a token budget that can no longer be calculated. Without a
budget, there is nothing to protect.

**Tests.** `tests/review/test_command.py:480` and `tests/test_admission.py` (reported).
New: with no budget, a timeout fails one batch and the stage continues. With a budget,
the stage stops as today.

**Verification.** A review with one timeout reports that request as an explicit error
with unknown consumption, marks the review partial, and completes the other requests.

### R2: streaming responses with an idle timeout

**Problem.** No streaming exists (`llm_http.py:189`). A stuck request holds its slot for
the full limit, and a slow but active request ends as a timeout.

**Change.** Stream the response and use an idle timeout.

**Constraints.** Never accept partial output. A broken stream stays unknown, keeps its
reservation and is not replayed.

## General: barriers and defaults

### B1: summary at the same time as assessment

**Change.** Start the summary request when assessment starts
(`review/workflows.py:599-613`). The summary reads the report from before assessment
(reported; verify first).

**Constraints.** `stage_errors` order, partial status, and the shared budget and deadline.

### B2: candidates flow into assessment during discovery

**Change.** Start the assessment of a batch when the batch finishes discovery.

**Constraints.** Candidate IDs use the index in the final findings list
(`review/workflows.py:546`). This needs a new candidate ID policy for new runs.

### G1: higher default `concurrency`

**Change.** Raise the default from 2 (`review/settings.py:52`).

**Constraints.** Useful only after A1. Provider rate limits and the 8 shared slots apply.

### G2: separate model for a stage

**Change.** An explicit, saved model for triage or assessment.

**Constraints.** Explicit provider selection: its own credential lookup and no fallback.
`retry_assessment` checks `connection_identity` (`assessments.py:315-318`).

### G3: default time budget for very large reviews

**Problem.** A review of more than 32 batches has no time target ([9-goals.md](9-goals.md)).
Every surveyed tool caps the size or the time and reports lower coverage
([8-latency-references.md](8-latency-references.md)).

**Change.** A default run deadline for very large reviews. The `timeout_seconds` setting
exists and defaults to None (`review/settings.py:16-17`, reported).

**Constraints.** The review must report partial coverage and explicit errors. It must
never report a file as reviewed when it was not.

## Not compatible with the objectives

On 2026-12-13 the user decided that the redesign removes the sequential second pass
([README](README.md#decided-no-sequential-second-pass)). The first two rows below were
written before that decision. Their reasons still state what must be kept: the recall
and precision of the second pass, and the compatibility of `mortis.toml`, saved runs and
`on_outcome`.

| Idea | Reason |
| --- | --- |
| Second pass off by default | It loses the measured results of the pass: recall and precision decrease |
| Delete the second pass | The same loss, and it breaks `mortis.toml` files, the resume of saved runs and the public `on_outcome` argument |
| Provider batch APIs | They decrease cost but increase latency |

The checklists for the first two ideas stay in [2-pipeline.md](2-pipeline.md) as a
reference of the code that the second pass touches.

## Not supported by the evidence

| Idea | Reason |
| --- | --- |
| Deduplicate candidates by symbol | Assessment marks 4% of the candidates as duplicates (231 of 5,649). Only 113 of those overlap another candidate by location ([11-source-requests.md](11-source-requests.md)) |
| The graph as an optional tool of the model | It adds turns and tokens. One test measured 44% more prompt tokens and 51% more time with no significant gain ([12-graph-references.md](12-graph-references.md)) |
| Neighbors at two hops, or whole neighbor files | Lower quality at 4.5 times the tokens in one study. The enrichment of today sends whole neighbor files |
| Batches by dependency cluster | No source measures a gain |

## Measurement

- Baseline: [../second-pass.md](../second-pass.md) and
  [1-cancelled-run.md](1-cancelled-run.md).
- Use the `reviewbench` suite in the companion `mortis-benchmarks` project.
- For each change, record: findings, golden defects found, grounded precision, grounded
  recall, duplicates, known tokens for each stage, and the time for each stage (from M1).
- Run each arm more than once. One run for each arm was a limit of the earlier measurements.
- A live benchmark run needs explicit authorization.

## Settings available today

`--effort medium` halves the source rounds of each discovery batch, from 4 to 2.
`--second-pass=off` removes the second pass, but it loses its results. The serial chain in
assessment stays with both settings.
