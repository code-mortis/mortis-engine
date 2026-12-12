# Assessment

Assessment gives each discovery candidate a verdict. It is the largest cost of a large
review. Paths are relative to `src/mortis_engine/`.

Evidence status: **Checked** for `review/workflows.py:99-167,425-457,536-599`,
`review/assessment.py:167-237`, `review/settings.py:52`, `workflow.py:48-61,255-265` and
`llm_http.py:291-301`. All other references are **Reported**.

## Terms

- **Assessment** runs automatically in `mortis review`, in `postprocess`
  (`review/workflows.py:491`). It starts after all discovery ends.
- **Verification** checks saved findings against a new head. In a review it runs only
  with `auto_resolve`, which is off by default. It is also the `mortis verify` command.

## One candidate

1. The candidate gets the ID `candidate-<fingerprint>`. The fingerprint includes the index
   in the final findings list (`review/workflows.py:546`).
2. `build_context` (`review/assessment.py:239-326`) collects the context:
   - the finding;
   - the complete current source of the file of the finding;
   - the diff of that file with `--unified=5`;
   - changed paths, excluded paths, attribution, background, rules and language;
   - `history`: related findings;
   - `prior_candidates`: related candidates of this run, each with its full result.
3. The context is pinned with `pin_input` before dispatch (`assessments.py:89-116`).
4. The request has one user message (`workflow.py:255-265`). `evidence_bundle` puts the
   JSON of all keys except sources and diff first, then the diff, then the sources
   (`workflow.py:48-61`).
5. The result is an `AssessmentResult` (`review/workflow_contracts.py:58-70`) with a
   verdict: confirmed, rejected or uncertain.

### Rounds

- The model asks for more source with `required_paths` and `required_base_paths`.
- There are at most 3 rounds. Each round is a new request with the full, larger context
  (`review/workflows.py:144-166`).
- After round 2 with an open request, the verdict becomes uncertain.
- With `low_noise`, each confirmation gets one more refute request
  (`review/workflows.py:147-151`).
- A failed validation gets one repair.
- Typical cost is 1 request. The worst case is 8 requests before transport retries.
- An exact repeat on the same head costs 0 requests (`review/assessment.py:479`).

## Why assessment becomes a serial chain

Three rules combine.

**Rule 1: a finished candidate goes into later contexts.** `accept` appends the candidate,
with its snapshot and its full result, to `previous["prior_candidates"]`
(`review/workflows.py:585`). A confirmed candidate also goes into `previous["findings"]`
(`review/workflows.py:575-578`), which feeds `history`.

**Rule 2: the connection is transitive.** `related_history` gives each item a set of keys:
its path, the paths of its evidence citations, its code anchor and its quoted lines
(`review/assessment.py:190-217`). It then expands the connected set until no new item
joins (`review/assessment.py:226-231`). Two candidates in one file are connected. A
citation to a second file connects all candidates of both files.

**Rule 3: connected candidates run one at a time.** `_independent_batch` merges candidates
that share a key into one group and returns only one head for each group
(`review/workflows.py:433-457`). A group with a request in flight gets no second request.

Results:

- The number of requests in flight is the number of groups, not `concurrency`.
- The context of candidate n in a group holds the results of all n − 1 predecessors.
  Total input grows with the square of the group size.
- Large changes make large groups, because citations connect files.
- The two effects are different. The serial order costs time. The growing context costs
  tokens, but an input of 200k tokens adds only seconds to a request
  ([7-saved-runs.md](7-saved-runs.md),
  [8-latency-references.md](8-latency-references.md)).

Measured in the cancelled run ([1-cancelled-run.md](1-cancelled-run.md)): one group of 94
candidates, a chain 44 deep, and a median input of 199k tokens against 11k.

The purpose of these rules is correct duplicate detection. A later candidate can be
marked `duplicate` only if it sees the earlier candidate. The rules also keep the replay
order stable for saved runs (`replay_order`, `assessment_dispatch.py:28-43`).

The duplicates are few. In 5,649 assessed candidates, assessment marked 4% as duplicates,
and `history` and `prior_candidates` were 73.5% of the round-0 input bytes
([11-source-requests.md](11-source-requests.md)).

## Dispatch

- `dispatch` (`assessment_dispatch.py:46-136`) is a continuous pool of `concurrency` slots.
- `concurrency` defaults to 2, with a maximum of 8 (`review/settings.py:52`).
- A request that waits for budget releases its slot.
- After one assessment request ends with unknown consumption, every later assessment
  request of the run fails with `usage_unknown` (`workflow.py:175-178`).

## What does not exist

- No candidate is dropped before assessment, except the exact repeat.
- No cheap filter runs before the full request.
- No request judges more than one candidate.
- No separate model or effort applies to assessment. The run-wide `effort` applies
  (`review/workflows.py:81`).

## Deterministic checks

- Before the request: path and scope policy, rename exclusion and a 1.5 MB size limit.
- After the request: citation ranges, quote match, finding ID and downgrades of
  unsupported confirmations (`review/assessment.py:402-443`, `review/evidence.py:46-69`).
- Not present: a check before the request that `existing_code` still matches the cited
  lines of the current source.

## Prompt caching

- Anthropic protocol: one cache breakpoint on the system text. The user message gets a
  breakpoint only in a tool loop (`llm_http.py:291-301`). Assessment uses no tools.
- OpenAI protocol: `prompt_cache_key` comes from `session_id`, which is a digest of the
  run, the stage and the key (`workflow.py:261`). Each candidate and each round has a
  different key.
- The user message starts with the data of the candidate. The shared file source is last.
  Thus two candidates of one file share no cacheable prefix.
- Measured: 565 cache-read tokens against 9.10M input tokens in round 0 of the cancelled run.

## Contracts that constrain a change

- The replay record uses the stage and the key, and the request digest must match
  (`workflow.py:123-128`). A different request layout changes every digest.
- Each candidate has one pinned input (`assessments.py:113`).
- `retry_assessment` finds unknown usage by the task key prefix (`assessments.py:131-135`)
  and checks `connection_identity` (`assessments.py:315-318`).
- The retry report is `mortis.assessment/v1` for each candidate (`assessments.py:356`).
- Report rows and `stage_errors` are for each candidate.
- Saved options select the policy version (`saved_assessment_policy`,
  `review/workflows.py:27-33`). New behavior must use a new saved marker, so that saved
  runs keep the current path.
