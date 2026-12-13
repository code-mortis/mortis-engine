"""A parallel second look runs beside the first pass and only adds candidates to covered units."""

import argparse
import asyncio
import json

import pytest

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.llm_http import InferenceError
from mortis_engine.review import engine, execution, run_policy
from mortis_engine.review.settings import RepoSettings
from mortis_engine.workflow import Session

from .git_helpers import commit
from .test_execution import CONNECTION, OPTIONS, draft_finding, final, plan

PARALLEL = {**OPTIONS, "second_pass": "parallel", "concurrency": 2}


@pytest.fixture(autouse=True)
def isolated_state(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("parallel-state")))


def second(request):
    return json.loads(request.messages[0].content)["task_key"].endswith(":look:2")


def test_second_look_repeats_the_first_request_under_its_own_task():
    batch, = engine.prepare_batches(plan(), CONNECTION, PARALLEL, {})
    look = engine.second_look(batch)
    first, other = (json.loads(item.request.messages[0].content) for item in (batch, look))
    assert look.key == other.pop("task_key") == batch.key + ":look:2" and look.discovery_pass == 2
    first.pop("task_key")
    assert first == other and "previous_candidates" not in other
    assert look.request.instructions == batch.request.instructions and look.request.tools == batch.request.tools
    assert look.request.output_schema["properties"]["task_key"]["enum"] == [look.key]


def test_both_looks_run_without_a_barrier_and_merge_new_candidates(monkeypatch):
    look_started = asyncio.Event()
    keys, events = [], []

    async def send(connection, credentials, request, **kwargs):
        keys.append(json.loads(request.messages[0].content)["task_key"])
        response = final(request)
        response.output["findings"] = [draft_finding(request)]
        if second(request):
            look_started.set()
            response.output["findings"].append(draft_finding(request, content="Different defect"))
        else:
            # The first look finishes only after its second look is in flight.
            await asyncio.wait_for(look_started.wait(), 5)
        return response

    monkeypatch.setattr(gateway, "send", send)
    status, raw, candidates = engine.run(None, {}, plan(), CONNECTION, PARALLEL, {},
                                         progress=events.append)
    progress = [event for event in events if event["phase"] == "analysis"]
    assert status == "completed" and len(keys) == 2 and keys[1].endswith(":look:2")
    assert len(candidates) == 2 and {item["content"] for item in candidates} == {"Incorrect value", "Different defect"}
    assert raw["second_pass"] == {"status": "completed", "added_candidates": 1, "selection": "parallel",
                                  "units": [{"key": "unit-0", "path": "app0.py", "status": "completed"}]}
    assert raw["summary"]["total_tokens"] == 20
    # Progress counts first-look coverage while both looks are in flight.
    assert all("discovery_pass" not in event for event in progress)
    assert progress[-1]["completed_units"] == 1 and progress[-1]["active_paths"] == []


def test_either_look_covers_a_unit_and_each_failed_look_is_reported(monkeypatch):
    failing = {("app0.py", True), ("app1.py", False), ("app3.py", False), ("app3.py", True)}

    async def send(connection, credentials, request, **kwargs):
        path = json.loads(request.messages[0].content)["assigned_units"][0]["path"]
        if (path, second(request)) in failing:
            raise InferenceError("budget" if path == "app1.py" else "auth", "Fixture failure",
                                 consumption_unknown=False)
        response = final(request)
        if second(request):
            response.output["findings"] = [draft_finding(request)]
        return response

    monkeypatch.setattr(gateway, "send", send)
    value, outcomes = plan(4), []
    status, raw, candidates = execution.execute(
        None, {}, value, engine.prepare_batches(value, CONNECTION, PARALLEL, {}), {},
        on_outcome=lambda key, outcome, discovery: outcomes.append(
            (key, outcome.get("error", outcome["status"]), discovery)))
    assert status == "partial"
    assert sorted(outcomes) == [("unit-0", "auth", 2), ("unit-0", "completed", 1), ("unit-1", "budget", 1),
                                ("unit-1", "completed", 2), ("unit-2", "completed", 1), ("unit-2", "completed", 2),
                                ("unit-3", "auth", 1), ("unit-3", "auth", 2)]
    coverage = raw["manifest"]["coverage"]
    # A completed second look covers a unit whose first look failed; a unit with both looks failed stays failed.
    assert [row["path"] for row in coverage["completed"]] == ["app0.py", "app1.py", "app2.py"]
    assert [row["path"] for row in coverage["failed"]] == ["app3.py"]
    assert [item["path"] for item in candidates] == ["app1.py", "app2.py"]
    assert {unit["key"]: unit["status"] for unit in raw["units"]} == {
        "unit-0": "completed", "unit-1": "completed", "unit-2": "completed", "unit-3": "failed"}
    # The adopted second-look candidate of app1.py counts as added.
    assert raw["second_pass"]["status"] == "partial" and raw["second_pass"]["added_candidates"] == 2
    assert raw["second_pass"]["units"] == [
        {"key": "unit-0", "path": "app0.py", "status": "failed", "error": "auth"},
        {"key": "unit-1", "path": "app1.py", "status": "completed", "first_look_error": "budget"},
        {"key": "unit-2", "path": "app2.py", "status": "completed"}]
    assert [(row["path"], row["message"]) for row in raw["errors"]] == [
        ("app3.py", "auth"), ("app0.py", "second_pass_auth"), ("app1.py", "first_look_budget")]
    assert raw["summary"]["budget_exceeded"] is True


def test_an_adopted_second_look_leaves_the_second_pass_partial(monkeypatch):
    async def send(connection, credentials, request, **kwargs):
        if not second(request):
            raise InferenceError("timeout", "Dispatched request timed out", consumption_unknown=True)
        response = final(request)
        response.output["findings"] = [draft_finding(request)]
        return response

    monkeypatch.setattr(gateway, "send", send)
    status, raw, candidates = engine.run(None, {}, plan(), CONNECTION, PARALLEL, {})
    assert status == "partial" and len(candidates) == 1
    assert [row["path"] for row in raw["manifest"]["coverage"]["completed"]] == ["app0.py"]
    assert raw["second_pass"] == {"status": "partial", "added_candidates": 1, "selection": "parallel", "units": [
        {"key": "unit-0", "path": "app0.py", "status": "completed", "first_look_error": "timeout"}]}
    assert raw["errors"] == [{"path": "app0.py", "message": "first_look_timeout"}]
    assert raw["summary"]["total_tokens"] is None


def test_resumed_parallel_run_replays_both_looks_without_dispatch(repo, monkeypatch):
    commit(repo, {"app.py": "value = 0\n"})
    calls = []

    async def send(connection, credentials, request, **kwargs):
        calls.append(request)
        response = final(request)
        response.output["findings"] = [draft_finding(request, content="Second" if second(request) else "First")]
        return response

    monkeypatch.setattr(gateway, "send", send)
    with History(repo) as history:
        run_id = history.begin("review", "fixture", {})
        first = engine.run(None, {}, plan(2), CONNECTION, PARALLEL, {},
                           session=Session(CONNECTION, {}, history=history, run_id=run_id))
        assert len(history.attempts(run_id)) == 4
    with History(repo) as history:
        resumed = engine.run(None, {}, plan(2), CONNECTION, PARALLEL, {},
                             session=Session(CONNECTION, {}, history=history, run_id=run_id))
    assert len(calls) == 4 and first == resumed
    assert len({request.session_id for request in calls}) == 4
    assert first[0] == "completed" and first[1]["second_pass"]["added_candidates"] == 2 and len(first[2]) == 4


def test_parallel_is_a_validated_setting_cli_choice_and_run_policy():
    from mortis_engine.cli import review

    assert RepoSettings(second_pass="parallel").second_pass == "parallel"
    assert run_policy.new_run(second_pass="parallel")["second_pass"] == "parallel"
    assert run_policy.new_run(second_pass="parallel", compares=True)["second_pass"] == "parallel"
    with pytest.raises(ValueError):
        run_policy.new_run(second_pass="concurrent")
    parser = argparse.ArgumentParser()
    review.add_parser(parser.add_subparsers())
    assert parser.parse_args(["review", "--second-pass=parallel"]).second_pass == "parallel"


def test_parallel_selection_survives_resume(repo, monkeypatch):
    from mortis_engine.review import service

    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append(options["second_pass"])
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict,
                               overrides={"second_pass": "parallel"})
    with History(repo) as history:
        run_id = history.list()[0]["id"]
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == ["parallel", "parallel"]


@pytest.mark.parametrize("concurrency", [1, 2])
def test_first_looks_claim_the_token_budget_before_second_looks(monkeypatch, concurrency):
    value = plan(2)
    prepared = engine.prepare_batches(value, CONNECTION, PARALLEL, {})
    # Room for one second look before the last first look, which an interleaved queue would take.
    look = max(gateway.reservation(CONNECTION, item.request) + item.request.max_output_tokens
               for item in map(engine.second_look, prepared))
    keys = []

    async def send(connection, credentials, request, **kwargs):
        keys.append(json.loads(request.messages[0].content)["task_key"])
        return final(request, tokens=1000)

    monkeypatch.setattr(gateway, "send", send)
    options = {**PARALLEL, "concurrency": concurrency, "token_budget": look + 1000}
    status, raw, _ = engine.run(None, {}, value, CONNECTION, options, {})
    assert status == "partial" and sorted(keys) == sorted(batch.key for batch in prepared)
    assert [row["path"] for row in raw["manifest"]["coverage"]["completed"]] == ["app0.py", "app1.py"]
    assert raw["second_pass"]["status"] == "partial"
    assert [row["message"] for row in raw["errors"]] == ["second_pass_budget", "second_pass_budget"]
