# Review latency investigation

This folder records why large reviews take hours, and the evidence for a redesign of the
review pipeline. **Read "Direction" first: the question of this work changed.** There is
no plan and no chosen design yet. The files hold findings, goals, proposals and
candidates only.

- Date of the investigation: 2026-12-12.
- Engine commit: `6986cb4` (release 0.1.21). All `path:line` references use this commit.
- Trigger: saved review run `f259b5df42d046bc88e93b93e7725ad1`, cancelled after about two hours.

## Direction

Decided on 2026-12-12.

**The question changed.** It is no longer "how do we repair discovery and assessment". It
is: **how do we redesign the review pipeline to get better time, recall, precision, token
use and overall quality.**

The design of today is not a constraint. If the best design changes all of the pipeline,
the pipeline changes.

### What this means for the files

- [9-goals.md](9-goals.md) and [6-proposals.md](6-proposals.md) were written to repair
  the pipeline of today. They are **not the guide of the redesign**. Do not use them as
  criteria or as a list of tasks. They stay as reference:
  - the "today" values in the goals are the baseline for a comparison;
  - the constraints in each proposal tell what a change breaks: saved runs, contracts
    and reservations;
  - the low-cost proposals describe candidate design C below.
- The criteria of the redesign are written new, from the five criteria below and from
  the evidence files. No goal exists yet for recall, precision or overall quality.
- The candidates in [13-alternatives.md](13-alternatives.md) are possible parts of a
  design.
- All other files are evidence.
- "The two problems", "Objectives" and "Goals" below were written before this change.
  They describe the pipeline of today.

### Criteria

A design is better when it improves these, measured in the benchmark:

- time;
- recall;
- precision;
- token use;
- overall quality of the review.

### Decided: no sequential second pass

Decided by the user on 2026-12-13. The redesign removes the sequential second discovery
pass: the stage that starts only when all of the first pass has ended. It is about a third
of a review on ReviewBench `dev` (median span 375 to 405 s of about 1,270 s,
[20-measured-baseline.md](20-measured-baseline.md)).

- The second pass is still the only change with a measured recall gain. Its gain comes
  from a second independent look at the same code. A design must keep that gain without
  the wait, for example with independent looks at the same time
  ([21-missed-defects.md](21-missed-defects.md): about a third of the missed defects are
  found in some runs and not in others).
- The quality of the second pass stays the floor of a comparison: a design without it is
  compared against the `dev` runs with it.
- Saved runs and `mortis.toml` files that select a `second_pass` value keep working. The
  decision is about the design of new reviews, not about removing a setting.
- This replaces the earlier rule that "second pass off by default" and "delete the second
  pass" do not agree with the objectives
  ([6-proposals.md](6-proposals.md#not-compatible-with-the-objectives)).

### Open decisions

None of these is decided.

1. **The comparison rule**, for a design that improves one criterion and makes another
   worse. One proposal: recall and precision are a floor, not below the values that the
   second pass gives today ([../second-pass.md](../second-pass.md)); time and token use
   are what a design minimizes; failure isolation is a requirement.
2. **What stays.** One proposal: the redesign covers planning, context, discovery of
   findings, verification of findings and the order of the stages. These parts stay: the
   security model (untrusted source, parser isolation, redaction, endpoint and credential
   policy), run history and resume, token reservations, provider transport, report
   contracts and the benchmarks.
3. **Whether the code graph can be mandatory.** It needs Docker in a review today
   ([10-code-graph.md](10-code-graph.md)).
4. **Whether a new pipeline must read the saved runs of the pipeline of today,** or starts
   with a new contract. The setting `analysis_engine` has one value today, `"mortis"`
   (`src/mortis_engine/review/settings.py:30`). A new pipeline can be a second value.

### Proposed process

Not decided.

1. Set the criteria and the comparison rule.
2. Make measurement possible: the time of each request and the token use of each part of
   a request. Request times: done on 2026-12-13 on a branch
   ([20-measured-baseline.md](20-measured-baseline.md)). The token use of each part of a
   request is still not saved.
3. Measure the baseline of the pipeline of today with that data. Done on ReviewBench `dev`
   on 2026-12-13 ([20-measured-baseline.md](20-measured-baseline.md)).
4. Describe two or three candidate designs on paper: the steps in sequence, the calls and
   the context of each.
5. Build the smallest version of each design that permits a comparison.
6. Compare them in the benchmark, and choose with the data.

Steps 1 to 4 need no provider call. Steps 5 and 6 need explicit authorization.

### Candidate designs named until now

No design is described yet. These three were named before files 13 to 19 existed. A
description of the designs must also use the candidates and combinations in
[13-alternatives.md](13-alternatives.md).

- **A. Slice pipeline.** Deterministic context before the request, one call for each
  group, independent passes in parallel, verification in parallel.
- **B. Agent pipeline.** One agent with tools for each group, and validators in parallel.
- **C. The pipeline of today with the low-cost repairs.** The baseline.

### What the evidence supports until now

These are statements to test, not decisions.

1. Time follows the longest chain of requests in sequence. A design with a small, fixed
   number of steps in sequence keeps its time when the change grows
   ([7-saved-runs.md](7-saved-runs.md), [8-latency-references.md](8-latency-references.md)).
2. Most of the source that the model asks for is already in the request or can be
   predicted ([11-source-requests.md](11-source-requests.md)).
3. A slice anchored to the change is the best measured context for a review. Whole files
   and context that the model did not ask for can lower quality
   ([12-graph-references.md](12-graph-references.md)).
4. Verification of one candidate does not need the results of the other candidates.
   Duplicates are 4% of the candidates ([11-source-requests.md](11-source-requests.md)).
5. The second pass gives the best measured results of this engine. One narrow form of a
   parallel pass ran with no gain: one more discovery request for each batch, with three
   specialist lenses ([14-tested-variants.md](14-tested-variants.md)). Two or more full
   passes at the same time, with a vote or a judge, did not run in any form.
6. The evidence does not decide between prepared context and an agent that explores.
   Several tools moved to an agent loop and report better quality.
7. Measured on 2026-12-13, offline: in 74% of the missed golden defects of four `dev`
   runs, the code was already in the discovery request, and the model usually reported
   another issue nearby. At least 24% needed an unchanged file that no request fetched.
   Assessment rejected a real defect in only about 3% of the golden defects
   ([21-missed-defects.md](21-missed-defects.md)). Recall depends first on what discovery
   reports, then on context, and least on assessment.
8. Measured on 2026-12-13: independent assessment halves the time and the tokens of
   assessment on `dev` with no loss of quality beyond the noise
   ([20-measured-baseline.md](20-measured-baseline.md)).

## Files

| File | Content |
| --- | --- |
| [1-cancelled-run.md](1-cancelled-run.md) | Where the time and the tokens went in the cancelled run |
| [2-pipeline.md](2-pipeline.md) | Stage order, barriers, discovery cost and the second discovery pass |
| [3-assessment.md](3-assessment.md) | How assessment works and why it becomes a serial chain |
| [4-transport.md](4-transport.md) | Concurrency, timeouts, unknown consumption, prompt caching, benchmark records |
| [5-other-tools.md](5-other-tools.md) | How other review tools and published research structure the same work |
| [6-proposals.md](6-proposals.md) | Reference only: the proposals to repair the pipeline of today, grouped by objective |
| [7-saved-runs.md](7-saved-runs.md) | Request time, the model of review time and the ideal time, from saved runs and benchmark results |
| [8-latency-references.md](8-latency-references.md) | Public evidence for realistic goals: latency and size, limits of other tools, request time, tolerated wait |
| [9-goals.md](9-goals.md) | Reference only: the goals for the pipeline of today, with today's values and targets |
| [10-code-graph.md](10-code-graph.md) | What the optional code graph contains, costs and does in a review today |
| [11-source-requests.md](11-source-requests.md) | What the model asks for in its source rounds, and where the tokens go, from 953 runs |
| [12-graph-references.md](12-graph-references.md) | Public evidence on code graphs and program structure with an LLM: tokens, time and quality |
| [13-alternatives.md](13-alternatives.md) | Review approaches that the engine does not use: a map, the evidence for the proposals, new candidates and combinations |
| [14-tested-variants.md](14-tested-variants.md) | The variants that the benchmarks project measured, the noise between runs, and the position against other tools |
| [15-review-products.md](15-review-products.md) | Review products and open reviewers: design, time and price of one review |
| [16-pipeline-research.md](16-pipeline-research.md) | Research on passes, agents, models, verifiers, effort and the pipelines of companies |
| [17-analysis-hybrids.md](17-analysis-hybrids.md) | Analyzer findings as candidates, reduction of the change, depth by risk, the unit of review |
| [18-execution-verification.md](18-execution-verification.md) | Verification by execution, its cost and risk, and the substitutes with no execution |
| [19-cost-latency.md](19-cost-latency.md) | Tokens and cost of one review, prompt cache rules, effort, faster inference |
| [20-measured-baseline.md](20-measured-baseline.md) | Measured: request times of the pipeline of today, and independent assessment against them on ReviewBench `dev` |
| [21-missed-defects.md](21-missed-defects.md) | Offline: why the `dev` runs missed golden defects (discovery request, nomination, assessment) |
| [22-parallel-discovery.md](22-parallel-discovery.md) | Measured: discovery without the sequential second pass (parallel looks, context package, duplicate merge) against the second pass on `dev` |

## The two problems

These are the problems of the pipeline of today. They are evidence for the redesign, not
the limit of the work.

A large review has two problems. They are connected, and assessment is the larger one.

| Problem | In the cancelled run | Today ÷ ideal | Cause |
| --- | --- | --- | --- |
| **Discovery**, with the second pass | About 37 minutes, 152 requests, 5.4M tokens | 1.3 to 1.8 | The rounds of a batch run in sequence (4 with `effort = high`). The second pass waits for all of the first pass. One timeout stops the stage |
| **Assessment** | 82 minutes or more, not finished, 185 requests, 16.1M tokens (75%). 134 to 153 minutes projected | About 5 to 7 | One request or more for each candidate. Connected candidates run one at a time. Each context grows with each earlier candidate |

The two problems are of different kinds. In discovery, the work is long: one long
sequential chain for each batch. It sets the minimum time of a small review. In
assessment, the work waits in a queue. It takes a large review to hours.

The connection: in completed runs, the second pass supplies about half of the candidates
(44% to 54%), and each added candidate makes assessment longer. In the benchmark, the
pass doubles the tokens, and most of the added tokens are assessment.

## Objectives

Agreed on 2026-12-12, before the change of direction. They were written for the repair of
the pipeline of today. "Direction" now sets the aim of the work.

**General objective.** A large review takes minutes, not hours, with the same quality
that the second pass gives today.

**Objective 1: discovery.** Get the results of the second pass in less time.
- Keep the recall and the precision that the pass gives in the measurements
  ([../second-pass.md](../second-pass.md)).
- Remove the waits: the rounds of a batch in sequence, and the pass that waits for all of
  the first pass.

**Objective 2: assessment.** Verify all candidates fast.
- The time grows in proportion to the number of candidates, not faster.
- Assessment uses the full configured `concurrency`.
- The cost of one candidate does not depend on the number of earlier candidates.

**Objective 3: reliability.** One failed request does not stop a full stage.

**Condition for all objectives.** Each improvement can be measured. Today the saved data
has no duration for a request.

## Goals

Reference only. These goals were proposed on 2026-12-12 for the repair of the pipeline of
today, before the change of direction. They are not the criteria of the redesign. Their
"today" values are the baseline. The numbers are provisional until request times are
saved.

The goals are in two groups, one for each problem. The ideal time of a stage is the time
of the same work at the full `concurrency`, with no serial groups and no waits.

**Condition.** M: each request saves its start time and its end time.

**Discovery goals.**

| Goal | Target | Today |
| --- | --- | --- |
| DG1: efficiency | Discovery time is at most 1.25 times its ideal | 1.3 to 1.8 in the cancelled run |
| DG2: the second pass does not wait | The second pass of a batch starts when its first pass ends | It waits for the first pass of all batches |
| DG3: failure isolation | One failed request affects only its own batch | 2 timeouts stopped the stage: 10 of about 27 batches ran |
| DG4 (a): bounded chain | The longest chain of a batch is at most 2 times the average | 4.2 times in the cancelled run |
| DG4 (b): time that the second pass adds | At most about 70% in a review of one batch | About 130% (4.8 against 11.0 minutes) |
| DG5: fewer source rounds | At least 75% of the first-pass batches finish in at most 2 requests | 33%. 36% use 5 requests |

**Assessment goals.**

| Goal | Target | Today |
| --- | --- | --- |
| AG1: efficiency | Assessment time is at most 1.25 times its ideal | About 5 to 7 times in the cancelled run |
| AG2 (a): constant cost | The largest token use of a candidate is at most 3 times the median | 1.5 to 10 times |
| AG2 (b): requests | At most 1.5 requests for each candidate | 1.2 to 1.9 |
| AG3: failure isolation | One failed request affects only its own candidate | One request with unknown consumption fails all later requests |
| AG4: evidence in the first request | At most 20% of the candidates need a second request | 38.5% |

**Goals for the whole review.** RG1: observed time is at most 1.25 times the ideal time.
Today: 1.4 to 3.2 with candidates. RG2: time by amount of work (model A, `effort = high`,
second pass on, `concurrency = 8`):

| Work | Today | Target |
| --- | --- | --- |
| 1 batch (up to about 5 files) | 10 to 11 min | 8 min or less |
| 2 to 8 batches (about 6 to 30 files) | 7 to 27 min | 15 min or less; 20 min or less with more than 15 candidates |
| 9 to 32 batches, few candidates | 7 to 28 min | 20 min or less |
| 9 to 32 batches, more than 100 candidates | 170 to 190 min, projected | 60 min or less |
| More than 32 batches | No data | No time target. Use a time budget and report partial coverage |

See [9-goals.md](9-goals.md).

## Findings

1. Assessment used 75% of the known tokens and at least 82 of about 120 minutes in the
   cancelled run. 45 candidates had not started at the cancel.
2. The cause in assessment is one design decision. Each assessed candidate and its full
   result go into the context of every later connected candidate, and connected
   candidates run one at a time. The connection is transitive through shared paths. In
   the cancelled run, 94 of 121 candidates formed one group, so the last 65 requests ran
   one at a time with `concurrency = 8`. The median input was 199k tokens for candidates
   with more than 50 predecessors and 11k tokens for candidates with none.
3. The second pass gives the best measured results: higher recall and higher precision.
   It also doubles the tokens in the benchmark. In the cancelled run it used only 6% of
   the known tokens, because it stopped early.
4. Three full barriers add time: the second pass waits for all of the first pass,
   assessment waits for all discovery, and the summary waits for all assessment.
5. One request with unknown consumption stops its stage. In the cancelled run, two
   second-pass timeouts stopped the second pass after 10 of about 27 batches.
6. Other tools finish a review with a verification step in 4 to 20 minutes. None of the
   surveyed tools gives a verifier the results of all earlier verifications.
7. Request time follows the output tokens: about 7.7 to 10.5 seconds for each 1,000.
8. The size in files or lines does not predict the review time. The longest sequential
   chain does.
9. Observed time is 1.4 to 3.2 times the ideal time with candidates, and about 1.0 with
   none.
10. A review of one batch takes a median of 4.8 minutes with no second pass and 11.0
    minutes with it.
11. An input of 200k tokens adds only seconds. The growing context costs tokens, and the
    serial order costs time.
12. In discovery, 39.8% of the tool calls read lines that the request already contains.
    Definitions of used symbols are 22.3% of the calls, and imported files are 17.8%.
13. 36% of the first-pass batches use 5 requests. The exploration rounds produce 58% of
    the output of such a chain, and 73% of the discovery input tokens are in round 1 and
    later.
14. In assessment, `history` and `prior_candidates` are 73.5% of the round-0 input bytes.
    Assessment marks only 4% of the candidates as duplicates.
15. The final citations cover a median of 6.4% of the lines that assessment supplies.
    38.5% of the candidates need a second request.
16. The code graph of today only adds whole neighbor files to a request, so it can only
    add tokens. It has symbol ranges, but no call edges. No usable measurement of its
    effect exists.
17. In other tools and in research, a graph as an optional tool of the model adds turns
    and tokens. A graph that assembles a slice before the request saves tokens. A slice
    anchored to the change is the best measured context for a review.

## Status

| Item | Status |
| --- | --- |
| Direction | Decided on 2026-12-12: redesign of the review pipeline |
| Comparison rule, what stays, graph as mandatory, saved runs | Open decisions |
| Design | A replacement of the sequential second pass is measured on `dev` and passes its rule with `dedupe/v2` ([22-parallel-discovery.md](22-parallel-discovery.md)): same quality, about a third less time, about 25% more tokens. Branch `feat/parallel-discovery`, not merged; no holdout run |
| Objectives | Agreed on 2026-12-12, before the change of direction |
| Criteria of the redesign | Not written. No goal exists for recall, precision or overall quality |
| Goals in [9-goals.md](9-goals.md) | Reference only. Written for the pipeline of today. Numbers provisional |
| Proposals in [6-proposals.md](6-proposals.md) | Reference only. Repairs of the pipeline of today. A form of A1 (independent assessment) passed its rule on `dev` and cut the assessment of the cancelled run from a projected 134–153 minutes to 37; merged into the local `main`, not pushed or released, no holdout run ([20-measured-baseline.md](20-measured-baseline.md)). The others are not decided and not implemented |
| Measurement | Request times are saved since `726e949`, merged into the local `main`, not pushed or released. First measured baseline on `dev` ([20-measured-baseline.md](20-measured-baseline.md)) |
| Candidates in [13-alternatives.md](13-alternatives.md) | Candidates only. They are not in the proposals file |
| Plan | Does not exist yet |

Before 2026-12-13, two ideas were listed as not compatible with the objectives because
they lose the results of the second pass: "second pass off by default" and "delete the
second pass". The decision [no sequential second pass](#decided-no-sequential-second-pass)
replaces that rule: the sequential pass goes, and its gain must come from another form of
independent look. See [6-proposals.md](6-proposals.md#not-compatible-with-the-objectives).

## How the evidence was collected

- Five investigations ran in parallel: the saved run, the pipeline, assessment,
  transport, and public sources.
- A second round of four investigations (three on public sources, one read-only on saved
  runs and benchmark results) produced [7-saved-runs.md](7-saved-runs.md) and
  [8-latency-references.md](8-latency-references.md).
- A third round of four investigations studied the code graph: the graph in the source,
  the source requests in 953 saved and benchmark runs (read-only), other tools, and
  published research. It produced [10-code-graph.md](10-code-graph.md),
  [11-source-requests.md](11-source-requests.md) and
  [12-graph-references.md](12-graph-references.md).
- A fourth round of six investigations studied alternative review approaches: the review
  techniques in the source, products, research, program analysis, execution, and cost and
  latency. The coordinator also read the results of the companion `mortis-benchmarks`
  project and fetched 36 public sources a second time. It produced
  [13-alternatives.md](13-alternatives.md) to [19-cost-latency.md](19-cost-latency.md).
- The saved run was read with `mortis runs` and with a read-only SQLite connection.
  No run was resumed, retried or changed. No provider was called.
- No test and no benchmark ran. Every effect in the proposals is an estimate until it is
  measured.

Each file states its evidence status:

- **Checked**: the coordinator read the cited lines at commit `6986cb4`.
- **Reported**: one investigation reported it and the lines were not read a second time.
  Read the code before you rely on a reported item.

The provider profile, the model name and local paths are omitted on purpose. The reviewed
repository is private.
