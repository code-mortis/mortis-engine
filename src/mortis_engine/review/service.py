"""Local review workflow from immutable Git inputs through validated findings and history."""

import asyncio
import json
import time
from contextlib import contextmanager, nullcontext
from dataclasses import fields

from mortis_engine.assessment_dispatch import ASSESSMENT_DISPATCH_POLICY, continuous_assessment
from mortis_engine.code_graph.contracts import CodeGraphLimits
from mortis_engine.findings import effective_report
from mortis_engine.findings import snapshot as triage_snapshot
from mortis_engine.history import History
from mortis_engine.security_scans.payload import excluded_source_paths
from mortis_engine.workflow import Session

from . import (
    assessment,
    comparison,
    context,
    context_package,
    engine,
    file_policy,
    planning,
    policy,
    run_policy,
    settings,
    snapshots,
    source,
    source_lines,
    verification,
    workflows,
)


def scope_ref(repo, env, ref):
    resolved = source.git(repo, env, "rev-parse", "--symbolic-full-name", "--verify", "--end-of-options", ref).strip()
    return resolved or source.resolve_commit(repo, env, ref)


def effective_connection(connection, options):
    return {**connection, "model": options.get("model") or connection["model"],
            "options": {"timeout_sec": 300, **connection.get("options", {})}}


def credentials_for_history(history, get_credentials):
    rules = {rule["identity"]: rule for rule in history.scan_secret_rules()}
    credentials = get_credentials()
    return {**credentials, "redaction_rules": list(rules.values())} if rules else credentials


@contextmanager
def _inputs(history, repository, mode, base, head, resume, overrides):
    if resume is None:
        with snapshots.snapshot(repository, mode=mode, base=base, head=head, object_cache=history.objects,
                                overrides=overrides) as snap:
            yield snap, None
        return
    row = history.row(resume, "review")
    saved = json.loads(row["plan"])
    with source.local_repository(repository, object_cache=history.objects) as (repo, env):
        snap = snapshots.Snapshot(repo=repo, env=env, **saved["snapshot"])
        for sha in (snap.base_sha, snap.head_sha, snap.settings_sha):
            source.resolve_commit(repo, env, sha)
        yield snap, saved



def unit_byte_limit(prompt_token_ceiling=None):
    """Use the same bounded source units for execution and connection-free previews."""
    if prompt_token_ceiling is not None and (
        type(prompt_token_ceiling) is not int or not 4096 <= prompt_token_ceiling <= 2_000_000
    ):
        raise ValueError("prompt_token_ceiling must be a whole number from 4096 to 2000000 tokens.")
    return max(1024, min(49152, (prompt_token_ceiling - 8192) // 2)) if prompt_token_ceiling is not None else 49152


def plan_snapshot(snap, options, stopped=lambda: False, *, prompt_token_ceiling=None,
                  full_tree_source_policy=planning.FULL_TREE_SOURCE_POLICY, reused_paths=()):
    return planning.plan_review(snap.repo, snap.env, snap.base_sha, snap.head_sha, snap.merge_base,
        options, stopped, max_unit_bytes=unit_byte_limit(prompt_token_ceiling), trusted_rules_sha=snap.settings_sha,
        full_tree_source_policy=full_tree_source_policy, unavailable=snap.unavailable,
        unavailable_changes=snap.unavailable_changes, reused_paths=reused_paths)


def review_commits(repository, *, base, head="HEAD", connection, get_credentials, on_plan=None,
                   progress=lambda value: None, concurrency=None, overrides=None):
    """Review the changes from the common ancestor to the pinned head."""
    return review_local(repository, mode="commits", base=base, head=head, connection=connection,
                        get_credentials=get_credentials, on_plan=on_plan, progress=progress, concurrency=concurrency,
                        overrides=overrides)


def review_local(repository, *, connection, get_credentials, mode="worktree", base=None, head="HEAD",
                 effort=None, graph=False, resume=None, profile=None, on_plan=None, progress=lambda value: None,
                 concurrency=None, overrides=None):
    """Review local inputs with the saved connection and independent workflow budgets."""
    invocation_started = time.monotonic()
    started = time.time()
    if resume and (concurrency is not None or overrides):
        raise ValueError("--resume uses the inputs and options of the saved run.")
    if mode != "commits" and overrides and any(key in overrides for key in settings.COMPARISON_FLAGS):
        raise ValueError("Incremental and unchanged-review overrides require a commit comparison.")
    if not graph and overrides and "code_graph_limits" in overrides:
        raise ValueError("Graph limit overrides require --graph.")
    if resume is None:
        effort = settings.effort_override(effort)
    with History(repository) as history:
        if resume and history.row(resume, "review")["report"] is not None:
            return history.report(resume)
        with _inputs(history, repository, mode, base, head, resume, overrides) as (snap, saved):
            continuous = continuous_assessment(saved)
            options = settings.load(snap.repo, snap.env, snap.settings_sha)
            new = run_policy.new_run()
            full_tree_source_policy = saved.get("full_tree_source_policy") if saved else planning.FULL_TREE_SOURCE_POLICY
            source_tool_policy = saved.get("source_tool_policy", "bounded-reads/v2") if saved else engine.SOURCE_TOOL_POLICY
            attribution = saved.get("assessment_attribution") if saved else new["_assessment_attribution"]
            options["_evidence_policy"] = planning.saved_evidence_policy(saved) if saved else new["_evidence_policy"]
            planning.supports_test_evidence(options)
            options["_test_target_policy"] = saved.get("test_target_policy") if saved else new["_test_target_policy"]
            planning.reviews_tests(options)
            options["_source_line_policy"] = saved.get("source_line_policy") if saved else new["_source_line_policy"]
            key_policy = saved.get("assessment_task_key_policy") if saved else new["_assessment_task_key_policy"]
            if key_policy not in (None, workflows.ASSESSMENT_TASK_KEY_POLICY):
                raise ValueError("The saved assessment task key policy is unsupported.")
            options["_assessment_task_key_policy"] = key_policy
            if saved and "evidence_policy" not in saved:
                options["_unmarked_verification_policy"] = True
            options["_verification_language_policy"] = (saved.get("verification_language_policy") if saved
                                                        else new["_verification_language_policy"])
            if options["_verification_language_policy"] not in {None, verification.LANGUAGE_POLICY}:
                raise ValueError("The saved verification language policy is unsupported.")
            options["_discovery_result_policy"] = saved.get("discovery_result_policy") if saved else new["_discovery_result_policy"]
            if options["_discovery_result_policy"] not in {None, engine.DISCOVERY_RESULT_POLICY}:
                raise ValueError("The saved discovery result policy is unsupported.")
            options["_validation_recovery_policy"] = (saved.get("validation_recovery_policy") if saved
                                                      else new["_validation_recovery_policy"])
            if options["_validation_recovery_policy"] not in {None, engine.VALIDATION_RECOVERY_POLICY}:
                raise ValueError("The saved validation recovery policy is unsupported.")
            # Saved runs without the marker keep the original exclusion of style and optional issues.
            options["_review_scope_policy"] = saved.get("review_scope_policy") if saved else new["_review_scope_policy"]
            policy.review_scope(options)
            # Saved runs without the marker keep the repeated history in their assessment requests.
            options["_assessment_history_policy"] = (saved.get("assessment_history_policy") if saved
                                                     else new["_assessment_history_policy"])
            assessment.history_context_policy(options)
            # Saved runs without the marker keep the connected assessment order and same-run history.
            options["_assessment_order_policy"] = (saved.get("assessment_order_policy") if saved
                                                   else new["_assessment_order_policy"])
            workflows.assessment_order_policy(options)
            # Saved runs without the marker keep every confirmed finding of a duplicate defect.
            options["_finding_merge_policy"] = (saved.get("finding_merge_policy") if saved
                                                else new["_finding_merge_policy"])
            workflows.finding_merge_policy(options)
            # A saved run without the marker is read as v1 (see context_package.POLICY).
            options["_context_package_policy"] = (saved.get("context_package_policy") if saved
                                                  else new["_context_package_policy"])
            context_package.check_policy(options)
            # A run saved without the marker has no test look and no test-coverage assessment rule.
            options["_test_look_policy"] = saved.get("test_look_policy") if saved else new["_test_look_policy"]
            engine.test_look_policy(options)
            options["_final_repair_policy"] = saved.get("final_repair_policy") if saved else new["_final_repair_policy"]
            if options["_final_repair_policy"] not in {None, engine.FINAL_REPAIR_POLICY}:
                raise ValueError("The saved final repair policy is unsupported.")
            # Unmarked saved runs began with the v2 prompt; their units and requests keep that identity.
            options["_prompt_version"] = saved.get("prompt_version", "mortis-pr-prompt/v2") if saved else new["_prompt_version"]
            if options["_prompt_version"] not in {"mortis-pr-prompt/v2", engine.PROMPT_VERSION}:
                raise ValueError("The saved PR prompt version is unsupported.")
            # A resumed run keeps the assessment policy it started with.
            options["_assessment_policy"] = (workflows.saved_assessment_policy(saved, prefix="") if saved
                                             else new["_assessment_policy"])
            options["_affected_caller_policy"] = saved.get("affected_caller_policy") if saved else new["_affected_caller_policy"]
            planning.affected_caller_policy(options)
            if attribution not in {None, assessment.LEGACY_ATTRIBUTION_VERSION, assessment.ATTRIBUTION_VERSION}:
                raise ValueError("The saved assessment attribution version is unsupported.")
            options["_assessment_attribution"] = attribution
            if saved:
                effort, graph = settings.effort_override(saved["effort"]), saved["graph"]
                concurrency = saved.get("concurrency")
                overrides = saved.get("overrides")
                started = history.row(resume)["started"]
            options.update(effort=effort or options["effort"], review_mode=snap.mode, _settings_sha=snap.settings_sha)
            if saved:
                # Legacy plans used these fixed limits before configurable extraction was supported.
                options["code_graph_limits"] = CodeGraphLimits.model_validate(saved.get("code_graph_limits", {
                    "max_files": 1000, "max_file_bytes": 1048576, "max_source_bytes": 8388608,
                }), strict=True).model_dump()
            settings.apply_overrides(options, overrides)
            default_second_pass = options["second_pass"] is None
            default_context_package = options["context_package"] is None
            default_test_look = options["test_look"] is None
            if not saved:
                # The sensitivity and the comparison are known only after the overrides.
                compares = snap.mode == "commits" and any(options[key] for key in settings.COMPARISON_FLAGS)
                options.update(run_policy.new_run(review_sensitivity=options["review_sensitivity"],
                                                  second_pass=options["second_pass"], compares=compares,
                                                  context_package=options["context_package"],
                                                  test_look=options["test_look"]))
            else:
                # A run saved before a default existed has no second pass or context package.
                if default_second_pass:
                    options["second_pass"] = saved.get("second_pass", False)
                if default_context_package:
                    options["context_package"] = saved.get("context_package", False)
                if default_test_look:
                    options["test_look"] = saved.get("test_look", False)
            if concurrency is not None:
                options["concurrency"] = settings.RepoSettings.model_validate({"concurrency": concurrency}, strict=True).concurrency
            connection = effective_connection(connection, options)
            connection_identity = planning.fingerprint({key: value for key, value in connection.items()
                                                        if key != "_admission_key"})
            timeout = options["timeout_seconds"]
            deadline = time.monotonic() + started + timeout - time.time() if timeout else None

            def stopped():
                if deadline is not None and time.monotonic() >= deadline:
                    raise TimeoutError("The review reached its configured time limit.")
                return False

            if saved:
                if connection_identity != saved["connection"]:
                    raise ValueError("The selected connection changed since this run began.")
                run_id = resume
                previous = saved["history"]
                decisions = saved.get("triage_versions", {})
                assessment_runs = saved.get("assessment_runs", [])
                selection = saved.get("comparison", {})
                if selection and selection.get("version") != comparison.VERSION:
                    raise ValueError("The saved branch comparison policy is unsupported.")
            else:
                branch = scope_ref(snap.repo, snap.env, head)
                scope = (scope_ref(snap.repo, snap.env, base) + "..." if snap.mode == "commits" else snap.mode + " ") + branch
                previous = history.previous_ids("review", scope)
                decisions = triage_snapshot(history, "review", scope)
                assessment_runs = history.previous_ids("assessment")
                # A default second pass or test look is signed as off, so a default review is a valid baseline for
                # a later comparison review, which has neither by default. Markers are signed as they are, so a
                # baseline saved before a marker existed does not match.
                selection = comparison.decide(snap, {**options,
                    **({"second_pass": False} if default_second_pass else {}),
                    **({"test_look": False} if default_test_look else {})},
                    history, previous,
                    connection=[connection_identity, connection.get("_admission_key")], profile=profile,
                    graph=graph, decisions=decisions, assessments=assessment_runs, stopped=stopped
                ) if snap.mode == "commits" else {}
                manifest = {f.name: getattr(snap, f.name) for f in fields(snap) if f.name not in {"env", "repo"}}
                run_id = history.begin("review", scope, {"connection": connection_identity, "profile": profile,
                    "snapshot": manifest, "history": previous, "effort": effort, "graph": graph, "concurrency": concurrency,
                    "overrides": overrides, "code_graph_limits": options["code_graph_limits"],
                    "triage_versions": decisions, "assessment_runs": assessment_runs,
                    "assessment_dispatch": ASSESSMENT_DISPATCH_POLICY,
                    "assessment_task_key_policy": key_policy, "source_line_policy": options["_source_line_policy"],
                    "full_tree_source_policy": full_tree_source_policy, "assessment_attribution": attribution,
                    "source_tool_policy": source_tool_policy, "evidence_policy": options["_evidence_policy"],
                    "test_target_policy": options["_test_target_policy"],
                    "review_scope_policy": options["_review_scope_policy"],
                    "assessment_history_policy": options["_assessment_history_policy"],
                    "assessment_order_policy": options["_assessment_order_policy"],
                    "finding_merge_policy": options["_finding_merge_policy"],
                    "discovery_result_policy": options["_discovery_result_policy"],
                    "validation_recovery_policy": options["_validation_recovery_policy"],
                    "final_repair_policy": options["_final_repair_policy"],
                    **({"second_pass": options["second_pass"]} if default_second_pass else {}),
                    **({"context_package": options["context_package"]} if default_context_package else {}),
                    "context_package_policy": options["_context_package_policy"],
                    **({"test_look": options["test_look"]} if default_test_look else {}),
                    "test_look_policy": options["_test_look_policy"],
                    "prompt_version": options["_prompt_version"],
                    "assessment_policy": options["_assessment_policy"],
                    "affected_caller_policy": options["_affected_caller_policy"],
                    "verification_language_policy": options["_verification_language_policy"],
                    **({"comparison": selection} if selection else {})})
            options["_triage_snapshot"] = decisions
            with source_lines.use(options["_source_line_policy"]), history.claim(run_id):
                if history.row(run_id)["report"] is not None:
                    return history.report(run_id)
                unchanged = selection.get("strategy") == "skipped_unchanged"
                reuse_callers = unchanged and selection.get("reuse_affected_callers", False)
                reused_paths = selection.get("reused_paths", ())
                # The compatible baseline already holds the reviewed ranges and their exact unit keys.
                plan_options = {**options, "_affected_caller_policy": None} if reuse_callers else options
                # Planning ignores the deadline: a timeout raised here would leave a saved run that no resume can finish.
                # engine.run then records the expired deadline against the real plan.
                plan = plan_snapshot(snap, plan_options, lambda: False,
                    prompt_token_ceiling=connection["options"].get("prompt_token_ceiling"),
                    full_tree_source_policy=full_tree_source_policy, reused_paths=reused_paths)
                if unchanged and (plan.limit_reason or {item.path for item in plan.selected} != set(plan.reused)):
                    raise ValueError("The saved review coverage does not match the pinned comparison.")
                if on_plan is not None and plan.batches and not unchanged:
                    paths = {item.path for item in plan.selected} | {unit.path for unit in plan.units}
                    on_plan(len(paths - set(plan.reused)), connection["model"])
                # An empty diff needs neither a model nor credentials unless there are prior fixes to verify.
                # Selected files reach the summary provider call even when none of them produced a batch;
                # caller-only batches have no selected file, and caller-only plans without units summarize locally.
                verify_previous = options["auto_resolve"] and previous and not plan.limit_reason
                needs_credentials = not unchanged and (plan.batches or plan.selected or verify_previous)
                credentials = credentials_for_history(history, get_credentials) if needs_credentials else {}
                session = Session(connection, credentials, history=history, run_id=run_id, deadline=deadline,
                                  progress=progress)
                graphs, graph_status = {}, None
                if graph and plan.batches and not unchanged:
                    from mortis_engine.code_graph import enrichment

                    progress({"phase": "graph"})
                    retained = history.review_graph(run_id)
                    if retained is None:
                        legacy = bool(saved and session.records)
                        graphs, graph_status = enrichment.enrich(snap.repo, snap.env, plan, {**options, "_graph": graph},
                                                                 credentials, stopped, legacy=legacy)
                        if not legacy:
                            history.save_review_graph(run_id, graphs, graph_status)
                    else:
                        graphs, graph_status = retained
                        if any(file_policy.excluded(path) for path in graphs) or excluded_source_paths(graphs):
                            graphs, graph_status = {}, {"status": "unavailable",
                                "reason": "Saved graph context includes source excluded by the current file policy."}
                if unchanged:
                    if reuse_callers:
                        baseline = history.report(selection["baseline_run_id"])
                        caller_scope = baseline.get("affected_callers")
                        if (baseline["head_sha"] != selection["baseline_head_sha"]
                                or not caller_scope or caller_scope["limits_reached"]
                                or caller_scope["policy"] != options["_affected_caller_policy"]
                                or caller_scope["status"] not in {"completed", "reused"}):
                            raise ValueError("The saved caller coverage does not match the pinned comparison.")
                        plan.affected_callers = caller_scope
                    status, raw, findings = engine._report(plan, [], {}, tokens=0, status="skipped")
                    if reuse_callers:
                        raw["units"] = [{**unit, "status": "reused"} for unit in baseline["units"]]
                else:
                    status, raw, findings = engine.run(snap.repo, snap.env, plan, connection, options, credentials,
                        deadline=deadline, session=session, graph_by_path=graphs, progress=progress,
                        source_tool_policy=source_tool_policy)
                result = {"schema_version": "mortis.review/v1", "run_id": run_id, "status": status,
                    "base_sha": snap.base_sha, "head_sha": snap.head_sha, "merge_base": snap.merge_base,
                    "settings_sha": snap.settings_sha, "revision": (snap.settings_sha if snap.mode == "all" else snap.head_sha),
                    "mode": snap.mode, "provider": connection["provider"],
                    "model": connection["model"], "findings": findings, "coverage": raw["manifest"]["coverage"],
                    "units": [{k: v for k, v in unit.items() if k != "comments"} for unit in raw["units"]],
                    "excluded_files": list({i["path"]: i for i in [*snap.excluded, *raw["excluded_files"]]}.values()),
                    "errors": raw["errors"], "warnings": raw["warnings"] + [{"message": w} for w in snap.warnings],
                    "usage": session.usage()}
                if selection and selection["reason"] != "disabled":
                    result["comparison"] = {key: selection[key] for key in (
                        "strategy", "reason", "baseline_run_id", "baseline_head_sha") if key in selection}
                if "second_pass" in raw:
                    result["second_pass"] = raw["second_pass"]
                if "test_look" in raw:
                    result["test_look"] = raw["test_look"]
                if "affected_callers" in raw:
                    result["affected_callers"] = raw["affected_callers"]
                if "context_package_omissions" in raw:
                    result["context_package_omissions"] = raw["context_package_omissions"]
                if graph_status is not None:
                    result["code_graph"] = {**graph_status}
                    if "graph_discovery_omissions" in raw:
                        result["code_graph"]["discovery_omissions"] = raw["graph_discovery_omissions"]
                if graphs:
                    options["_graph"] = graphs

                async def finish():
                    async with (nullcontext() if unchanged else session):
                        return await workflows.postprocess(snap.repo, snap.env, result, options, session,
                            history=[effective_report(history, row, triage_snapshot=decisions,
                                                      assessment_runs=assessment_runs) for row in previous],
                            progress=progress, continuous=continuous)

                progress({"phase": "postprocess"})
                result = asyncio.run(finish())
                result["usage"] = session.usage()
                result["usage"]["budget_exceeded"] |= raw["summary"]["budget_exceeded"]
                result = context.sanitize(result, credentials)
                result["elapsed_seconds"] = time.monotonic() - invocation_started
                history.finish(run_id, result)
                return result
