"""Independent runs pinned to a dedupe policy merge near confirmed findings that one request groups as one defect."""

import asyncio
import json

import pytest

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.llm_http import InferenceError
from mortis_engine.review import run_policy, source, workflows
from mortis_engine.review.context import source_id
from mortis_engine.review.errors import Cancelled
from mortis_engine.review.settings import RepoSettings
from mortis_engine.schemas import Response, Usage
from mortis_engine.workflow import Session as WorkflowSession

from .git_helpers import commit
from .test_assessment_order_policy import MARKED, coverage_report, request_context
from .test_execution import CONNECTION
from .test_workflows import Session, candidate, decision, selected

MERGE = {**MARKED, "_finding_merge_policy": workflows.FINDING_MERGE_POLICY}
# The 5-line window of v1 and v2, for the cluster tests below.
MERGE_V2 = {**MARKED, "_finding_merge_policy": "dedupe/v2"}
SOURCE = "def inverse(value):\n    return 1 / value\n" + "".join(f"value_{index} = {index}\n" for index in range(120))
SUMMARY = {"narrative": "Changes inversion", "groups": []}


def proposals(head, *lines):
    return [{**candidate(head), "content": f"Proposal {index}", "start_line": line, "end_line": line,
             "trigger": f"Trigger {index}", "consequence": f"Consequence {index}",
             "evidence": [{"revision": head, "path": "app.py", "start_line": line, "end_line": line,
                           "quote": "SOURCE TEXT"}]}
            for index, line in enumerate(lines)]


def review(repo, findings, options, groups=None, *, verdicts=None):
    head = commit(repo, {"app.py": SOURCE})
    seen = []

    def respond(stage, context):
        if stage == "summary":
            return SUMMARY
        if "finding" not in context:
            seen.append(context)
            if isinstance(groups, Exception):
                raise groups
            if isinstance(groups, dict):
                return groups
            return groups(context) if callable(groups) else {"groups": groups or []}
        verdict = (verdicts or {}).get(context["finding"]["content"], "confirmed")
        return decision(evidence=[selected(context)], verdict=verdict)

    session = Session(respond)
    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.postprocess(isolated, env, coverage_report(head, head, findings(head)),
                                                   {**RepoSettings().model_dump(), "concurrency": 2, **options},
                                                   session))
    return result, seen, session


def test_near_duplicates_merge_into_the_lowest_position_finding(repo):
    def pick(context):
        ids = [record["id"] for record in context["findings"]]
        return {"groups": [{"ids": [ids[2], ids[0]]}]}

    result, seen, session = review(repo, lambda head: proposals(head, 2, 7, 4), MERGE, pick)
    rows = result["candidates"]
    kept, near = ("finding-" + rows[index]["id"].removeprefix("candidate-") for index in (0, 1))
    assert [item["id"] for item in result["findings"]] == [kept, near]
    assert [row["finding_id"] for row in rows] == [kept, near, kept]
    assert [row.get("duplicate_of") for row in rows] == [None, None, kept]
    assert rows[2]["result"]["verdict"] == "confirmed"
    # One request for the file, in the assessment stage, with compact records and no source.
    request, = seen
    # After every candidate assessment and before the summary.
    assert [(stage, "finding" in kwargs["context"]) for stage, kwargs in session.calls] == [
        ("assessment", True)] * 3 + [("assessment", False), ("summary", False)]
    assert request["path"] == "app.py" and [record["start_line"] for record in request["findings"]] == [2, 7, 4]
    assert [record["id"] for record in request["findings"]] == ["F1", "F2", "F3"]
    assert set(request["findings"][0]) == {"id", "path", "start_line", "end_line", "content", "trigger",
                                           "consequence", "severity", "category", "evidence"}
    assert "SOURCE TEXT" not in json.dumps(request) and "existing_code" not in json.dumps(request)
    assert result["status"] == result["workflow_status"] == "completed" and result["stage_errors"] == []


def test_different_defects_on_the_same_lines_are_kept(repo):
    result, seen, _ = review(repo, lambda head: proposals(head, 2, 2), MERGE, [])
    assert len(seen) == 1 and len(result["findings"]) == 2
    assert not any("duplicate_of" in row for row in result["candidates"])


@pytest.mark.parametrize("groups", [
    ValueError("Provider result failed"),
    InferenceError("timeout", "Dispatched request timed out", consumption_unknown=True),
    {"groups": [{"ids": ["F1"]}]},
    # An ID outside the request's cluster, such as a record of another cluster.
    {"groups": [{"ids": ["F1", "F4"]}]},
    {"groups": [{"ids": ["F1", "F2"]}, {"ids": ["F2", "F3"]}]},
])
def test_a_failed_or_invalid_request_keeps_every_finding(repo, groups):
    result, seen, _ = review(repo, lambda head: proposals(head, 2, 3, 4), MERGE, groups)
    assert len(seen) == 1 and len(result["findings"]) == 3
    assert not any("duplicate_of" in row for row in result["candidates"])
    error, = result["stage_errors"]
    assert error["stage"] == "deduplication" and error["path"] == "app.py" and error["error"]
    # A stage error leaves the run partial, never failed.
    assert result["status"] == result["workflow_status"] == "partial"


def test_each_cluster_of_near_findings_gets_its_own_request(repo):
    def pick(context):
        # Every record of the request; a group can never reach a record of the other cluster.
        return {"groups": [{"ids": [record["id"] for record in context["findings"]]}]}

    result, seen, _ = review(repo, lambda head: proposals(head, 2, 15, 3, 16, 9), MERGE_V2, pick)
    assert [[record["start_line"] for record in request["findings"]] for request in seen] == [[2, 3], [15, 16]]
    rows = result["candidates"]
    first, second, far = ("finding-" + rows[index]["id"].removeprefix("candidate-") for index in (0, 1, 4))
    assert [item["id"] for item in result["findings"]] == [first, second, far]
    assert [row.get("duplicate_of") for row in rows] == [None, None, first, second, None]


def test_the_most_severe_finding_of_a_group_is_kept(repo):
    def findings(head):
        low, critical, other = proposals(head, 2, 3, 4)
        return [{**low, "severity": "low"}, {**critical, "severity": "critical"}, {**other, "severity": "critical"}]

    result, _, _ = review(repo, findings, MERGE, {"groups": [{"ids": ["F1", "F2", "F3"]}]})
    rows = result["candidates"]
    kept = "finding-" + rows[1]["id"].removeprefix("candidate-")
    # A lower-position, low-severity finding cannot absorb a critical one; a tie keeps the lower position.
    assert [(item["id"], item["severity"]) for item in result["findings"]] == [(kept, "critical")]
    assert [row["finding_id"] for row in rows] == [kept] * 3
    assert [row.get("duplicate_of") for row in rows] == [kept, None, kept]
    assert result["open_findings"] == [{"id": kept, "severity": "critical"}]


@pytest.mark.parametrize("case", ["unmarked", "far", "rejected"])
def test_no_request_without_the_marker_or_two_near_confirmed_findings(repo, case):
    lines = (2, 9) if case == "far" else (2, 3)
    options = MARKED if case == "unmarked" else MERGE_V2
    verdicts = {"Proposal 1": "rejected"} if case == "rejected" else None
    result, seen, _ = review(repo, lambda head: proposals(head, *lines), options,
                             lambda context: pytest.fail("No deduplication request may be sent"), verdicts=verdicts)
    assert seen == [] and result["stage_errors"] == []
    assert len(result["findings"]) == (1 if case == "rejected" else 2)


def test_unknown_merge_policy_fails_closed(repo):
    assert workflows.finding_merge_policy({}) is False
    assert workflows.finding_merge_policy(run_policy.new_run()) is True
    with pytest.raises(ValueError, match="finding merge policy is unsupported"):
        review(repo, lambda head: proposals(head, 2, 3), {**MARKED, "_finding_merge_policy": "dedupe/v99"},
               lambda context: pytest.fail("No request may be sent under an unsupported policy"))


def test_resume_replays_the_saved_merge_without_dispatch(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("merge-state")))
    head = commit(repo, {"app.py": SOURCE})
    findings = [{**item, "suggestion_code": ""} for item in proposals(head, 2, 3)]
    options = {**RepoSettings().model_dump(), "concurrency": 2, "review_mode": "all", **MERGE}
    dedupe = []

    async def send(connection, credentials, request, **kwargs):
        context = request_context(request) if "\n\n" in request.messages[0].content else json.loads(
            request.messages[0].content)
        if "finding" in context:
            return Response(output={**decision(), "evidence": [
                {"source_id": source_id("current", "app.py"), "start_line": 2, "end_line": 2}]},
                usage=Usage(total_tokens=10))
        dedupe.append(context)
        ids = [record["id"] for record in context["findings"]]
        return Response(output={"groups": [{"ids": ids}]}, usage=Usage(total_tokens=10))

    async def run(session):
        report = {"status": "completed", "base_sha": head, "head_sha": head, "findings": findings,
                  "coverage": {}, "run_id": session.run_id}
        async with session:
            with source.local_repository(repo, object_cache=session.history.objects) as (isolated, env):
                return await workflows.postprocess(isolated, env, report, options, session)

    monkeypatch.setattr(gateway, "send", send)
    with History(repo) as history:
        run_id = history.begin("review", "main", {"triage_versions": {}})
        with history.claim(run_id):
            first = asyncio.run(run(WorkflowSession(CONNECTION, {}, history=history, run_id=run_id)))
            keys = [key for stage, key in history.attempts(run_id) if key.startswith("dedupe:")]
            monkeypatch.setattr(gateway, "send", lambda *a, **k: pytest.fail("A saved attempt was dispatched again"))
            resumed = asyncio.run(run(WorkflowSession(CONNECTION, {}, history=history, run_id=run_id)))
    assert len(dedupe) == 1 and len(keys) == 1
    assert first == resumed and len(first["findings"]) == 1
    assert first["candidates"][1]["duplicate_of"] == first["findings"][0]["id"]


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_the_saved_finding_merge_policy(repo, tmp_path_factory, monkeypatch, saved_policy):
    from mortis_engine.review import engine, service

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("merge-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append(options["_finding_merge_policy"])
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["finding_merge_policy"] == workflows.FINDING_MERGE_POLICY
        if saved_policy != "current":
            # Runs saved before this policy have no marker.
            del saved["finding_merge_policy"]
            if saved_policy != "absent":
                saved["finding_merge_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))
    if saved_policy == "unsupported/v99":
        with pytest.raises(ValueError, match="finding merge policy is unsupported"):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
        return
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == [workflows.FINDING_MERGE_POLICY,
                    workflows.FINDING_MERGE_POLICY if saved_policy == "current" else None]


def test_a_redacted_record_id_ends_as_a_stage_error_also_on_resume(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("merge-redaction-state")))
    head = commit(repo, {"app.py": SOURCE})
    findings = [{**item, "suggestion_code": ""} for item in proposals(head, 2, 3)]
    options = {**RepoSettings().model_dump(), "concurrency": 2, "review_mode": "all", **MERGE}
    credentials = {"redaction_values": ["F2"]}
    dedupe = []

    async def send(connection, credentials, request, **kwargs):
        context = request_context(request) if "\n\n" in request.messages[0].content else json.loads(
            request.messages[0].content)
        if "finding" not in context:
            dedupe.append(context)
            return Response(output={"groups": [{"ids": ["F1", "F2"]}]}, usage=Usage(total_tokens=10))
        return Response(output={**decision(), "evidence": [
            {"source_id": source_id("current", "app.py"), "start_line": 2, "end_line": 2}]},
            usage=Usage(total_tokens=10))

    async def run(session):
        report = {"status": "completed", "base_sha": head, "head_sha": head, "findings": findings,
                  "coverage": {}, "run_id": session.run_id}
        async with session:
            with source.local_repository(repo, object_cache=session.history.objects) as (isolated, env):
                return await workflows.postprocess(isolated, env, report, options, session)

    monkeypatch.setattr(gateway, "send", send)
    with History(repo) as history:
        run_id = history.begin("review", "main", {"triage_versions": {}})
        with history.claim(run_id):
            first = asyncio.run(run(WorkflowSession(CONNECTION, credentials, history=history, run_id=run_id)))
            monkeypatch.setattr(gateway, "send", lambda *a, **k: pytest.fail("A saved attempt was dispatched again"))
            resumed = asyncio.run(run(WorkflowSession(CONNECTION, credentials, history=history, run_id=run_id)))
    # The colliding structural ID withholds the request; every finding stays.
    assert dedupe == [] and first == resumed and len(first["findings"]) == 2
    error, = first["stage_errors"]
    assert error["stage"] == "deduplication" and "structural" in error["error"]
    assert first["status"] == "partial"


def test_a_saved_result_with_an_unmapped_id_keeps_every_finding(repo):
    class Sanitizing(Session):
        async def ask(self, stage, key, **kwargs):
            value = await super().ask(stage, key, **kwargs)
            # A redaction after validation can change a saved ID.
            return {"groups": [{"ids": ["F1", "[REDACTED]"]}]} if key.startswith("dedupe:") else value

    head = commit(repo, {"app.py": SOURCE})

    def respond(stage, context):
        if stage == "summary":
            return SUMMARY
        if "finding" not in context:
            return {"groups": [{"ids": ["F1", "F2"]}]}
        return decision(evidence=[selected(context)])

    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.postprocess(isolated, env, coverage_report(head, head, proposals(head, 2, 3)),
                                                   {**RepoSettings().model_dump(), **MERGE}, Sanitizing(respond)))
    assert len(result["findings"]) == 2 and [error["stage"] for error in result["stage_errors"]] == ["deduplication"]


@pytest.mark.parametrize("policy", ["dedupe/v1", "dedupe/v2", "dedupe/v3"])
def test_each_merge_policy_sends_its_own_instruction(repo, policy):
    result, seen, session = review(repo, lambda head: proposals(head, 2, 4), {**MARKED, "_finding_merge_policy": policy})
    calls = [kwargs for stage, kwargs in session.calls if stage == "assessment" and "finding" not in kwargs["context"]]
    assert len(calls) == 1 and calls[0]["instructions"] == workflows.DEDUPE_INSTRUCTIONS[policy]
    assert workflows.FINDING_MERGE_POLICY == "dedupe/v3"
    assert run_policy.new_run()["_finding_merge_policy"] == "dedupe/v3"


@pytest.mark.parametrize("policy, requests", [("dedupe/v2", 0), ("dedupe/v3", 1)])
def test_the_cluster_window_follows_the_saved_policy(repo, policy, requests):
    # Findings 18 lines apart: outside the 5-line window of v1/v2, inside the 50-line window of v3.
    result, seen, _ = review(repo, lambda head: proposals(head, 2, 20), {**MARKED, "_finding_merge_policy": policy})
    assert len(seen) == requests
    assert len(result["findings"]) == 2


@pytest.mark.parametrize("group, findings, errors", [(["F1", "F3"], 3, ["deduplication"]), (["F1", "F2"], 2, []),
                                                      (["F3", "F1", "F2"], 1, [])])
def test_a_group_must_chain_within_the_window_by_its_own_members(repo, group, findings, errors):
    # Lines 2, 40 and 80 form one v3 cluster through line 40, but 2 and 80 are 78 lines apart.
    result, seen, _ = review(repo, lambda head: proposals(head, 2, 40, 80), MERGE, {"groups": [{"ids": group}]})
    assert len(seen) == 1 and len(result["findings"]) == findings
    assert [error["stage"] for error in result["stage_errors"]] == errors


def host_row(identity, line, *, verdict="confirmed", finding_id=None, severity="medium", **snapshot):
    return {"id": identity, "snapshot": {**candidate("a" * 40), "source_sha": "a" * 40, "start_line": line,
                                         "end_line": line, "content": f"Problem {identity}", "severity": severity, **snapshot},
            "result": None if verdict is None else decision(verdict=verdict, finding_id=finding_id, evidence=[],
                                                            relationship="duplicate" if finding_id else "new")}


def test_a_host_merges_its_own_assessed_candidates():
    rows = [host_row("one", 2), host_row("two", 4, severity="high"), host_row("known", 5, finding_id="saved"),
            host_row("rejected", 6, verdict="rejected"), host_row("failed", 7, verdict=None),
            host_row("repeat", 4, severity="high", content="Problem two")]
    seen = []

    def respond(_stage, context):
        seen.append([record["content"] for record in context["findings"]])
        return {"groups": [{"ids": ["F1", "F2"]}]}

    result = asyncio.run(workflows.merge_findings(rows, MERGE, Session(respond),
                                                  previous=[{"id": "saved", "status": "dismissed"}]))
    # The earlier finding never enters the request; the exact repeat merges without one.
    assert seen == [["Problem one", "Problem two"]]
    assert [(row["id"], row.get("finding_id"), row.get("duplicate_of")) for row in result["candidates"]] == [
        ("one", "finding-two", "finding-two"), ("two", "finding-two", None), ("known", "saved", None),
        ("rejected", None, None), ("failed", None, None), ("repeat", "finding-two", None)]
    assert [(item["id"], item["status"]) for item in result["findings"]] == [("finding-two", "open"), ("saved", "dismissed")]
    assert result["stage_errors"] == [] and all("finding_id" not in row for row in rows)
    # Rows of an earlier call can go in again; a merge that now fails leaves no earlier `duplicate_of`.
    again = asyncio.run(workflows.merge_findings(result["candidates"], MERGE, Session(lambda *_: {"groups": "bad"}),
                                                 previous=[{"id": "saved", "status": "dismissed"}]))
    assert [item["stage"] for item in again["stage_errors"]] == ["deduplication"]
    assert not any("duplicate_of" in row for row in again["candidates"])


def test_a_host_stop_during_the_merge_reaches_the_caller():
    def stopped():
        raise Cancelled("stopped")

    with pytest.raises(Cancelled):
        asyncio.run(workflows.merge_findings([host_row("one", 2), host_row("two", 3)], MERGE,
                                             Session(lambda *_: pytest.fail("no request")), stopped=stopped))


def test_a_host_run_without_the_marker_sends_no_merge_request():
    session = Session(lambda *_: pytest.fail("no request"))
    result = asyncio.run(workflows.merge_findings([host_row("one", 2), host_row("two", 3)], {}, session))
    assert [item["id"] for item in result["findings"]] == ["finding-one", "finding-two"]
    with pytest.raises(ValueError, match="finding merge policy is unsupported"):
        asyncio.run(workflows.merge_findings([], {"_finding_merge_policy": "dedupe/v9"}, session))
