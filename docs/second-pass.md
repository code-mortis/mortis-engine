# Optional second discovery pass

`mortis review --second-pass` opts into one additional discovery pass. The trusted
committed configuration can also set `[review].second_pass = true`, and Python
callers can supply `overrides={"second_pass": True}`. The default is false. Resume
uses the pinned configuration and saved overrides and rejects new overrides.
Historical plans without this option continue with one discovery pass.

`--second-pass=candidates`, `[review].second_pass = "candidates"` or the same override
value limits the pass to units whose first pass nominated at least one candidate.
Other units keep their first-pass result; those that shared a request with a revisited
unit stay in it as context. The report
then carries `second_pass.selection = "candidates"`, and `second_pass.units` lists
only the revisited units. In the live measurement below, units with a first-pass
candidate produced 10 of the 12 golden defects that only the second pass found, for
57% of its discovery tokens. This selection has no live measurement of its own.

This pass re-examines units whose first discovery completed validation, with the
first candidates supplied as untrusted avoid-repeat context. It has separate task
and provider-session identities and its own bounded evidence/validation rounds.
It is independent of those rounds, assessment evidence expansion and output-limit
recovery. It uses the same analysis token budget, deadline, reservations and
connection capacity as the first pass; it does not allocate another budget.
Unknown consumption blocks additional dispatch and resume never replays that
attempt. Validated cached tasks resume using their original immutable inputs.

Exact repeated allegations are removed before merging new candidates. Semantic
duplicates and all new candidates still follow the ordinary assessment policy.
First-pass findings and coverage survive second-pass failures. Such failures make
the review partial and appear in errors and `second_pass.units`; completed file
coverage still describes validated first-pass analysis. No failed first-pass unit
becomes complete because of the second pass. `second_pass` is absent when disabled, and
`second_pass.selection` is absent unless the selection is `candidates`.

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
regressions live with the suite. The feature remains opt-in.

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
