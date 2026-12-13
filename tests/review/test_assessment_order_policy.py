"""New runs assess each candidate independently at full concurrency; saved runs keep the connected order."""

import asyncio
import json

import pytest

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.review import engine, service, source, workflows
from mortis_engine.review.context import source_id
from mortis_engine.review.settings import RepoSettings
from mortis_engine.schemas import Response, Usage
from mortis_engine.workflow import Session as WorkflowSession

from .git_helpers import commit
from .test_execution import CONNECTION
from .test_workflows import Session, candidate, decision, selected

MARKED = {"_assessment_order_policy": workflows.ASSESSMENT_ORDER_POLICY}
BASE_FILES = {"app.py": "def inverse(value):\n    return value\n"}
HEAD_FILES = {"app.py": "def inverse(value):\n    return 1 / value\n"}


def coverage_report(base, head, findings):
    return {"status": "completed", "base_sha": base, "head_sha": head, "findings": findings,
            "coverage": {"selected": [{"path": "app.py"}], "completed": [{"path": "app.py"}]}}


def test_unknown_order_policy_fails_closed(repo):
    assert workflows.assessment_order_policy({}) is False
    assert workflows.assessment_order_policy(MARKED) is True
    head = commit(repo, HEAD_FILES)
    options = {**RepoSettings().model_dump(), "_assessment_order_policy": "independent/v99"}
    session = Session(lambda *args: pytest.fail("No request may be sent under an unsupported policy"))
    with source.local_repository(repo) as (isolated, env), pytest.raises(ValueError, match="order policy is unsupported"):
        asyncio.run(workflows.postprocess(isolated, env, coverage_report(head, head, [candidate(head)]), options, session))


@pytest.mark.parametrize("marked", [True, False])
def test_connected_candidates_run_concurrently_only_under_the_order_policy(repo, marked):
    base, head = commit(repo, BASE_FILES), commit(repo, HEAD_FILES)

    class ConcurrentSession(Session):
        active = peak = 0

        async def ask(self, stage, key, **kwargs):
            if stage == "assessment":
                self.active += 1
                self.peak = max(self.peak, self.active)
                await asyncio.sleep(0.02)
                self.active -= 1
            return await super().ask(stage, key, **kwargs)

    def respond(stage, context):
        if stage != "assessment":
            return {"narrative": "Changes inversion", "groups": []}
        return decision(evidence=[selected(context)], history_explanation="Another input" if context["history"] else "")

    session = ConcurrentSession(respond)
    # One file and one anchor: the connected order assesses these one at a time.
    findings = [{**candidate(head), "content": f"Proposal {index}"} for index in range(4)]
    options = {**RepoSettings().model_dump(), "concurrency": 3, **(MARKED if marked else {})}
    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.postprocess(isolated, env, coverage_report(base, head, findings), options, session))
    assert session.peak == (3 if marked else 1)
    assert [row["status"] for row in result["candidates"]] == ["completed"] * 4


def test_contexts_hold_only_earlier_run_findings_and_candidates(repo):
    base, head = commit(repo, BASE_FILES), commit(repo, HEAD_FILES)
    earlier = {"head_sha": base, "findings": [{**candidate(base), "id": "retained", "status": "open"}],
               "candidates": [{"id": "candidate-earlier", "snapshot": {**candidate(base), "content": "Earlier proposal"},
                               "result": None}]}
    seen = []

    def respond(stage, context):
        if stage != "assessment":
            return {"narrative": "Changes inversion", "groups": []}
        seen.append(context)
        return decision(evidence=[selected(context)], history_explanation="Another input class")

    findings = [{**candidate(head), "content": f"Proposal {index}"} for index in range(3)]
    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.postprocess(isolated, env, coverage_report(base, head, findings),
                             {**RepoSettings().model_dump(), **MARKED}, Session(respond), history=[earlier]))
    # Same site and anchor but different text: three findings.
    assert len(seen) == 3 and [item["content"] for item in result["findings"]] == [f"Proposal {index}" for index in range(3)]
    for context in seen:
        # Supplied IDs are aliases; the earlier run's proposal text identifies its finding.
        assert [item["snapshot"]["content"] for item in context["history"]] == ["Zero crashes division"]
        # The earlier run's candidate is supplied; no candidate of this run ever is.
        assert [item["snapshot"]["content"] for item in context["prior_candidates"]] == ["Earlier proposal"]
    assert [item["id"] for item in result["history"]] == ["retained"]


def test_final_report_does_not_depend_on_completion_order(repo):
    base, head = commit(repo, BASE_FILES), commit(repo, HEAD_FILES)
    earlier = {"head_sha": base, "findings": [{**candidate(base), "id": "retained", "status": "resolved"}]}
    site = candidate(head)
    repeat = {**site, "content": "Repeated text"}
    near = {**repeat, "start_line": 1, "end_line": 2}  # Same text and anchor, different lines: not merged.
    other = {**repeat, "content": "A different defect"}  # Same site and anchor, different text: not merged.
    # `label` only names the fixture; it is not a field of the exact repeat.
    proposals = {"dup-a": {**site, "content": "dup-a"}, "dup-b": {**site, "content": "dup-b"},
                 "site-a": repeat, "site-b": repeat, "near": near, "other": other,
                 "fail-a": site, "fail-b": site, "rejected": site}
    findings = [{**snapshot, "label": name} for name, snapshot in proposals.items()]

    def respond(stage, context):
        if stage != "assessment":
            return {"narrative": "Changes inversion", "groups": []}
        name = context["finding"]["label"]
        if name.startswith("fail"):
            raise ValueError(f"Invalid assessment {name}")
        changes = {"relationship": "duplicate", "finding_id": context["history"][0]["id"]} if name.startswith("dup") else {}
        return decision(evidence=[selected(context)], history_explanation="Compared with history",
                        verdict="rejected" if name == "rejected" else "confirmed", **changes)

    class OrderedSession(Session):
        def __init__(self, finish):
            super().__init__(respond)
            self.finish, self.arrived, self.done = finish, set(), []

        async def ask(self, stage, key, **kwargs):
            if stage == "assessment":
                name = kwargs["context"]["finding"]["label"]
                self.arrived.add(name)
                while len(self.arrived) < len(findings) or self.finish[len(self.done)] != name:
                    await asyncio.sleep(0)
                try:
                    return await super().ask(stage, key, **kwargs)
                finally:
                    self.done.append(name)
            return await super().ask(stage, key, **kwargs)

    results = []
    for finish in (list(proposals), list(reversed(proposals))):
        session = OrderedSession(finish)
        options = {**RepoSettings().model_dump(), "concurrency": len(findings), **MARKED}
        with source.local_repository(repo) as (isolated, env):
            result = asyncio.run(workflows.postprocess(isolated, env, coverage_report(base, head, findings), options,
                                                       session, history=[earlier]))
        assert session.done == finish
        results.append({key: result[key] for key in ("findings", "candidates", "stage_errors", "history")})
    assert json.dumps(results[0], sort_keys=True) == json.dumps(results[1], sort_keys=True)
    result = results[0]
    rows = {row["snapshot"]["label"]: row for row in result["candidates"]}
    kept, near_id, other_id = ("finding-" + rows[name]["id"].removeprefix("candidate-") for name in ("site-a", "near", "other"))
    assert [item["id"] for item in result["findings"]] == ["retained", kept, near_id, other_id]
    # The lowest-position candidate supplies each shared finding's snapshot.
    assert [item["label"] for item in result["findings"]] == ["dup-a", "site-a", "near", "other"]
    assert result["findings"][0]["status"] == "open"
    assert {name: row.get("finding_id") for name, row in rows.items()} == {
        "dup-a": "retained", "dup-b": "retained", "site-a": kept, "site-b": kept, "near": near_id,
        "other": other_id, "fail-a": None, "fail-b": None, "rejected": None}
    assert [error["candidate_id"] for error in result["stage_errors"]
            if error["stage"] == "assessment"] == [rows["fail-a"]["id"], rows["fail-b"]["id"]]


def request_context(request):
    return json.JSONDecoder().raw_decode(request.messages[0].content.split("\n\n", 1)[1])[0]


def test_resume_of_an_interrupted_independent_run_replays_pinned_inputs(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("order-policy-state")))
    head = commit(repo, HEAD_FILES)
    names = ["A", "B", "C", "D"]
    # Exact repeats, named by a label outside the repeat fields.
    findings = [{**candidate(head), "suggestion_code": "", "label": name} for name in names]
    output = {**decision(), "evidence": [{"source_id": source_id("current", "app.py"), "start_line": 2, "end_line": 2}]}
    options = {**RepoSettings().model_dump(), "concurrency": 2, "review_mode": "all", **MARKED}

    async def run(session):
        # No selected coverage: the summary is skipped, so a resume needs no request at all.
        report = {"status": "completed", "base_sha": head, "head_sha": head, "findings": findings,
                  "coverage": {}, "run_id": session.run_id}
        async with session:
            with source.local_repository(repo, object_cache=session.history.objects) as (isolated, env):
                return await workflows.postprocess(isolated, env, report, options, session)

    async def interrupt(history, run_id):
        started = {name: asyncio.Event() for name in names}

        async def send(connection, credentials, request, **kwargs):
            context = request_context(request)
            name = context.get("finding", {}).get("label")
            if name in started:
                assert context["prior_candidates"] == [] and context["history"] == []
                started[name].set()
                if name in "CD":
                    await asyncio.Event().wait()
            return Response(output=output, usage=Usage(total_tokens=10))

        monkeypatch.setattr(gateway, "send", send)
        running = asyncio.create_task(run(WorkflowSession(CONNECTION, {}, history=history, run_id=run_id)))
        async with asyncio.timeout(10):
            await started["C"].wait()
            await started["D"].wait()
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running

    with History(repo) as history:
        run_id = history.begin("review", "main", {"triage_versions": {}})
        with history.claim(run_id):
            asyncio.run(interrupt(history, run_id))
            pinned = history.assessment_inputs(run_id)
            assert {row["candidate"]["label"] for row in pinned.values()} == set(names)
            assert all(row["predecessors"] == [] for row in pinned.values())
            monkeypatch.setattr(gateway, "send", lambda *a, **k: pytest.fail("An assessment attempt was dispatched twice"))
            result = asyncio.run(run(WorkflowSession(CONNECTION, {}, history=history, run_id=run_id)))
            assert history.assessment_inputs(run_id) == pinned
    rows = {row["snapshot"]["label"]: row for row in result["candidates"]}
    assert [rows[name]["status"] for name in names] == ["completed", "completed", "failed", "failed"]
    assert rows["A"]["result"]["verdict"] == rows["B"]["result"]["verdict"] == "confirmed"
    assert not any("immutable" in row.get("error", "") for row in rows.values())
    # Exact repeats: the two confirmed new candidates form one finding from the first.
    assert [item["label"] for item in result["findings"]] == ["A"]
    assert rows["B"]["finding_id"] == result["findings"][0]["id"]


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_the_saved_assessment_order_policy(repo, tmp_path_factory, monkeypatch, saved_policy):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("order-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append(options["_assessment_order_policy"])
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["assessment_order_policy"] == workflows.ASSESSMENT_ORDER_POLICY
        if saved_policy != "current":
            # Runs saved before this policy have no marker.
            del saved["assessment_order_policy"]
            if saved_policy != "absent":
                saved["assessment_order_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))
    if saved_policy == "unsupported/v99":
        with pytest.raises(ValueError, match="assessment order policy is unsupported"):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
        return
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == [workflows.ASSESSMENT_ORDER_POLICY,
                    workflows.ASSESSMENT_ORDER_POLICY if saved_policy == "current" else None]
