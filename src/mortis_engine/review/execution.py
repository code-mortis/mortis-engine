"""Bounded local execution, conservative token admission and validated outcomes."""

import asyncio
import json
import time
from itertools import count

from mortis_engine import gateway
from mortis_engine.assessment_dispatch import dispatch
from mortis_engine.llm_http import InferenceError
from mortis_engine.workflow import Session

from . import engine
from .errors import ReviewStopped
from .planning import fingerprint


def execute(repo, env, plan, prepared, credentials, *, stopped=lambda: False, progress=lambda value: None,
            deadline=None, session=None, authorize=lambda: None, on_outcome=None):
    """Run the prepared batches and return the status, the report and the candidates.

    A host passes its own `session` and saves each unit result when it arrives through
    `on_outcome(unit_key, outcome, discovery_pass)`. With `second_pass="parallel"` the two looks at a unit
    run concurrently: its pass-2 outcome may arrive first and may belong to a unit whose pass 1 later fails.
    Either look covers a unit, as the report does: when pass 1 completed, add the new pass-2 candidates to
    it; when pass 1 failed and pass 2 completed, the pass-2 outcome is the unit's coverage and candidates
    (the failed pass 1 still makes the run partial). In the sequential modes coverage comes from pass 1 only.
    With `test_look` and its policy marker, each batch also gets a test-coverage look, `discovery_pass` 3,
    dispatched with the first looks after the other looks; it never covers a unit, and its candidates join
    only units that another look completed.
    `authorize` runs on a worker thread, possibly for
    several batches at once, before each source read that the model requests; `prepared` already holds
    the sources of the first request. A `ValueError` from it fails that batch as `source_unavailable`;
    raise `Cancelled` to stop the run.
    """
    async def run():
        outcomes, second, tests = {}, {}, {}
        active_batches = {}
        # The pass that progress shows; only the sequential second pass changes it.
        discovery_pass = 1
        options = prepared[0].options if prepared else {}
        budget = options.get("token_budget")
        seconds = options.get("timeout_seconds")
        run_deadline = min(deadline if deadline is not None else float("inf"),
                           time.monotonic() + seconds if seconds else float("inf"))
        active = session or Session(prepared[0].connection if prepared else {}, credentials, progress=progress)
        run_id = active.run_id
        # The same condition under which Session stops a stage after a request with unknown consumption.
        budgeted = budget is not None or getattr(active, "scan_budget", None) is not None
        caller_sites = (plan.affected_callers or {}).get("sites", [])
        omitted_sites = {batch.units[0].key for batch in prepared if batch.affected_omission}

        # Only provider requests obey the deadline. A resumed run still replays and validates its saved results.
        def cancelled():
            return stopped() or time.monotonic() >= run_deadline

        def results(batch):
            return {2: second, engine.TEST_LOOK_PASS: tests}.get(batch.discovery_pass, outcomes)

        def record(batch, values):
            results(batch).update(values)
            if on_outcome:
                for key, value in values.items():
                    on_outcome(key, value, batch.discovery_pass)

        def fail(batch, code):
            done = results(batch)
            record(batch, {unit.key: {"status": "failed", "error": code} for unit in batch.units
                           if done.get(unit.key, {}).get("status") != "completed"})

        def report_progress():
            shown = second if discovery_pass == 2 else outcomes
            progress({"phase": "analysis", **({"discovery_pass": 2} if discovery_pass == 2 else {}), "completed_units": sum(
                value["status"] == "completed" for value in shown.values()),
                "selected_units": len(plan.units),
                "possible_findings": sum(len(value.get("comments", [])) for value in shown.values()
                                         if value["status"] == "completed"),
                "selected_files": len(plan.selected) - len(plan.reused),
                "completed_files": sum(not item.error and bool(item.units) and all(
                    shown.get(unit.key, {}).get("status") == "completed" for unit in item.units)
                    for item in plan.selected),
                "failed_files": sum(bool(item.error) or any(
                    shown.get(unit.key, {}).get("status") == "failed" for unit in item.units)
                    for item in plan.selected) if not plan.limit_reason else 0,
                **({"affected_sites": {"completed": sum(
                    shown.get(site["unit_key"], {}).get("status") == "completed"
                    and site["unit_key"] not in omitted_sites for site in caller_sites),
                    "selected": len(caller_sites)}} if caller_sites else {}),
                "active_requests": active.active_requests,
                "waiting_requests": active.waiting_requests,
                "active_paths": sorted({unit.path for batch in active_batches.values() for unit in batch.units})})

        async def batch_run(batch, client, *, recovered, session_id):
            if plan.limit_reason or batch.error:
                fail(batch, batch.error or "file_limit")
                return
            request = batch.request.model_copy(update={"session_id": session_id})
            sources, supporting, notices = list(batch.sources), [], []
            rounds, repairs = 0, 0
            limit = engine.ROUNDS[batch.options["effort"]] if batch.source_rounds is None else batch.source_rounds
            final_repair = batch.options.get("_final_repair_policy", engine.FINAL_REPAIR_POLICY) is not None
            candidate_draft = None
            candidate_diagnostics = None
            while True:
                try:
                    until = min(run_deadline, time.monotonic() + batch.connection.get("options", {}).get("timeout_sec", 120))
                    response = await active.analysis(f"{batch.key}:round:{rounds}", request, client=client,
                        timeout_at=until, token_budget=budget, stopped=cancelled)
                except InferenceError as exc:
                    # The supplementary test look is not split; its batch fails as output_limit.
                    if (exc.code == "output_limit" and exc.usage.total_tokens is not None
                            and not exc.consumption_unknown and not recovered
                            and batch.discovery_pass != engine.TEST_LOOK_PASS):
                        return engine._recovery_batches(batch, request, sources, batch.key)
                    if (exc.code == "malformed_response" and exc.usage.total_tokens is not None
                            and not exc.consumption_unknown and not recovered and repairs < 1
                            and (rounds < limit or final_repair) and not stopped()):
                        # An unparsable result gets the single repair a schema-invalid result gets;
                        # the raw response is never replayed or stored.
                        rounds += 1
                        repairs += 1
                        request = engine._next_request(batch, supporting, notices,
                            remaining_source_rounds=max(0, limit - rounds),
                            allow_source_reads=rounds < limit, repair=True,
                            validation=engine.MALFORMED_FEEDBACK, candidate_draft=candidate_draft)
                        request = request.model_copy(update={"session_id": session_id})
                        continue
                    code = ("cancelled" if stopped() else "deadline") if cancelled() else exc.code
                    fail(batch, code)
                    return
                except ReviewStopped:
                    raise
                except ValueError as exc:
                    # workflow.Session reports a changed saved task with a plain ValueError and no subclass.
                    fail(batch, "saved_input_mismatch" if str(exc) == "The saved task has different immutable inputs."
                         else "required_context_limit")
                    return
                completed = None
                try:
                    if response.tool_calls:
                        if recovered or rounds >= limit:
                            fail(batch, "source_round_limit")
                            return
                        result, additional = await asyncio.to_thread(engine.read_sources, response.tool_calls,
                            repo=repo, env=env, plan=plan, options=batch.options, credentials=credentials,
                            authorize=authorize, stopped=stopped, source_tool_policy=batch.source_tool_policy)
                        rounds += 1
                        supporting.extend(additional)
                        sources.extend(additional)
                        notices.extend(result["selections"])
                        feedback = None
                    else:
                        result = engine.validate_result(response.output, batch, sources, credentials, stopped)
                        completed = engine._completed_outcomes(result, batch)
                except ReviewStopped:
                    raise
                except ValueError as exc:
                    # Source reads may use every round; the final result keeps its single repair.
                    at_limit = rounds >= limit and not (final_repair and not response.tool_calls)
                    if recovered or (not response.tool_calls and repairs >= 1) or at_limit:
                        if (batch.options.get("_validation_recovery_policy", engine.VALIDATION_RECOVERY_POLICY)
                                and not recovered and not response.tool_calls and len(batch.units) > 1
                                and response.usage.total_tokens is not None and not stopped()):
                            # One unit's invalid result must not fail its batch neighbours: each unit gets
                            # one narrowed request under a new task key; the invalid draft is not carried over.
                            plain = engine._next_request(batch, supporting, notices, remaining_source_rounds=0,
                                allow_source_reads=False, repair=False, validation=None,
                                candidate_draft=None) if supporting else batch.request
                            return engine._recovery_batches(batch, plain.model_copy(update={"session_id": session_id}),
                                sources, batch.key, cause="did not pass validation", widen_output=False)
                        fail(batch, "invalid_result")
                        return
                    feedback = engine._validation_feedback(exc)
                    rounds += 1
                    if not response.tool_calls:
                        repairs += 1
                if completed is not None:
                    # Outside the try: an error of the host's `on_outcome` is not an invalid result.
                    record(batch, completed)
                    if recovered:
                        report_progress()
                    return
                if response.usage.total_tokens is None:
                    fail(batch, "usage_unknown")
                    return
                if feedback is not None and not response.tool_calls:
                    candidate_diagnostics = feedback
                    try:
                        candidate_draft = engine.context.sanitize(response.output, credentials, stopped)
                    except ReviewStopped:
                        raise
                    except ValueError:
                        fail(batch, "repair_context_unavailable")
                        return
                    encoded = json.dumps(candidate_draft, ensure_ascii=False, allow_nan=False).encode()
                    if len(encoded) > engine.MAX_REPAIR_DRAFT_BYTES:
                        fail(batch, "repair_context_limit")
                        return
                request = engine._next_request(batch, supporting, notices,
                    remaining_source_rounds=max(0, limit - rounds),
                    allow_source_reads=rounds < limit,
                    repair=feedback is not None, validation=feedback or candidate_diagnostics, candidate_draft=candidate_draft)
                request = request.model_copy(update={"session_id": session_id})

        async def run_batches(batches, client):
            positions = count()
            pending = [(next(positions), batch, None) for batch in batches]

            def track(row, running):
                batch = row[1]
                if running:
                    active_batches[batch.key] = batch
                else:
                    active_batches.pop(batch.key, None)
                report_progress()

            async def process(row):
                _, batch, parent_session = row
                session_id = parent_session or fingerprint([run_id, batch.key])
                try:
                    if stopped():
                        fail(batch, "cancelled")
                    else:
                        if not batch.error and not plan.limit_reason:
                            track(row, True)
                        children = await batch_run(batch, client, recovered=parent_session is not None,
                                                   session_id=session_id)
                        if children:
                            return [(next(positions), child, session_id) for child in children]
                except ReviewStopped:
                    fail(batch, "cancelled" if stopped() else "deadline")
                except TimeoutError:
                    fail(batch, "deadline")
                except (ValueError, OSError):
                    fail(batch, "source_unavailable")
                finally:
                    track(row, False)

            def first_pass_first(waiting, running, _blocked, available, _rank):
                # Primary coverage claims slots, budget and time first: a first-pass batch parked for budget
                # settlement or a retry delay keeps later looks queued. The sort keeps queue order in a pass,
                # so test looks (pass 3) take slots after first and second looks.
                parked = any(row[1].discovery_pass == 1 and row[1].key not in active_batches for row in running)
                # Under a token budget an uncertain test look would stop later requests of the stage, so test
                # looks wait until every first-look batch, recovery children included, has settled.
                first_open = budgeted and any(row[1].discovery_pass == 1 for row in [*waiting, *running])
                rows = sorted(waiting, key=lambda row: row[1].discovery_pass)
                return [row for row in rows if row[1].discovery_pass == 1 or not parked
                        and not (first_open and row[1].discovery_pass == engine.TEST_LOOK_PASS)][:available]

            await dispatch(pending, options.get("concurrency", 2), first_pass_first, process,
                           lambda children: children, continuous=True, on_slot=track)

        def merge(unit, outcome):
            """Add a look's candidates that are not exact repeats to a covered unit; return how many."""
            def identity(comment):
                return fingerprint({key: comment.get(key) for key in (
                    "path", "source_sha", "start_line", "end_line", "content", "trigger", "consequence")})

            existing = outcomes[unit.key]["comments"]
            seen = {identity(comment) for comment in existing}
            added = 0
            for comment in outcome.get("comments", []):
                candidate = identity(comment)
                if candidate not in seen:
                    existing.append(comment)
                    seen.add(candidate)
                    added += 1
            return added

        mode = options.get("second_pass")
        second_batches = None
        # A batch without a changed unit, or a full-tree review, has no test look.
        # The marker is checked even with the look off, so an unknown one fails closed.
        test_batches = ([look for batch in prepared if not batch.error and (look := engine.test_look(batch))]
                        if engine.test_look_policy(options) and options.get("test_look") and not plan.limit_reason
                        else None)
        async with gateway.http_client() as client:
            if mode == "parallel" and not plan.limit_reason:
                # One continuous dispatch without a barrier: second looks take the slots first looks leave free.
                second_batches = [engine.second_look(batch) for batch in prepared if not batch.error]
                await run_batches([*prepared, *second_batches, *(test_batches or [])], client)
            else:
                await run_batches([*prepared, *(test_batches or [])], client)
                if mode and not plan.limit_reason:
                    second_batches = engine.second_pass_batches(prepared, outcomes, mode)
                    discovery_pass = 2
                    await run_batches(second_batches, client)
        second_pass = None
        if second_batches is not None:
            # Coverage comes from the first look; a second look adds candidates only to its covered units.
            # In parallel mode either look covers a unit: a completed second look stands in for a failed first.
            units = [unit for batch in second_batches for unit in batch.units
                     if outcomes.get(unit.key, {}).get("status") == "completed"
                     or mode == "parallel" and second.get(unit.key, {}).get("status") == "completed"]
            second_pass = {"status": "completed" if units else "skipped", "units": [], "added_candidates": 0,
                           **({"selection": mode} if isinstance(mode, str) else {})}
            for unit in units:
                outcome = second.get(unit.key, {"status": "failed", "error": "incomplete_analysis"})
                if outcomes.get(unit.key, {}).get("status") != "completed":
                    second_pass["units"].append({"key": unit.key, "path": unit.path, "status": "completed",
                        "first_look_error": outcomes.get(unit.key, {}).get("error", "incomplete_analysis")})
                    second_pass["status"] = "partial"
                    # The adopted candidates all come from the second look.
                    second_pass["added_candidates"] += len(outcome.get("comments", []))
                    outcomes[unit.key] = outcome
                    continue
                second_pass["units"].append({"key": unit.key, "path": unit.path,
                    **{key: value for key, value in outcome.items() if key != "comments"}})
                if outcome["status"] != "completed":
                    second_pass["status"] = "partial"
                    continue
                second_pass["added_candidates"] += merge(unit, outcome)
        test_look = None
        if test_batches is not None:
            # After the second pass: a unit that either look covers is completed in `outcomes`.
            units = [unit for batch in test_batches for unit in batch.units
                     if outcomes.get(unit.key, {}).get("status") == "completed"]
            test_look = {"status": "completed" if units else "skipped", "units": [], "added_candidates": 0}
            for unit in units:
                outcome = tests.get(unit.key, {"status": "failed", "error": "incomplete_analysis"})
                test_look["units"].append({"key": unit.key, "path": unit.path,
                    **{key: value for key, value in outcome.items() if key != "comments"}})
                if outcome["status"] != "completed":
                    test_look["status"] = "partial"
                    continue
                test_look["added_candidates"] += merge(unit, outcome)
        usage = active.usage("analysis")
        status, report, comments = engine._report(plan, prepared, outcomes, tokens=usage["total_tokens"])
        if second_pass is not None:
            report["second_pass"] = second_pass
            # A failed look keeps the run partial, also when the other look covers its unit.
            failed = [unit for unit in second_pass["units"] if unit["status"] != "completed" or "first_look_error" in unit]
            for unit in failed:
                look, error = (("first_look_", unit["first_look_error"]) if "first_look_error" in unit
                               else ("second_pass_", unit["error"]))
                report["errors"].append({"path": unit["path"], "message": look + error})
                report["summary"]["budget_exceeded"] |= error == "budget"
            if failed and status == "completed":
                status = report["manifest"]["terminal_state"] = "partial"
        if test_look is not None:
            report["test_look"] = test_look
            failed = [unit for unit in test_look["units"] if unit["status"] != "completed"]
            for unit in failed:
                report["errors"].append({"path": unit["path"], "message": "test_look_" + unit["error"]})
                report["summary"]["budget_exceeded"] |= unit["error"] == "budget"
            if failed and status == "completed":
                status = report["manifest"]["terminal_state"] = "partial"
        report["usage"] = usage["requests"]
        report["summary"]["reserved_tokens"] = usage["reserved_tokens"]
        return status, report, comments

    return asyncio.run(run())
