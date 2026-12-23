# Second discovery pass

A new review gives every discovery batch a second, independent look at the same time as the
first. This is the `parallel` selection, and it is the default since it replaced the sequential
pass ([measurements](review-latency/22-parallel-discovery.md)).
`mortis review --second-pass=candidates` selects the sequential pass on the units whose first pass
nominated at least one candidate.
`mortis review --second-pass` (or `--second-pass=all`) revisits every reviewed unit, and
`--second-pass=off` disables the pass. The trusted committed configuration can set
`[review].second_pass` to `"candidates"`, `"parallel"` (an independent look at the same time as the
first), `true` (every reviewed unit, as `all`) or `false`
(no pass, as `off`); it has no `"all"` or `"off"` string. Python callers can supply
the same value in `overrides`. A review with `incremental` or `skip_unchanged` runs no
second pass unless one is selected, because a second pass needs the full comparison.
Resume uses the pinned configuration and saved overrides and rejects new overrides.
Plans saved before this default continue with one discovery pass. The default applies to
`mortis review` and the `review_*` Python entry points. Hosts that call `engine.run`
directly with their own options get no second pass unless they set `second_pass`.

The `candidates` selection limits the pass to units whose first pass nominated at least one candidate.
Other units keep their first-pass result; those that shared a request with a revisited
unit stay in it as context. The report
then carries `second_pass.selection = "candidates"`, and `second_pass.units` lists
only the revisited units. The second live measurement below used this selection.

This pass re-examines units whose first discovery completed validation, with the
first candidates supplied as untrusted avoid-repeat context. It has separate task
and provider-session identities and its own bounded evidence/validation rounds.
It is independent of those rounds, assessment evidence expansion and output-limit
recovery. It uses the same analysis token budget, deadline, reservations and
connection capacity as the first pass; it does not allocate another budget.
Unknown consumption blocks additional dispatch of the stage when a token budget applies, and
resume never replays that attempt. Without a budget, only the uncertain request's batch fails. Validated cached tasks resume using their original immutable inputs.

Exact repeated allegations are removed before merging new candidates. All new candidates
follow the ordinary assessment policy; after assessment, a new review merges confirmed findings
that describe the same defect at nearby lines (see the README).
First-pass findings and coverage survive second-pass failures. Such failures make
the review partial and appear in errors and `second_pass.units`. With `candidates` and
`true`, completed file coverage describes validated first-pass analysis, and no failed
first-pass unit becomes complete because of the second pass. `second_pass` is absent when disabled, and
`second_pass.selection` is `candidates` or `parallel`, and absent for `true` (all units).

With `parallel`, every batch without a planning error gets a second, independent look at the same time as the first, so
there is no wait for the whole first pass. The second look does not see the first look's
candidates, so duplicates in other words are more common than with the sequential pass. First
looks take slots and budget first. A unit is covered when either look completes: if the first
look fails and the second completes, the second look gives the coverage and candidates, the unit
in `second_pass.units` has `first_look_error`, `errors` has a `first_look_<error>` entry, and the
review is partial.

## Offline experiment

The `review-improvements` suite in the companion `mortis-benchmarks` project
contains the frozen baseline, corpus, grader and replay instructions.
`harness/fixtures/second-pass.json` supplies additional scripted discovery of c03 and
repeats c01 to exercise duplicate suppression. It retains c05's unknown
consumption. Replay uses a mocked provider and reads source as data.

The scripted experiment is expected to increase discovery recall from 0.5 to 1.0,
confirm c03 only after normal assessment reads its unchanged dependency, and add
no duplicate candidates. These numbers test pipeline wiring, not model quality.
The acceptance command must exit 1: offline artifacts have
`quality_evidence=false`, and consumption remains unknown in c05. Prospective live
acceptance requires additional confirmed true defects and checks precision, coverage,
duplicates, total tokens and measured spend on an independent frozen holdout with
human adjudication. The default token and spend ceilings are each twice the baseline.

The engine regression is `tests/review/test_second_discovery.py`. The replay
regressions live with the suite.

## Live measurement

The `reviewbench` suite in `mortis-benchmarks` measured the released 0.1.14 package
with and without `--second-pass` on the 25-PR ReviewBench test set, with one provider
and model, one engine run per arm and one LLM judge pass. Its results README records
the inputs, per-PR runs and limits.

| Set | Arm | Published findings | Golden defects found | Grounded precision | Grounded recall |
| --- | --- | ---: | ---: | ---: | ---: |
| Dev, 12 PRs | one pass (two runs) | 19 and 26 | 15 and 18 of 126 | 66.7% and 75.0% | 11.9% and 14.3% |
| Dev, 12 PRs | second pass | 40 | 24 of 126 | 72.4% | 19.0% |
| Holdout, 13 PRs | one pass | 163 | 41 of 216 | 81.6% | 19.0% |
| Holdout, 13 PRs | second pass | 154 | 51 of 216 | 86.8% | 23.6% |

On the dev set the second pass used 6.40M tokens against 2.81M and 3.42M for one
pass. Single holdout PRs used up to four times the one-pass tokens. The holdout
total is unknown because provider failures left consumption unknown.

This is supporting evidence, not the prospective acceptance described above. An LLM
judge replaced human adjudication, each arm ran once, the measured cost exceeds the
default ceiling of twice the baseline, and provider failures interrupted the holdout
run. Latency was not measured under controlled conditions.

## Live measurement of the `candidates` selection

On 2026-12-10 the `reviewbench` suite measured `--second-pass=candidates` on the dev set
with a wheel built from Engine commit `11526bf`, two runs, against three one-pass runs of
the wheel from commit `dd26d2d`. All runs used the same provider and model, and the same
model judged them, so these numbers are not comparable with the table above.

| Arm | Published findings | Golden defects found | Grounded precision | Grounded recall | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| one pass (three runs) | 72, 76 and 62 | 32, 30 and 29 of 126 | 78.4%, 68.6% and 73.3% | 25.4%, 23.8% and 23.0% | 6.83M, 6.05M and 5.97M |
| second pass, `candidates` (two runs) | 104 and 99 | 40 and 36 of 126 | 81.0% and 75.6% | 31.7% and 28.6% | 11.93M and 11.95M |

The second discovery pass itself used about 2.0M tokens in the first run. Most of the
added cost is assessment: 164 candidates against about 100, and each candidate is one
assessment request (7.45M of the 11.93M tokens).

Limits: one judge pass for each run, an LLM judge and no human adjudication, and the dev
set only. The one-pass runs used an older commit; the commits between the two change no
prompt. A provider credit failure stopped the first second-pass run, and 3 of its 12 PRs
ran again with a second key. No holdout run exists for this selection.
