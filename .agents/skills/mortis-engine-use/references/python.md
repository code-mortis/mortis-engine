# Python integration

Use this when implementing a Python caller, rather than shelling out to the CLI.
Public results retain the same versioned dictionaries as CLI JSON. Avoid private
planning, transport and history APIs. Read the owning signatures in the installed
version before adding arguments.

## Preview without a connection

```python
from mortis_engine.review import preview_local

plan = preview_local("/path/to/repo", mode="commits", base="main", head="HEAD")
assert plan["schema_version"] == "mortis.review-preview/v1"
```

Modes are `worktree` (default), `staged`, `commits` and `all`. Optional preview
arguments include `effort`, `overrides` and `prompt_token_ceiling`. Preview does
not read profiles, credentials or saved history and does not invoke inference.
It shows the full scope and rejects `incremental` and `skip_unchanged` overrides.
Inspect `errors` for files the snapshot could not read. Their `selected_files`
entries can retain Git change status and the original rename path when available.
When eligible deletions or renames trigger caller discovery, inspect
`plan.get("affected_callers")` for planned caller ranges and discovery limits.

## Review with the selected saved profile

```python
from mortis_engine import config
from mortis_engine.review import review_local

name = "work"  # The profile selected for this task.
saved = config.profile(name)
connection = config.connection(name, saved)

result = review_local(
    "/path/to/repo",
    mode="commits",
    base="main",
    head="HEAD",
    connection=connection,
    get_credentials=lambda: config.credentials(saved),
    profile=name,
)
```

Keep credential resolution lazy through `get_credentials`; never print or
serialize its return value. Supplying `profile` records the selected profile
for later CLI recovery. `review_local` also accepts `effort`, `graph`, `resume`,
`progress`, `concurrency`, `overrides` and `on_plan`. Override keys use underscores,
for example `{"max_files": 100, "token_budget": 50000}`. Resume uses saved scope
and settings; do not combine it with new overrides or concurrency.

`review_commits(repository, *, base, head="HEAD", connection, get_credentials, ...)`
is the narrower comparison entry point. Use `review_local` when the caller needs
a saved profile name, other modes or resume. Both accept
`overrides={"incremental": True, "skip_unchanged": True}` for commit comparisons.
Use `False` to override a committed setting. Reports can include `comparison`
with the strategy and prior run ID, alongside `coverage["reused"]` for earlier
coverage. Unchanged comparisons return `status="skipped"` with zero model
requests. Resume preserves the original selection.

When present, `result["affected_callers"]` records the outcome of each caller
range separately from file coverage. Check it alongside the report status.
Caller discovery or analysis can be partial while the report retains validated
findings. A compatible unchanged-tree skip can reuse complete caller coverage.

For graph-enabled reviews, `result.get("code_graph", {}).get("discovery_omissions", [])`
lists the `path`, `reason` and `unit_keys` for optional context omitted during
discovery. Read `coverage` for the outcome of the assigned source review.

For diff questions or a branch description, use the
[CLI commands](../SKILL.md#ask-about-or-describe-a-branch-comparison).

## Other public workflows

`mortis_engine.operations.run` accepts `kind="scan"`, `"verify"`, `"summary"` or
`"background"`, plus the same selected `connection`, lazy `get_credentials` and
`profile`. `ref` defaults to `"HEAD"`. Verification and summary take
`finding_run=REVIEW_RUN_ID`; scans accept `rotations`, `discarded` and `concurrency`. These
are synchronous entry points; do not call them directly inside an already
running asyncio loop. Verification checks the original and current paths for
saved findings. Standalone verification uses the review concurrency configured
at the target revision and returns verdicts in report order.

```python
from mortis_engine import operations

result = operations.run(
    "/path/to/repo",
    kind="verify",
    finding_run="REVIEW_RUN_ID",
    ref="HEAD",
    connection=connection,
    get_credentials=lambda: config.credentials(saved),
    profile=name,
)
```

For `kind="scan"`, read `result["problems"]` for missing dependency inventory or
supporting source. `result["problem_details"]` gives the `code` of each entry, and
`result["invalid_history"]` lists earlier findings that the scan set aside; pass
their IDs as `discarded=[...]` only after the user checks them. `result["coverage"]["completed_files"]` counts completed semantic
file analyses. A partial `mortis.security/v1` result has `grade=None` and can still
contain findings. Resuming with `resume=RUN_ID` uses the scan's saved history and
analysis policy.

Additional exports in `mortis_engine.operations`:

| Function | Required keyword arguments |
| --- | --- |
| `list_assessments(repository, ...)` | `run_id` |
| `retry_assessment(repository, ...)` | `run_id`, `candidate_id`, `connection`, `get_credentials`; or `resume` with connection/credentials |
| `list_findings(repository, ...)` | `run_id`; optional `include_history=True` |
| `triage(repository, ...)` | `run_id`, `finding_id`, `state`, `version`, `reason` |

Retries use saved evidence allowed by the current file policy, preserve the
original report and can be blocked by unknown usage or stale history. A resumed
review uses the original run's line numbering. Each candidate in a new review
has its own assessment attempt, including candidates with identical content.
Resuming an interrupted retry can reuse its saved response. Triage
requires the user's decision and current version, just as with the CLI. Inspect
`status`, coverage, stage failures and usage in returned dictionaries.

## Assessment contract for hosts with their own jobs

A host that runs its own jobs, budgets and storage can import
`mortis_engine.review.assessment_policy` instead of copying Engine prompts. It has no I/O.

```python
from mortis_engine.review import assessment_policy as ap

version = ap.ASSESSMENT_POLICY  # Save it with the run; pass the saved value on resume.
text = ap.instructions(options, context, snapshot, version=version)
# After a validated response, ask once more with text + suffix when a suffix is returned.
suffix = ap.refutation(options, result, version=version)
rule = ap.review_rule(path, prompt_version="mortis-pr-prompt/v3")
```

`ap.check` rejects an unknown saved policy. `mortis-assessment/v1` keeps the
evidence bar from before Engine 0.1.12 and never refutes. The module also exports
`output_schema`, `validate_response`, `validate_result`, `exact_repeat` and
`status_on_recurrence` (a resolved finding that a later review confirms reopens;
other statuses carry over).

A host that plans its own runs takes the policy markers of a new run from
`mortis_engine.review.run_policy.new_run(review_sensitivity=..., second_pass=..., compares=..., context_package=...)`,
the same function `mortis review` uses. Save the returned options with the run and
pass them back on resume; a saved run keeps its own policies after an upgrade. The markers
include `_assessment_order_policy`, `_finding_merge_policy` and `_context_package_policy`; a host
that drops the first two resumes with the earlier assessment order and no duplicate merge. Pass
the repository's configured `context_package`: None turns the package on even when `mortis.toml`
sets it to false. With `second_pass = "parallel"`,
`execution.execute` can deliver pass 2 before pass 1 for a unit, and pass 2 covers the unit
when pass 1 fails.
`mortis_engine.security.check_new_secret(value, name)` applies the 8-character
minimum to a credential before the host saves it.

A review report has `open_findings` (`{"id", "severity"}`, current and earlier),
`earlier_open_findings` (saved findings with `source_sha`), `fully_covered` and
`verified_fixes` (`{"id", "source_sha"}`); publish these instead of deriving them.
A host without history between jobs carries a finalized review with
`History(repo).export_review(run_id)` and, in the next job,
`History(repo).import_review(record, base=BASE, head=HEAD)`. The record keeps the
triage decisions of the review scope.

## Workflows on a host session

A host with its own jobs and storage runs the Engine workflows with a session that
dispatches each request on those jobs.

```python
from mortis_engine.review import workflows
from mortis_engine.review.errors import Cancelled
from mortis_engine.workflow import Session

class HostSession(Session):
    async def send(self, stage, key, request, *, client, timeout_at, token_budget, stopped, accept):
        response = await run_durable_task(stage, key, request)  # the host's own dispatch
        return accept(response)

def stopped():
    if job_was_cancelled():
        raise Cancelled("cancelled")  # reaches the caller; never a failed unit
    return False

result = await workflows.verify_finding(repo, env, finding, original_sha, head_sha, options,
                                        HostSession(connection, credentials), stopped=stopped)
```

`workflows.assess_candidate`, `generate_summary`, `generate_background`,
`security_scans.service.scan` and `review.execution.execute` take the same session and
`stopped`. For an independent run, call
`workflows.merge_findings(candidates, options, session, previous=...)` once after all
candidates are assessed: it assigns `finding_id`, joins exact repeats and merges near
duplicates when the options have `_finding_merge_policy`. `scan(on_unit=...)` and `execute(on_outcome=...)` report each result when it
arrives. `scanner.use_identity_key(key)` and the `scanner.trivy` keywords select the
identity secret and the Trivy installation of the host.
