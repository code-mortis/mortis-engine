# Mortis Engine

Review local Git changes, verify findings and scan repository security with your saved AI connection. Mortis sends eligible source and diffs to that connection and checks reported evidence against the pinned Git revisions.

## Install

```sh
uv tool install mortis-engine
mortis --version
mortis --help
```

Requires Python 3.13–3.15 and Git. Reviews and scans require macOS or Linux; Windows
is not supported yet. Development defaults to Python 3.15 through
`.python-version`; `uv` can provide the compatible Python interpreter.
Mortis Engine is available on [PyPI](https://pypi.org/project/mortis-engine/).
To upgrade, run `uv tool upgrade mortis-engine`. To install from a local checkout,
use `uv tool install --editable .`.
Trivy is required for security scans and Docker is optional
for code graph context; neither executable is bundled in the Python package.

## Use with coding agents

The portable [Mortis Engine skill](.agents/skills/mortis-engine-use/SKILL.md) teaches coding
agents to preview review scope, run reviews and security scans, inspect saved
results, and handle verification, retries and finding decisions.
Install the CLI above; the skill supplies instructions, not the engine executable.
Reviews and scans also need a [saved AI connection](#connect-with-environment-variables).
Scope previews need no connection or provider calls.

Mortis Engine bundles the skill and its references. Install them for your user
account with the CLI:

```sh
mortis agent install
```

The command installs the skill under `~/.agents/skills/` and registers it in the
detected Claude Code, Cursor, Codex and OpenCode skill directories. These
registrations link to the canonical copy on macOS and Linux and use copies on
Windows. Installation runs locally without a provider connection.
Rerun the command after upgrading to refresh managed installations. Use
`mortis agent install --force` to replace a manually installed copy or link.

### Use the skill

Open a new agent session in the repository you want to analyze and enter one of
these prompts in the agent's chat:

| Agent | Example prompt |
| --- | --- |
| Codex | `$mortis-engine-use Preview my current working-tree review scope without calling a provider.` |
| Claude Code | `/mortis-engine-use Preview my current working-tree review scope without calling a provider.` |

For analysis, ask the agent to review your local changes or scan a committed
revision with Mortis. Name the saved connection if you have several, and request
the findings, coverage and saved run ID. Reviews and scans send eligible source
to that connection and may consume provider tokens.

## Choose what to review

| Command | Source |
| --- | --- |
| `mortis review` | Current working tree against HEAD, including staged, unstaged and eligible untracked files |
| `mortis review --staged` | Git index against HEAD |
| `mortis review --base main --head feat/update-opentui` | Changes from the common ancestor through the named branch tip |
| `mortis review --all` | Every eligible tracked file in the current commit |
| `mortis review --all --head feat/update-opentui` | Every eligible tracked file in that branch's latest local commit |

Use `--effort low`, `--effort medium` or `--effort high` to override the repository setting for one run. Local working-tree and staged reviews use an immutable snapshot and leave your Git index, objects and refs untouched. Working-tree reviews require an initial commit. Ignored untracked files, credentials and excluded files are outside review scope.

Working-tree reviews read files without following symlinks or running Git filters. On a platform without safe no-follow file access, stage the changes you intend to review and use `--staged`. Files over 20 MB or otherwise unreadable are reported as coverage gaps when the snapshot can still be built.

Replacing a tracked file with a directory, or a directory with a file, is supported before staging.
A file marked with `git add -N` is included in a working-tree review. It enters a staged review
when you stage its contents with `git add`.
For paths marked `text=auto`, the snapshot follows Git's line-ending conversion
rules so a CRLF checkout of normalized text produces a clean preview.

Preview the same local planner without an AI connection or saved analysis run:

```sh
mortis review --base main --preview
mortis review --all --preview --format json
```

The preview lists selected and excluded files, exclusion reasons, source/diff bytes,
units and planned batches. `--prompt-token-ceiling` reproduces a connection's input
bound without loading its credentials. `--max-files` and `--effort` apply to a preview;
other run limits, such as `--token-budget` or `--timeout-seconds`, are rejected. Batch counts exclude provider envelopes,
evidence followups and later workflow stages. See [preview details](docs/review-improvements/2-scope-preview.md).
New full-tree reviews send source once; historical resumed plans retain their original
representation and task identities. The [fixed-input measurement](docs/review-improvements/1-full-source.md)
records the byte and batch reduction.

Use `--concurrency 1` through `--concurrency 8` to override the repository setting for a review or security scan. Reviews default to two concurrent AI batches; a batch may contain multiple files. Scans default to four concurrent file analyses. The override applies only to that run and leaves `mortis.toml` unchanged.

Analysis, assessment and fix verification start the next eligible task as soon as a
slot opens. A new review assesses each candidate against the findings and candidates of
earlier reviews only, never against the other candidates or findings of the same review,
so related candidates do not wait for each other. A candidate that repeats a finding of an
earlier review keeps that finding's ID. Within one review, exact repeats become one
finding: confirmed candidates with the same path, line range, text, quoted code, source
revision and suggestion. After assessment, a new review also sends one request for each
cluster of two or more confirmed findings of the review in one file, where each finding is
within 50 lines of another. The request carries only the findings' path, lines, text, trigger,
consequence, severity, category and evidence ranges, no source, and asks which report the same
problem: findings that one code change would fix, also when one describes the cause and another the
consequence or when one is
broader. Findings that need different fixes stay apart, and a group can only join findings of its
cluster. The finding with
the highest severity stays (the first one on a tie), and the candidate rows of the others get
`duplicate_of` with the kept finding's ID. The requests use the assessment stage, budget and concurrency.
If one fails or returns an invalid answer, the review keeps all findings of that cluster,
adds a `stage_errors` entry with the stage `deduplication` and the path, and is partial. Reviews started with an earlier version resume with
their original order, in which related candidates wait for the earlier result to enter
the assessment history; security scans keep that order. Evidence followups for one finding and deterministic scanner checks each run
sequentially. Verification retains report order.

Requests waiting for a temporary token reservation or a retry release their execution
slot, so other eligible work can proceed. When a review batch exceeds the output
limit, its smaller recovery batches share the analysis concurrency limit and budget.

Separate Mortis processes sharing the same local state directory also share a ceiling
of eight active model requests per connection. This applies across repositories and
workflow stages. Profiles using the same destination and credential reference share
capacity even with different names or models. Progress shows waiting requests; waiting
counts toward the configured deadline. This coordinates local clients, not provider
account rate limits or other machines. Different credential references form separate
groups, even when they happen to contain the same API key.

Add `--progress` for a compact live view showing reviewed and failed file counts, active AI requests and elapsed time. Files in active requests appear on separate rows, with up to three names and a count of any others. Mortis sends files in batches; file counts update when a request finishes and its results pass validation. Redirected progress uses plain lines. Every review prints its elapsed time to stderr, including failed or interrupted attempts; resuming measures the current invocation. Progress and timing keep JSON on stdout valid.

The view also shows possible findings as validated analysis results arrive. During assessment it shows assessed/total candidates, unique confirmed findings, rejected and uncertain candidates, failed assessments and duplicate confirmations. Failed assessments count as processed candidates and remain separate from rejected findings. These counts stay visible through summary generation. Scan progress shows Trivy findings separately from AI proposals and confirmations; unobserved findings retained from earlier scans are not counted as current confirmations. Finding text remains in the final report.

### Review callers of deleted or renamed files

Branch, staged and working-tree reviews automatically look for surviving references to eligible
deleted or renamed files. For example, deleting a shell script can bring an unchanged Python
line that invokes it into review. Discovery uses the same file policy as the review,
including custom extensions admitted by `review.rules.include`, and works without Docker.
Shell callers can quote a literal script path or escape spaces in it with a backslash.
For Python modules under `src/`, discovery also recognizes absolute imports such as
`from package.module import helper` when `src/package/module.py` is removed or moved.
It resolves relative Python imports against the calling file's package, including
aliases and parenthesized imports that span several lines. When a function imports a
renamed module locally, other functions can still be flagged for using the old binding.
Calls through an imported symbol alias can receive their own review range, even when the
call is several lines away from the import.
Run `mortis review --preview` to see which caller ranges would be checked.

The `affected_callers` section lists the triggering changes, caller ranges, outcomes and
discovery limits. An unchanged caller contributes only its examined range to coverage.
Path and module references, and symbol names corroborated by a dependency reference, nominate
sites for assessment. The assessor receives the deletion or rename verified against the merge
base and head, then checks whether the change breaks the cited caller. Dynamically constructed
names can escape this search. Discovery examines
at most 512 eligible caller files and 8 MiB of caller source per run. When a bound leaves discovery
incomplete, the CLI returns exit code 2 and the report keeps validated findings.

## Review a branch

From your working branch, run:

```sh
mortis review --base main --head HEAD
```

Mortis uses your only saved profile automatically. With several profiles, select one by name:

```sh
mortis review --base main --head HEAD --connection opencode-go --format json
```

Mortis compares the common ancestor of the two commits with the head commit. Local edits and untracked files are outside this comparison. Branches, tags and commit IDs must be available in the local clone. Use `--repo` to select another repository. GitHub access and a running Code Mortis instance are unnecessary.

### Ask about or describe the changes

```sh
mortis ask --base main --head HEAD --question-file question.txt --format json
mortis ask --base main --head HEAD --question-file question.txt --path app.py --line 4:6 --side right --format json
mortis describe --base main --head HEAD --format json
```

Both commands compare the common ancestor with the head revision, use the base commit's review settings, and send eligible diff context to the selected connection. Use `--connection NAME` when you have several saved connections.

`ask` takes a UTF-8 question file with 1–8,000 characters and returns citations pinned to exact commits. To focus on a location, pass `--path`, `--line START[:END]` and `--side` together. A range can overlap multiple hunks on the `left` (merge base) or `right` (head) side. `describe` drafts a local title, narrative and groups of changes.

JSON uses `mortis.ask/v1` or `mortis.describe/v1`. Both `completed` and `insufficient_context` return exit code 0. Check `status` before reading `result`, and check `limited_context` when present for hunks omitted by the context budget. Use `mortis runs RUN_ID` when the result includes a `run_id`. These commands start a new comparison each time.

### Review subsequent commits

Branch comparisons can reuse coverage from the last compatible review of the same
base and head refs. Use a branch name or its checked-out `HEAD` to keep a stable
history scope as new commits arrive. Both options default to `false`.

```sh
mortis review --base main --incremental --skip-unchanged
```

Set either option as a default in the base branch's `mortis.toml`:

```toml
[review]
incremental = true
skip_unchanged = true
```

`incremental` analyzes files that changed since the last fully covered head. Those
files use their cumulative diff from the current comparison's common ancestor. The
summary still covers the eligible changes in the branch, and previous findings stay
in history. Reused coverage describes prior analysis of unchanged files. A first run,
an incomplete review, a changed Engine version, base or review configuration, or
unavailable ancestry triggers a full comparison. A changed head tree with an
eligible deletion or rename also gets a full comparison so callers are checked again.
Mortis rechecks previously reviewed Python files that import a module-level function
or its module when the function is removed, its required parameters change, or it
gains or loses `*args` or `**kwargs`. Removing or renaming an optional parameter
that callers can pass by name also triggers a recheck, as does displacing it from
its positional slot. Mortis also rechecks callers when a function switches between
`def` and `async def`, retained positional-only parameters change slots, a new slot
takes an argument previously captured by `*args`, or an explicit parameter starts
accepting a keyword previously captured by `**kwargs`. Compatible optional additions and
body-only changes allow coverage reuse.
For functions defined in `__init__.py`, this
includes callers that use `import package.submodule`. Mortis compares the two heads
using pinned source. Unrelated files can still reuse coverage. An ambiguous
import name can cause extra rechecks, and dynamic imports or re-exports can
escape detection. If the bounded source inspection cannot finish, Mortis runs
a full comparison.
If a later commit fully reverts a reviewed file change, Mortis reviews the remaining
branch diff in full whenever it would otherwise reuse coverage. A caller can still
contain a change that depended on the reverted file.
`--graph` and `--second-pass` also use the full comparison. `max_files` applies to
the cumulative scope.

`skip_unchanged` skips model calls when the compatible prior review covered the
same head tree, even with a new commit SHA. The skipped report exits successfully
and links to the prior run. Review flags `--incremental` / `--no-incremental` and
`--skip-unchanged` / `--no-skip-unchanged` override the committed settings. Use both
negative flags to force a full review. The Python API accepts the same booleans in
`overrides`. `--resume` keeps the saved choice. `--preview` shows the full scope
without reading history and rejects the comparison-specific flags.

### Configure a branch review

Create an optional `mortis.toml` on the base branch to configure the review:

```toml
[review]
language = "Spanish"
effort = "medium"
review_sensitivity = "balanced"
max_files = 40
concurrency = 2
timeout_seconds = 300
token_budget = 100000
max_output_tokens = 32768

[[review.rules.rules]]
path = "**/*.py"
rule = "Check that exceptions preserve committed data."
merge_system_rule = true
```

`review_sensitivity` is `low_noise`, `balanced` or `broad`. With `balanced` and `broad`, reviews also report low-severity style, formatting, naming, readability, maintainability, test, documentation and accessibility issues in the changed code; `low_noise` leaves them out. Speculation is excluded at every sensitivity. With `low_noise`, each confirmed candidate gets a second assessment that tries to refute it, and only a finding that survives is reported. This uses more assessment requests, so a tight `assessment_token_budget` may need to be raised. Use `mortis config show --base main` to inspect the effective settings. The base commit controls the rules, file exclusions, background context and optional model override. A profile supplies the endpoint and credentials. Analysis, candidate assessment, fix verification and summaries each use their configured token budget. Use `assessment_token_budget`, `verification_token_budget`, `summary_token_budget` and `summary_timeout_seconds` to configure follow-up stages. `summary_diagram_enabled` enables a structured diagram and `ai_fix_prompts_enabled` includes repair prompts for open findings. For working-tree, staged and full-tree reviews, Mortis reads settings from the selected committed revision.

CLI flags override the committed TOML settings for one run without changing the file:

```sh
mortis review --all --max-output-tokens 0 --token-budget 0 --timeout-seconds 0 --max-files 0
mortis scan --max-output-tokens 32768 --assessment-token-budget 200000
mortis summary --run RUN_ID --max-output-tokens 32768 --summary-token-budget 0
```

Use `0` for unlimited total token budgets, overall timeouts and maximum files. It is normalized to no limit internally. Concurrency still requires 1–8. Provider request timeouts, transport size limits and provider account/model limits still apply.

`max_output_tokens` controls each AI response, including reasoning, across analysis and follow-up stages. An explicit positive value is preserved during recovery. Omitting the setting keeps the 16,384-token default and recovery up to 32,768 tokens.

Set `max_output_tokens = 0` to let the provider determine the output allowance when the total token budget is unlimited. OpenAI Chat Completions, OpenAI Responses and Bedrock Converse use the provider's default. Anthropic Messages fetches the selected model's output capacity from the Models API and uses it for the request. If the endpoint cannot supply that capacity, use an explicit positive limit.

With `max_output_tokens = 0` and a finite token budget, Mortis derives an output cap
from the remaining budget and reserves that budget until the request settles.
Use a positive output limit within the model's capacity to allow multiple requests
to fit in the budget at once.

Review flags also include `--assessment-token-budget`, `--verification-token-budget`, `--summary-token-budget` and `--summary-timeout-seconds`. Scans support the assessment and verification budget flags. Standalone verification uses `--verification-token-budget`; background generation uses `--token-budget`. These commands support `--max-output-tokens` and their corresponding overall timeout flag. `--resume` restores the saved overrides and rejects new limit flags.

Mortis assesses candidates before reporting confirmed findings and generates a summary of the reviewed changes. The JSON report retains rejected and uncertain candidates. With `auto_resolve = true`, later reviews of the same scope check earlier open findings against both revisions. A verified fix can update the current local status. Earlier reports remain available by ID.

Reviews include test files as targets by default, for example `test_*.py`, `*.test.ts`
and files under `__tests__/`. A PR that changes tests therefore uses more tokens.
Fixtures, snapshots, `testdata` and generated files stay excluded. To exclude tests
again, add their globs to `[review].exclusions` on the base branch:

```toml
[review]
exclusions = """
tests/**
**/test_*.py
**/*.test.ts
"""
```

A test that you exclude this way is also not read as supporting evidence. Explicit
exclusions and protected paths still apply. A run started before this default keeps its saved plan on
`--resume`. Tests are never executed:
only their supplied inputs and assertions can support or refute a claim. Assessment
can request bounded merge-base evidence to distinguish an existing defect from one
introduced or activated by the change. Full-tree reviews continue to evaluate defects
present at the selected revision.

For an exact Python line replacement, Mortis checks the proposed source in memory.
If a valid original would become syntactically invalid, the confirmed finding remains
and its suggestion is withheld. Ambiguous replacements and originally invalid source
retain the assessor's decision; this check does not establish runtime correctness.
See [Python suggestion checks](docs/python-suggestions.md) for the exact limits.

Discovery can search a literal symbol in bounded, permitted source at the pinned
revision, including unchanged files. Matches are navigation hints, not proof of a
caller relationship: Mortis requires a separate source read before accepting a
citation. This works without Docker; aliases and dynamic access may be missed.
See [symbol search limits](docs/review-improvements/3-symbol-search.md).

After the first analysis, a second discovery pass searches for additional candidates through the
same analysis budget and normal assessment. A new review uses `--second-pass=parallel` by default,
described below. `--second-pass=candidates` revisits, after the whole first pass, only units whose first
pass nominated a candidate. `--second-pass` (or `--second-pass=all`) revisits
every reviewed unit, and `--second-pass=off` disables the pass. `--second-pass=parallel` gives every
batch without a planning error a second, independent look at the same time as the first, with no wait for the first pass: the
second look gets the same request, under its own task key, and does not see the first look's
candidates. First looks take connection slots and budget before second looks. A unit is covered when
either look completes: if the first look fails and the second completes, the second look's result
gives the coverage and candidates, and the report adds `first_look_error` to the unit in
`second_pass.units` and a `first_look_<error>` entry in `errors`, sets `second_pass.status` to
`partial` and counts the adopted candidates in `added_candidates`. When both complete, candidates are
merged by unit. Any failed look makes the review partial (`second_pass_<error>` for a second look).
The report sets `second_pass.selection` to `"parallel"`. Because the looks do not see each other, the
same defect can come back as two candidates in other words; the duplicate merge after assessment
groups them. `[review].second_pass` accepts
`"candidates"`, `"parallel"`, `true` and `false`. A review with `--incremental` or `--skip-unchanged` runs no second
pass unless you select one, and a selected second pass uses the full comparison. `mortis config show`
prints `"second_pass": null` when the repository does not set it. On the ReviewBench dev set the
parallel look kept the quality of the `candidates` pass, took about a third less time and used about
25% more tokens. Resume retains the saved choice, and a run saved before a second-pass default keeps
no second pass. A failed second pass preserves validated first-pass results and reports incomplete analysis.
See [the measurements](docs/second-pass.md) for limits and live results. The offline replay suite and
recorded results are in the companion `mortis-benchmarks` project.

`--context-package` (or `[review].context_package = true`) adds related files of the reviewed
revision to each discovery request, chosen without the model and without running anything: the
nearest package or build manifest of each changed file (`package.json`, `pyproject.toml`,
`setup.cfg`, `setup.py`, `*.gemspec`, `Gemfile`, `Cargo.toml`, `go.mod`, `pom.xml`, `build.gradle`,
`tsconfig.json`), the files that a changed file imports with a relative Python, JavaScript or
TypeScript import or a Ruby `require_relative`, and test support (`conftest.py` and helper or setup
files for a changed test, the test of a changed source file by name). The files follow the same file
policy and redaction as other context and are limited to 24 KiB for each batch, in that order; a
file that does not fit, or an empty file, is skipped and the next one is tried. The
model can cite them as evidence but cannot report findings in them. Manifests such as `go.mod` and
`setup.cfg` are unsupported source unless the repository rules include them. If a request does not fit the provider
context, the package is dropped before the graph. The report lists each dropped package in
`context_package_omissions` with the reason `provider_context_limit` or `unavailable` (a Git error,
timeout or a tree too large to list). A new review uses the package by default; `--no-context-package` or `[review].context_package = false`
turns it off, and `mortis config show` prints `"context_package": null` when the repository does not
set it. Resume retains the saved choice, and a run saved before this default resumes without the
package. Incremental and unchanged-tree reviews keep it; a branch baseline saved by an earlier
version does not match a review with the package, so the next incremental review runs in full once. The selection rules are versioned
(`context-package/v1`), so a saved run keeps its own. `--preview` rejects both flags.

`--test-look` (or `[review].test_look = true`) gives every batch without a planning error a third,
specialist discovery look that checks only test coverage: new or changed behavior that no test
exercises although the project tests comparable behavior, and changed tests that cannot fail for the
defect they target. It looks only at units that carry a change: affected-caller units of deleted
files and full-tree source units stay as `context_units`, a batch without a changed unit gets no
test look, and an `--all` review gets none. It is the first request under its own task key with
added instructions and one evidence round. It runs in the same dispatch as the first looks; with
`candidates` or `all` it runs before the sequential second pass. Without a token budget, a test look
takes a free slot after waiting first and second looks, so it can run while a first look is still
reading source. With a token budget (`token_budget`), a test look starts only after every first-look
batch, including its split recovery requests, has finished, so it cannot take budget from primary
coverage, and a test look whose token use becomes unknown cannot stop a first look. It reports at most
four findings, and the Engine sets their `category` to `"test-coverage"`; under this policy a finding
of another look with that category becomes `"testing"`, so only test-look candidates carry it. The
look never provides coverage: its candidates join only units that another look completed, and exact
repeats merge. The report's `test_look` object has the shape of `second_pass` (`status`, `units`,
`added_candidates`). Its `status` is `skipped` when no batch has a changed unit or no other look
completed a changed unit. The object is absent when the look is off, the run has no test-look
marker or the review reached a file limit. A failed test look makes the review partial with a
`test_look_<error>` error, as a failed second look does, so the review cannot serve as a comparison
baseline, `fully_covered` is false and `verified_fixes` is empty. A test look that exceeds its output allowance fails instead
of being split. In assessment, a `"test-coverage"` candidate is judged as a coverage claim: correct
behavior of the code under test is not counterevidence, and assessment rejects it when a supplied test
covers the behavior, the behavior is not new or changed, or the project has no tests for comparable
behavior. Its first assessment round also receives the current source and diff of up to four other
files that the candidate's evidence cites at the head revision, usually the tests, in citation order,
with at most 256 KiB of preloaded source in total. Each passes the checks of a `required_paths`
request. A cited file is skipped without feedback, and can still be requested, when its path is
invalid, it is excluded or outside the review scope, it is missing, it would exceed the
100-source-file limit or the remaining preload budget, it is too large for the context, or it is
already supplied. The preloaded files stay in every assessment request of that candidate, so each
request can carry up to four extra files. The look is new and not yet confirmed by the ReviewBench benchmark. A new review uses it by
default, except with `--incremental` or `--skip-unchanged`; `--no-test-look` or
`[review].test_look = false` turns it off, and `mortis config show` prints `"test_look": null` when the
repository does not set it. A default review records its test look as off in the comparison
signature, so a later default incremental review can reuse it. An explicit test look in an
incremental or unchanged-tree review is part of the signature: a baseline without the same explicit
choice is an `incompatible_baseline`, and the review runs in full. The version marker is part of
the signature too, so a branch baseline saved by an earlier version does not match, and the next
incremental review runs in full once. The look and its assessment rule are versioned
(`test-look/v2`): resume retains the saved choice, and a run saved without the version resumes
without the look and without the assessment rule. A run saved under `test-look/v1` resumes with the
same look and rule but without the cited files in the first assessment round. `--preview` rejects both flags.

The report includes commit IDs, findings, evidence, file and unit coverage, errors and token usage. A file counts as fully reviewed in the current run only when all assigned units pass validation. Incremental and unchanged reviews identify reused coverage in `coverage.reused` and link to the prior run in `comparison`. Missing token usage is reported as unknown. JSON on stdout uses `mortis.review/v1`. Progress goes to stderr. Exit status 0 indicates completed analysis, no eligible changes or an unchanged comparison. Exit status 2 indicates partial coverage or a file-limit skip, and 1 indicates failure. Every command also returns exit status 2 for a command usage error, such as an unknown flag, a missing required flag or an invalid flag value; it then prints a usage message on stderr and no JSON on stdout. An unsupported flag combination returns 1 with an error on stderr. Findings are available even in a partial report. The text report's coverage line counts files reviewed in this run and files whose coverage was reused from the prior run.

A review report also states what a host publishes, so the host does not repeat these rules. `open_findings` lists each open finding as `{"id", "severity"}`: the open findings of this run, then the open findings of earlier runs that this run did not report again. `earlier_open_findings` holds the saved finding of each earlier one, with `source_sha`, the commit where it was observed. `fully_covered` is true when every selected file was reviewed or reused, and no file, stage or affected caller review failed. `verified_fixes` lists `{"id", "source_sha"}` for each earlier finding that this run resolved after a completed `fixed` verification at its head. It is empty when coverage was waived or the review is incomplete for another reason than an uncertain verdict. A dismissal recorded after the review does not change these fields; `mortis findings` shows the current decisions. Reports saved before 0.1.21 do not have these fields.

## Save and export reports

Use `--output` once or several times to save a review or security scan. The filename
extension selects Markdown (`.md` or `.markdown`) or structured JSON (`.json`):

```sh
mortis review --all --progress --output review.md --output review.json
mortis scan --ref HEAD --progress --output scan.md --output scan.json
```

The terminal still shows the normal report; `--format json` continues to control stdout.
The report is printed before the files are written. If export fails, stdout keeps the
report, stderr names the saved run and the command returns exit code 1.
Progress and elapsed time stay on stderr. Both files describe the same analysis and
do not require extra AI calls. Partial reports are saved too, with their incomplete
coverage and errors preserved; review and scan exit codes retain their usual meaning.

Markdown includes the summary and any generated groups/diagram, findings and evidence,
supported suggestions or remediation, coverage, errors, model, token usage and duration.
JSON contains the complete versioned result. New review/scan results save
`elapsed_seconds`, measuring the analysis invocation, including preparation and follow-up
stages but excluding export. For resumed runs it measures that invocation. Older saved
reports remain unchanged and show unavailable timing rather than an estimated duration.

Export an existing saved result without a connection or another analysis:

```sh
mortis report --run RUN_ID --output reports/review.md --output reports/review.json
```

Use `--repo` when selecting a different local repository. The export uses the original
saved review or scan report; later retries and triage remain available through
`mortis findings`. Successful export returns exit code 0 even if the saved analysis was
partial; its original status remains in the report.

Output files are private to the current user. Missing parent directories are created
when saving. Existing files, symlinks, duplicate destinations and unsupported extensions
are rejected, so reports cannot overwrite source or prior output. Choose new filenames
when saving another report. Export errors include the saved run ID when available.
If a saved report has an invalid structure, Markdown export fails and the saved
result stays intact.

When saving inside the repository, add the output directory to `.gitignore` if you
want future working-tree reviews to exclude those generated reports.

## Saved results and follow-up commands

```sh
mortis runs
mortis runs RUN_ID
mortis verify --run RUN_ID --ref HEAD
mortis summary --run RUN_ID
mortis background --ref HEAD
```

`mortis runs` lists IDs for the current repository. Replace `RUN_ID` with an ID from that list. Verification checks the earlier finding against current source. Background prints a proposed project description. To use it in reviews, save it under `[review].background` in the trusted configuration.

Run history, task reservations and retained snapshot objects live under `$XDG_STATE_HOME/mortis` (default `~/.local/state/mortis`). These private files can contain reviewed source. Use `mortis review --resume RUN_ID` to continue an interrupted review with its pinned revisions and saved connection. Each workflow accepts `--resume`. Validated task results can be reused. A request interrupted after dispatch retains its reservation with unknown usage.

New reviews use Git's line numbering for evidence, including files with bare carriage
returns or Unicode line separators. Resumed reviews keep the numbering of the saved run.
Resumed reviews and scans keep their saved concurrency override and assessment dispatch
policy. Runs created before continuous assessment resume in batches. Omit
`--concurrency` when using `--resume`. You can enable `--progress` when resuming.

A resumed security scan uses the history and analysis policy saved when it started.
New scans can use findings confirmed by assessment retries that finished before the
scan began. A retry that finishes later is available to a subsequent scan.

### Retry a failed assessment

```sh
mortis assessments --run RUN_ID
mortis assess --run RUN_ID --candidate CANDIDATE_ID --progress
mortis assess --resume RETRY_RUN_ID --progress
```

Reviews and security scans save candidate assessment inputs before dispatch. The listing
shows which failed candidates can be retried and explains blocked retries. A targeted
retry assesses only that candidate using its original source, settings and connection.
It saves a separate `mortis.assessment/v1` result and prints its run ID, verdict and any
confirmed finding. Analysis, Trivy and summary generation are not repeated. Repeating a
successful retry returns the saved result. Each new review candidate has its own
assessment attempt, even when two candidates have identical content. Resuming a
retry reuses a saved provider response when available.

Retries have their own invocation deadline and assessment budget, with usage recorded
separately and cumulatively across the candidate's attempts. Unknown token consumption
blocks a retry and retains its reservation. Within a run, a request with unknown consumption
fails its own batch, candidate or summary, keeps its reservation and is never sent again. It
stops the other requests of its stage only when a token budget applies (the stage budget or a
scan budget), because the remaining budget is then unknown; without a budget, the other
requests continue and the run is partial. Changed connections or missing original
evidence also block dispatch. Older runs without saved assessment inputs remain readable
but cannot be retried through this command. Original reports, coverage and grades stay
available through `mortis runs RUN_ID`.

A change to finding decisions in the scope blocks a retry whose saved history is stale.
If decisions change while a retry runs, its result and usage are saved for inspection,
and the result does not update current findings.

### Record finding decisions

```sh
mortis findings --run RUN_ID
mortis triage --run RUN_ID --finding FINDING_ID --state dismissed --version 0 --reason "Caller already checks this condition"
mortis findings --run RUN_ID --history --format json
```

`mortis findings` shows the current findings for that run's scope, including confirmed
assessment retries and local decisions. Review decisions support `dismissed` and `open`.
Security decisions support `false_positive`, `accepted_risk` and `open`. Reopen a finding
by selecting `open` and supplying the current version printed by `mortis findings`.
Every decision requires a reason. A stale version is rejected so simultaneous commands
cannot overwrite each other's decisions.

Decisions apply to subsequent runs in the same repository and scope. They are saved in
an audit trail alongside the original reports, and require no AI connection. Evidence
outcomes remain visible separately from user decisions. Accepted risks still count toward
security ratings; false positives do not count in future ratings. Triage does not claim
that a fix was verified or a reported secret was rotated. All four follow-up commands
support `--repo` and `--format json`.

## Scan security

```sh
mortis scan --ref HEAD
mortis scan --ref main --format json
mortis scan --concurrency 8 --effort high --progress
```

`--progress` shows the same compact live view as reviews, including snapshot preparation, Trivy checks, active AI file analyses, assessment and verification. File counts include only validated analysis results. Every scan prints elapsed time to stderr, with or without progress, including failed or interrupted attempts. JSON reports remain on stdout.

The scan requires Trivy 0.77.0 on PATH. Trivy refreshes its advisory database, then checks dependencies, configuration and secrets against an isolated local snapshot. Semantic analysis, candidate assessment and verification use the selected AI profile. Repository source is excluded from the Trivy update request. For a supported npm CVE without an established fixed version, verification can look up the CVE ID in GitHub's public advisory database. A partial scan keeps its coverage and findings and reports an unavailable grade.

Each supported manifest needs dependency inventory for its own directory and ecosystem. Python projects can use PEP 751 lockfiles, including named files such as `pylock.ci.toml`. If Trivy omits the package list for an empty npm project, Mortis can verify the matching `package.json` and root-only `package-lock.json` (lockfile version 2 or 3). The report lists manifests with missing coverage in `problems`. If a requested source file remains unavailable, the scan withholds its grade and keeps affected findings open. New scans carry forward observations from completed scans of the same scope, including overlapping runs.

Semantic analysis starts with the assigned file and can request supporting files. If the provider exhausts its output limit and reports its token usage, Mortis can make one shorter recovery request for that task within the same limits. Both requests count toward the budget. If a later source request fails, validated recovery findings still go to assessment and the scan reports incomplete coverage. If Trivy drops a check that earlier analysis used in the same run, the resumed scan reports the discrepancy and withholds its grade.

An optional `[scan]` table in `mortis.toml` accepts `model`, `effort`, `concurrency`, `language`, `exclusions`, `timeout_seconds`, `token_budget`, `max_output_tokens`, `assessment_token_budget` and `verification_token_budget`. The scan output limit inherits `[review].max_output_tokens` unless overridden in `[scan]`. Scan defaults use high effort and four concurrent file requests. `mortis config show` displays effective review and scan settings. After rotating or revoking a reported secret, pass `--acknowledge-rotation FINDING_ID` on the next scan of that scope so Mortis can verify removal. Use the ID printed with the original finding. To stop carrying an earlier finding that the scan set aside in `invalid_history`, pass `--discard-invalid FINDING_ID`. Mortis keeps removing the value of a discarded secret from source.

The scan report keeps `problems` and adds `problem_details`, one `{code, message}` item for each entry, in the same order. An earlier finding that fails its own checks no longer stops the scan: the scan sets it aside in `invalid_history` as `{id, reason, record}` and does not use it. The scan is then partial and `mortis scan` exits with code 2. If Trivy fails, the exit code stays 1. Reports saved before 0.1.20 have neither field.

## Optional code graph

```sh
mortis graph build
mortis review --base main --graph
```

Docker builds a separate parser image with the pinned grammars. After an upgrade
that changes the parser image, rerun `mortis graph build` before using `--graph`.
The current image, `mortis-engine-parser:0.1.5`, uses Python 3.15, Tree-sitter 0.27
and resolves absolute Python imports of unique local modules. During review the
parser receives bounded file contents at one revision. It runs without network or
host mounts. A review can continue using available graph facts and its normal
source evidence when graph coverage is incomplete. Resumed reviews reuse their
saved graph context when available.

When a discovery request would exceed the provider context limit, Mortis can omit
the optional graph context to fit the assigned source. The terminal lists the
affected paths. JSON records each path, reason and review unit keys in
`code_graph.discovery_omissions` when this happens. The graph status describes
extraction, and primary review coverage counts the assigned units as usual.

Set extraction limits in the trusted committed configuration:

```toml
[review.code_graph_limits]
max_files = 1000
max_file_bytes = 1048576
max_source_bytes = 8388608
```

For one run, use `mortis review --graph --graph-max-files 2000` or the corresponding
`--graph-max-file-bytes` and `--graph-max-source-bytes` flags. Individual flags preserve
the other committed limits. `mortis config show` displays effective values. Defaults are
1,000 files, 1 MiB per file and 8 MiB total; maximum values are 5,000 files, 4 MiB per file
and 32 MiB total. All must be positive integers, and the individual file limit must fit
within the total limit. These bounds cannot be made unlimited. Resume restores saved
limits and rejects new overrides. Persistent graph storage and querying belong to the app.

The limits count eligible source files of the whole repository, including test files.
When the repository exceeds a limit, graph context is unavailable for that review and
the review continues without it. Raise the limits, or exclude tests with `exclusions`.

## Connect interactively

```sh
mortis connect
```

In a terminal, `mortis connect` asks for the connection details you leave out. Flags supply those values directly. For scripts, use `--non-interactive` with an environment variable for the key.

For OpenCode Go, run:

```sh
mortis connect opencode-go --model muse-spark-1.3-contributor
```

A new profile named after a provider uses that preset’s protocol and URL. With the model supplied, paste your key at the hidden prompt and press Enter. Mortis tests the connection and saves it to your OS credential vault. An existing profile keeps its own provider settings.

Use `--advanced` to edit protocol, endpoint, options and extra headers interactively. A blank header entry keeps the current headers; `{}` clears them. The same settings can be supplied directly through flags. Use `--api-key-env VARIABLE` to read a key from the environment. Enter `?` at the model prompt to select from the provider catalog. Bedrock also supports AWS credentials.

Model listing is optional and depends on provider support. For providers without discovery, including Bedrock, enter the model ID directly. The connection test makes two small model requests to verify a tool-call round trip and may consume provider tokens. It saves the profile after the test succeeds. Failures identify the selected profile and never switch providers. A failed edit preserves the previous saved connection.

```sh
mortis connect work --test
mortis connect work --list-models
mortis connect --list-providers
mortis config show
mortis config show work
```

Provider options are stored as JSON within the TOML file to preserve provider-specific values such as `null`. Profiles are stored in `~/.config/mortis/config.toml`, or `$XDG_CONFIG_HOME/mortis/config.toml` when set. `mortis config show` displays connection settings and credential references, with vault contents omitted. Running `mortis connect work` edits that profile. Changing provider, endpoint, protocol or authentication destination requires selecting credentials again.

## Connect with environment variables

Set `MORTIS_API_KEY` securely in your shell or secret manager, then run the following. The saved profile refers to that environment variable, so it must also be set for subsequent tests.

```sh
mortis connect work \
  --provider openai \
  --model YOUR_MODEL \
  --api-key-env MORTIS_API_KEY \
  --non-interactive
```

Custom endpoints support an explicit protocol and API URL.

```sh
mortis connect local \
  --provider custom \
  --protocol openai \
  --base-url http://localhost:4000/v1 \
  --model YOUR_MODEL \
  --api-key-env MORTIS_LOCAL_KEY \
  --options '{"timeout_sec":120,"prompt_token_ceiling":58888}' \
  --non-interactive
```

For a private-network endpoint, set `CM_ALLOW_PRIVATE_ENDPOINTS=true`; HTTP is allowed
only when every resolved address is private or loopback. Public endpoints still require
HTTPS. Alternatively, explicitly allow a hostname with `CM_TRUSTED_ENDPOINT_HOSTS=localhost`.
Explicit hostname trust allows that destination through the endpoint checks. Connections
use validated IP addresses while retaining the hostname for TLS verification and HTTP
routing. Use a placeholder key of at least 8 characters for a local provider that does not
require authentication; `mortis connect` rejects shorter keys because redaction would alter
report text that contains them.
Endpoint policy comes from these environment settings and is not loaded from repository files.
Inference reports DNS lookup failures separately from endpoint policy rejections.
A temporary DNS failure can be retried. When the request stops during DNS resolution,
Mortis releases the token reservation because the request has not reached the provider.

Extra header values can also come from environment variables.

```sh
mortis connect work \
  --headers-env '{"X-Custom-Header":"MORTIS_CUSTOM_HEADER"}' \
  --non-interactive
```

Use `--headers-env '{}'` to clear extra headers. A supplied `--options` object replaces the saved provider options. Otherwise edits retain existing options for the same provider. All four API protocols are supported: `openai`, `openai-responses`, `anthropic`, and `anthropic-bedrock`. Provider presets are packaged with the CLI.

| Option | Meaning |
| --- | --- |
| `timeout_sec` | Provider request timeout, 5–900 seconds |
| `prompt_token_ceiling` | Conservative input ceiling per request, 4,096–2,000,000 tokens |
| `prompt_caching` | `false` stops the cache breakpoints in Anthropic and Bedrock requests, for an endpoint or model that rejects them. The default is `true` |
| `retry_codes` | Provider HTTP 4xx codes classified as retryable by the transport |
| `extra_body` | Additional provider request fields, subject to validation of engine-managed inputs, output and authentication |
| `auth_header` | Custom authentication header name |
| `aws_region` | Bedrock region |
| `aws_profile` | AWS credential profile for Bedrock |

Use nested properties for supported `extra_body` settings, such as `{"reasoning":{"effort":"medium"}}` with matching review effort. Whole-value overrides of `reasoning`, `text` or `output_config` and replacement of structured output formats are rejected. A protocol's supported output budget alias must match the effective per-request limit when Mortis supplies one.

Bedrock can use ambient AWS credentials or an API key supplied through the same environment or vault methods. With an API key, a custom `auth_header` cannot be `X-Amz-Date` or `X-Amz-Security-Token`. Choose a model or inference profile that supports the [Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html) and the tool and structured-output features in use. IAM credentials need `bedrock:InvokeModel` permission.

```sh
mortis connect aws \
  --provider bedrock \
  --model YOUR_BEDROCK_MODEL_ID \
  --ambient-auth \
  --options '{"aws_region":"us-east-1","aws_profile":"work"}' \
  --non-interactive
```

## Development

Coding-agent guidance and the project Codex roles are documented in [AGENTS.md](AGENTS.md).

The project-local [benchmark and evaluation skill](.agents/skills/mortis-benchmark/SKILL.md)
covers experiment design, suite layout, and recorded results in the companion
`mortis-benchmarks` repository. Invoke `$mortis-benchmark` in Codex.

The project-local [release preparation skill](.agents/skills/mortis-release/SKILL.md)
synchronizes versions, changelog, repository and site documentation, and maintained
skills before a release. Invoke `$mortis-release` in Codex. In other agents, ask
them to follow the skill instructions from this checkout. Release preparation
validates changes. Maintainers handle publication separately.

The Python package bundles the end-user `mortis-engine-use` skill.

GitHub Actions runs the test suite on Python 3.13, 3.14 and 3.15 for pushes to `main`
(including merges), pull requests targeting `main` and manual dispatches.
Each Python version tests native graph extraction with the parser's pinned dependencies.
Python 3.15 also checks Ruff, builds and checks the wheel/source distribution and
smoke-tests isolated installations. Provider, Trivy
and Docker boundaries use mocks in this suite; CI does not make live analysis requests.

```sh
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked ruff check .
uv build
uv run --locked python scripts/check_dist.py
```

The `mortis_engine.cli` package contains terminal commands. Python callers can import `review_local` or `review_commits` from `mortis_engine.review` and use `mortis_engine.operations.run` for verification, summaries, background and scans. These entry points return the same versioned dictionaries as the CLI JSON output.

`mortis_engine.operations` also exports `list_assessments`, `retry_assessment`,
`list_findings` and `triage` for the corresponding local follow-up commands.

Hosts that run their own review jobs, such as the Code Mortis app, can use
`mortis_engine.review.assessment_policy` for the assessment instructions, the `low_noise`
refutation check, the response checks and the built-in review rule. It has no I/O.
`mortis-assessment/v2` is the current policy. `mortis-assessment/v1` keeps the evidence bar
from before 0.1.12 for runs saved with it. Record the policy with each run and pass it back
when the run resumes. `status_on_recurrence` gives the status of an earlier finding that a later
review confirms again: a resolved finding reopens, and every other status carries over.

`mortis_engine.review.run_policy.new_run` returns the policy markers and the resolved second
pass and context package of a new run. Pass the run's `review_sensitivity`, its configured
`second_pass` and `context_package` (None for the defaults: `"parallel"` and on) and `compares=True`
for an incremental or unchanged-tree review. Pass the repository's configured `context_package`:
when omitted, None turns the package on even if `mortis.toml` sets it to false. The markers include
`_context_package_policy`; a run
with the package on and no marker resumes with `context-package/v1`, and an unknown value stops the
run. Pass the configured `test_look` too (None for the default: on, off when `compares=True`); the
marker `_test_look_policy` (`test-look/v2`; saved `test-look/v1` runs keep their first assessment
round without cited files) enables both the look and its assessment rule, so a run without it has neither, and an unknown value stops the run, also when `test_look` is off. `mortis review` uses the
same function. A host saves these options with
the run and passes them back when the run resumes, so a new run adopts each new Engine policy
with the upgrade and a saved run keeps its own. `mortis_engine.security.check_new_secret`
applies the minimum length to an API key or extra header value before a profile saves it, including
a value that the profile keeps from before. It accepts an empty value, so reject a missing credential
separately.

A host that keeps no history between jobs, such as a CI workflow, can carry a finalized review
to the next job. `History(repo).export_review(run_id)` returns a JSON-compatible record
(`mortis.review-export/v1`) with the report fields that a later comparison, carried findings and fix
verification read, and the triage decisions of the review's scope. In the next job,
`History(repo).import_review(record, base=BASE, head=HEAD)` saves it as a finalized review of the
commit comparison that `mortis review --base BASE --head HEAD` uses. The next review checks the original
base, policy and ancestry before it reuses coverage. An import into a history that already has the
review or one of its decisions raises `ValueError`. The record holds source excerpts from the report;
protect it as you protect the report.

A host can also run the workflows themselves on its own jobs and storage:

- **Session.** Subclass `mortis_engine.workflow.Session` and override
  `send(stage, key, request, *, client, timeout_at, token_budget, stopped, accept)`, which dispatches one
  prepared request and returns `accept(response)`. The Engine keeps the request text, the schema, the
  validation and the repair attempt. The override replaces the retries, the token-budget reservation and
  the saved attempts of the default `send`, so honor `timeout_at`, `token_budget` and `stopped`.
- **Cancellation.** Pass `stopped` to `workflows.verify`, `postprocess`, `generate_summary`,
  `generate_background`, `scan` and `execution.execute`. Raise `mortis_engine.review.errors.Cancelled`
  from the callback or from the session. It is never recorded as a failed unit.
- **Units.** `workflows.verify_finding(repo, env, finding, original_sha, head_sha, options, session)` and
  `workflows.assess_candidate(repo, env, run, candidate, previous, session)` run one finding or one
  candidate. `execute(on_outcome=...)` calls `on_outcome(unit_key, outcome, discovery_pass)` when a unit
  result arrives. With `second_pass = "parallel"`, a pass-2 result can arrive before the pass-1
  result of the same unit, and its unit can still fail in pass 1. Key saved results by unit and
  pass. A unit is covered when either pass completes; when pass 1 fails and pass 2 completes, the
  pass-2 result is the unit's coverage and candidates. With `test_look`, a test-look result arrives
  with `discovery_pass` 3; it never covers a unit, and the Engine adds its candidates only to a unit
  that pass 1 or 2 completed. `scan(on_unit=...)` calls `on_unit(event)` for each analyzed unit, assessed candidate
  and verification; `event["stage"]` tells them apart. `execute(authorize=...)` runs on a worker thread
  before each source read that the model requests.
- **Host inputs.** `planning.plan_review(rules=..., instructions_for=..., batch_by_file=...)`,
  `generate_summary(previous=..., previous_paths=...)`,
  `generate_background(instructions=..., schema=..., validate=..., evidence=...)` (`evidence` has the
  `paths` and `sources` of `background.collect`; a custom `schema` needs a `validate` that returns its
  fields),
  `scan(advisory_lookup=..., history_for=...)`, `scanner.trivy(binary=..., version=..., cache_dir=...,
  env=..., run=...)` and `scanner.use_identity_key(key)`.
- **Errors.** `workflow.StageResultError` (a result failed validation after the repair attempt),
  `discovery.DiscoveryError` (`status` is `disconnected`, `unsupported` or `unavailable`) and
  `security_scans.service.HistoryError` (`finding_id`) are `ValueError` subclasses.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before contributing and
[SECURITY.md](SECURITY.md) to report a vulnerability privately. Release preparation,
GitHub settings and PyPI setup are documented in [docs/releasing.md](docs/releasing.md).
