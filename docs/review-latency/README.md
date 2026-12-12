# Review latency investigation

This folder records why large reviews take hours, the objectives for the fix, and the
proposals. **There is no plan yet.** The files hold findings and proposals only.

- Date of the investigation: 2026-12-12.
- Engine commit: `6986cb4` (release 0.1.21). All `path:line` references use this commit.
- Trigger: saved review run `f259b5df42d046bc88e93b93e7725ad1`, cancelled after about two hours.

## Files

| File | Content |
| --- | --- |
| [1-cancelled-run.md](1-cancelled-run.md) | Where the time and the tokens went in the cancelled run |
| [2-pipeline.md](2-pipeline.md) | Stage order, barriers, discovery cost and the second discovery pass |
| [3-assessment.md](3-assessment.md) | How assessment works and why it becomes a serial chain |
| [4-transport.md](4-transport.md) | Concurrency, timeouts, unknown consumption, prompt caching, benchmark records |
| [5-other-tools.md](5-other-tools.md) | How other review tools and published research structure the same work |
| [6-proposals.md](6-proposals.md) | The proposals, grouped by objective |

## The two problems

A large review has two problems. They are connected, and assessment is the larger one.

| Problem | In the cancelled run | Cause |
| --- | --- | --- |
| **Discovery**, with the second pass | About 37 minutes, 152 requests, 5.4M tokens | The rounds of a batch run in sequence (4 with `effort = high`). The second pass waits for all of the first pass. One timeout stops the stage |
| **Assessment** | 82 minutes or more, not finished, 185 requests, 16.1M tokens (75%) | One request or more for each candidate. Connected candidates run one at a time. Each context grows with each earlier candidate |

The connection: in completed runs, the second pass supplies about half of the candidates
(44% to 54%), and each added candidate makes assessment longer. In the benchmark, the
pass doubles the tokens, and most of the added tokens are assessment.

## Objectives

Agreed on 2026-12-12.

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

**Time target: not decided.** Reference: other tools publish 4 to 20 minutes for a review
with a verification step. A first target of less than 30 minutes for a change of the size
of the cancelled run (66 files, 166 candidates) is proposed, not agreed.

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

## Status

| Item | Status |
| --- | --- |
| Objectives | Agreed on 2026-12-12 |
| Time target | Not decided |
| Proposals in [6-proposals.md](6-proposals.md) | Proposals only. None is decided, and none is implemented |
| Plan | Does not exist yet |

Two earlier ideas do not agree with the objectives, because they lose the results of the
second pass: "second pass off by default" and "delete the second pass". See
[6-proposals.md](6-proposals.md#not-compatible-with-the-objectives).

## How the evidence was collected

- Five investigations ran in parallel: the saved run, the pipeline, assessment,
  transport, and public sources.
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
