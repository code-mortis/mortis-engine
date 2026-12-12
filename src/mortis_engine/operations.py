"""Standalone verification, repository background and defensive security scan entry points."""

import asyncio
import json
import time
from pathlib import Path

from .assessment_dispatch import ASSESSMENT_DISPATCH_POLICY, continuous_assessment
from .assessments import list_assessments as list_assessments
from .assessments import retry_assessment as retry_assessment
from .findings import apply_decisions, scan_history, snapshot
from .findings import list_findings as list_findings
from .findings import triage as triage
from .history import History
from .review import planning, settings, source, source_lines, verification, workflows
from .review.service import credentials_for_history, effective_connection, scope_ref
from .security_scans import service as security
from .security_scans.policy import SCAN_POLICY
from .workflow import Session


def run(repository, *, kind, connection, get_credentials, ref="HEAD", profile=None,
        finding_run=None, resume=None, effort=None, rotations=(), concurrency=None, progress=lambda value: None,
        overrides=None, discarded=()):
    invocation_started = time.monotonic()
    if kind not in {"scan", "verify", "background", "summary"}:
        raise ValueError("Choose a supported local workflow.")
    if concurrency is not None and kind != "scan":
        raise ValueError("Concurrency overrides are supported for scans and reviews.")
    if resume and (concurrency is not None or overrides):
        raise ValueError("--resume uses the inputs and options of the saved run.")
    with History(repository) as history:
        saved = None
        if resume:
            row = history.row(resume, kind)
            if row["report"] is not None:
                return history.report(resume)
            saved = json.loads(row["plan"])
            ref, finding_run, effort = saved["ref"], saved["finding_run"], saved["effort"]
            concurrency = saved.get("concurrency")
            overrides = saved.get("overrides")
            rotations = saved.get("rotations", [])
            discarded = saved.get("discarded", [])
        continuous = continuous_assessment(saved) if kind == "scan" else False
        scan_policy = (saved.get("scan_policy") if saved is not None else SCAN_POLICY) if kind == "scan" else None
        if scan_policy not in (None, SCAN_POLICY):
            raise ValueError("The saved security scan policy is unsupported.")
        # Normalize subdirectory invocations to the same local repository as its saved history.
        path = Path(repository).resolve()
        root = next((p for p in (path, *path.parents) if (p / ".git").exists()), path)
        with source.local_repository(root, object_cache=history.objects) as (repo, env):
            original = None
            if kind in {"verify", "summary"}:
                history.row(finding_run, "review")
                original = history.report(finding_run)
            sha = (saved["sha"] if saved else original["head_sha"] if kind == "summary"
                   else source.resolve_commit(repo, env, ref))
            options = (settings.load_scan(repo, env, sha) if kind == "scan" else
                       settings.load(repo, env, original["settings_sha"] if kind == "summary" else sha))
            options["_settings_sha"] = original["settings_sha"] if kind == "summary" else sha
            if kind == "verify":
                options["_evidence_policy"] = planning.saved_evidence_policy(saved) if saved else planning.EVIDENCE_POLICY
                planning.supports_test_evidence(options)
                # Verification admits tests only through its pinned evidence policy.
                options["_test_target_policy"] = None
                if saved and "evidence_policy" not in saved:
                    options["_unmarked_verification_policy"] = True
                options["_verification_language_policy"] = (saved.get("verification_language_policy") if saved
                                                            else verification.LANGUAGE_POLICY)
                if options["_verification_language_policy"] not in {None, verification.LANGUAGE_POLICY}:
                    raise ValueError("The saved verification language policy is unsupported.")
            settings.apply_overrides(options, overrides, scan=kind == "scan")
            if effort:
                options["effort"] = effort
            if concurrency is not None:
                options["concurrency"] = security.ScanOptions(concurrency=concurrency).concurrency
            connection = effective_connection(connection, options)
            identity = planning.fingerprint({key: value for key, value in connection.items() if key != "_admission_key"})
            if saved:
                if saved["connection"] != identity:
                    raise ValueError("The selected connection changed since this run began.")
                run_id, scope = resume, row["scope"]
                previous = saved.get("previous", [])
                decisions = saved.get("triage_versions", {})
                assessment_runs = saved.get("assessment_runs", [])
                scan_cutoff = saved.get("scan_history_through")
            else:
                if kind == "summary":
                    # A summary describes the saved review's head, not the current HEAD; resumed plans keep their ref.
                    ref = sha
                scope = scope_ref(repo, env, ref) if kind != "summary" else finding_run
                scan_cutoff = history.scan_history_cutoff() if kind == "scan" else None
                decisions = snapshot(history, "scan", scope) if kind == "scan" else {}
                run_id = history.begin(kind, scope, {"ref": ref, "sha": sha, "connection": identity,
                    "profile": profile, "finding_run": finding_run, "effort": effort, "rotations": list(rotations),
                    "discarded": list(discarded),
                    "concurrency": concurrency, "overrides": overrides, "triage_versions": decisions,
                    **({"assessment_dispatch": ASSESSMENT_DISPATCH_POLICY, "scan_policy": scan_policy,
                        "scan_history_through": scan_cutoff} if kind == "scan" else
                       {"previous": [], "assessment_runs": history.previous_ids("assessment")}),
                    **({"evidence_policy": options["_evidence_policy"], "source_line_policy": source_lines.POLICY,
                        "verification_language_policy": options["_verification_language_policy"]}
                       if kind == "verify" else {})})
            with history.claim(run_id):
                if history.row(run_id)["report"] is not None:
                    return history.report(run_id)
                credentials = credentials_for_history(history, get_credentials)
                seconds = options["summary_timeout_seconds" if kind == "summary" else "timeout_seconds"]
                deadline = time.monotonic() + history.row(run_id)["started"] + seconds - time.time() if seconds else None
                session = Session(connection, credentials, history=history, run_id=run_id, deadline=deadline,
                                  scan_budget=options.get("token_budget") if kind == "scan" else None, progress=progress)

                async def execute():
                    async with session:
                        if kind == "scan":
                            scan_options = {k: v for k, v in options.items() if k in security.ScanOptions.model_fields}
                            prior = None
                            if scan_cutoff is not None:
                                prior = scan_history(history, scope=scope, cutoff=scan_cutoff, triage_snapshot=decisions)
                            elif saved and previous:
                                legacy = scan_policy is None
                                anchor = previous[0] if legacy else previous[-1]
                                prior = scan_history(history, anchor, triage_snapshot=decisions,
                                                     assessment_runs=assessment_runs, previous_runs=previous,
                                                     legacy=legacy)
                            if rotations:
                                acknowledge_rotations(prior, rotations)
                            # Discards of earlier completed scans stay applied when history is reconciled.
                            inherited = earlier_discards(history, scope, scan_cutoff, previous if saved else ())
                            if discarded or inherited:
                                discard_invalid(prior, discarded, inherited)
                            return await security.scan(root, ref=sha, session=session, options=scan_options, previous=prior,
                                                       progress=progress, continuous=continuous, scan_policy=scan_policy)
                        if kind == "verify":
                            with source_lines.use(saved.get("source_line_policy") if saved else source_lines.POLICY):
                                return await workflows.verify(repo, env, original, sha, options, session)
                        if kind == "summary":
                            result = await workflows.generate_summary(repo, env, original, options, session)
                            return {"schema_version": "mortis.summary/v1", **result}
                        result = await workflows.generate_background(repo, env, sha, options, session,
                                                                    repository=root.name, branch=ref)
                        return {"schema_version": "mortis.background/v1", "status": "completed", **result}

                result = asyncio.run(execute())
                result.update(run_id=run_id, ref=ref, head_sha=sha, model=connection["model"],
                              provider=connection["provider"], usage=session.usage())
                if original:
                    result["review_run_id"] = finding_run
                if kind == "scan":
                    apply_decisions(history, result, "scan", history.row(run_id)["scope"], decisions)
                    result["grade"] = security.grade_for(row["severity"] for row in result.get("findings", [])
                        if row.get("state", "open") in {"open", "accepted_risk"}) if result["status"] == "completed" else None
                    if result["status"] == "completed" and result["grade"] is None:
                        result["status"] = "partial"
                        result.setdefault("problems", []).append(security.GRADE_UNKNOWN_MESSAGE)
                        result.setdefault("problem_details", []).append(
                            {"code": security.PROBLEM_GRADE_UNKNOWN, "message": security.GRADE_UNKNOWN_MESSAGE})
                    result["elapsed_seconds"] = time.monotonic() - invocation_started
                history.finish(run_id, result)
                return result


def acknowledge_rotations(previous, ids):
    # A set-aside copy in reconciled history is not a retained finding.
    by_id = {row["id"]: row for row in (previous or {}).get("findings", [])
             if isinstance(row, dict) and not _invalid(row)}
    for identity in set(ids):
        row = by_id.get(identity)
        evidence = row.get("evidence") if row else None
        evidence = evidence if isinstance(evidence, dict) else row or {}
        if evidence.get("kind") != "secret" or not evidence.get("identity"):
            raise ValueError("Rotation acknowledgement requires a retained secret finding ID from the same scan scope.")
        row["rotation"] = {"identity": evidence["identity"]}


def earlier_discards(history, scope, cutoff, previous_runs=()):
    """Return the ids that completed scans of this scope discarded, up to the pinned history."""
    if cutoff is not None:
        plans = [row[0] for row in history.db.execute("""
            SELECT runs.plan FROM scan_completions AS finished JOIN runs ON runs.id=finished.run
            WHERE finished.scope=? AND finished.kind='scan' AND finished.sequence<=?
        """, (scope, cutoff))]
    else:
        plans = [history.row(run)["plan"] for run in previous_runs]
    return {identity for plan in plans for identity in json.loads(plan).get("discarded", [])
            if isinstance(identity, str)}


def discard_invalid(previous, ids, inherited=()):
    """Remove set-aside earlier findings, so later scans stop carrying them; valid findings stay.

    Only `ids` must name a set-aside finding; `inherited` ids from earlier scans are applied silently.
    """
    previous = previous or {}
    for identity in sorted(set(ids) | set(inherited), key=str):
        carried, findings = previous.get("invalid_history", []), previous.get("findings", [])
        # Reconciled history can hold a legacy copy of the record in `findings`.
        copies = isinstance(findings, list) and any(
            isinstance(row, dict) and row.get("id") == identity and _invalid(row) for row in findings)
        listed = isinstance(carried, list) and any(isinstance(row, dict) and row.get("id") == identity for row in carried)
        if identity in ids and not (listed or copies):
            raise ValueError(f"Discarding requires a set-aside finding ID from the same scan scope: {identity}")
        # A malformed list stays as it is, so the scan still rejects the history.
        if isinstance(carried, list):
            previous["invalid_history"] = [row for row in carried
                                           if not isinstance(row, dict) or row.get("id") != identity]
        if isinstance(findings, list):
            previous["findings"] = [row for row in findings
                                    if not (isinstance(row, dict) and row.get("id") == identity and _invalid(row))]


def _invalid(finding):
    try:
        security.check_history_finding(finding)
    except ValueError:
        return True
    return False
