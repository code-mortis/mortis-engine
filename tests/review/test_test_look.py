"""The test-coverage look adds candidates to covered units, and assessment judges them as coverage claims."""

import argparse
import asyncio
import json
from dataclasses import replace

import pytest

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.llm_http import InferenceError
from mortis_engine.review import assessment_policy, engine, execution, run_policy, service
from mortis_engine.review.settings import RepoSettings
from mortis_engine.schemas import Usage

from .git_helpers import commit
from .test_execution import CONNECTION, OPTIONS, draft_finding, final, plan

LOOK = {**OPTIONS, "test_look": True, "_test_look_policy": engine.TEST_LOOK_POLICY, "concurrency": 1}


@pytest.fixture(autouse=True)
def isolated_state(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("test-look-state")))


def task_key(request):
    return json.loads(request.messages[0].content)["task_key"]


def is_test_look(request):
    return task_key(request).endswith(":look:tests")


@pytest.mark.parametrize("arguments,expected", [
    ({}, True), ({"test_look": False}, False), ({"compares": True}, False),
    ({"compares": True, "test_look": True}, True)])
def test_new_run_resolves_the_test_look(arguments, expected):
    options = run_policy.new_run(**arguments)
    assert options["test_look"] is expected and options["_test_look_policy"] == "test-look/v1"


@pytest.mark.parametrize("value", ["yes", 1])
def test_the_setting_and_new_run_reject_non_booleans(value):
    with pytest.raises(ValueError):
        RepoSettings.model_validate({"test_look": value})
    with pytest.raises(ValueError):
        run_policy.new_run(test_look=value)
    assert RepoSettings().test_look is None


def test_cli_flag_sets_the_override():
    from mortis_engine.cli import review

    parser = argparse.ArgumentParser()
    review.add_parser(parser.add_subparsers())
    assert parser.parse_args(["review", "--test-look"]).test_look is True
    assert parser.parse_args(["review", "--no-test-look"]).test_look is False
    assert parser.parse_args(["review"]).test_look is None


def test_an_unknown_test_look_policy_fails_closed():
    with pytest.raises(ValueError, match="test look policy"):
        engine.test_look_policy({"_test_look_policy": "test-look/v2"})
    assert engine.test_look_policy({}) is False


def test_test_look_batch_is_the_first_request_with_its_own_task_and_one_round():
    batch, = engine.prepare_batches(plan(), CONNECTION, LOOK, {})
    look = engine.test_look(batch)
    first, other = (json.loads(item.request.messages[0].content) for item in (batch, look))
    assert look.key == other.pop("task_key") == batch.key + ":look:tests"
    assert look.discovery_pass == engine.TEST_LOOK_PASS and look.source_rounds == 1
    assert first.pop("remaining_source_rounds") == 2 and other.pop("remaining_source_rounds") == 1
    first.pop("task_key")
    assert first == other
    assert look.request.instructions == batch.request.instructions + engine.TEST_LOOK_INSTRUCTIONS
    assert look.request.effort == batch.request.effort == "medium" and look.request.tools == batch.request.tools
    assert look.request.session_id == look.key
    assert look.request.output_schema["properties"]["task_key"]["enum"] == [look.key]


def test_test_look_covers_only_changed_units_and_keeps_the_others_as_context():
    value = plan(3)
    value.batches = [value.units]
    batch, = engine.prepare_batches(value, CONNECTION, LOOK, {})
    first = json.loads(batch.request.messages[0].content)["assigned_units"]
    mixed = replace(batch, units=[batch.units[0], replace(batch.units[1], caller_only=True),
                                  replace(batch.units[2], source_only=True)])
    look = engine.test_look(mixed)
    payload = json.loads(look.request.messages[0].content)
    assert [unit.key for unit in look.units] == [unit["key"] for unit in payload["assigned_units"]] == ["unit-0"]
    assert payload["context_units"] == first[1:]
    assert look.request.output_schema["properties"]["completed_units"]["items"]["enum"] == ["unit-0"]
    # A batch without a changed unit, and any batch of a full-tree review, gets no test look.
    assert engine.test_look(replace(mixed, units=mixed.units[1:])) is None
    assert engine.test_look(replace(batch, options={**batch.options, "review_mode": "all"})) is None
    assert "context_units" not in json.loads(engine.test_look(batch).request.messages[0].content)


@pytest.mark.parametrize("case", ["caller_only", "all"])
def test_no_qualifying_batch_leaves_the_test_look_skipped(monkeypatch, case):
    keys = []

    async def send(connection, credentials, request, **kwargs):
        keys.append(task_key(request))
        return final(request)

    monkeypatch.setattr(gateway, "send", send)
    value = plan()
    options = {**LOOK, "review_mode": "all"} if case == "all" else LOOK
    prepared = engine.prepare_batches(value, CONNECTION, options, {})
    if case == "caller_only":
        prepared = [replace(batch, units=[replace(unit, caller_only=True) for unit in batch.units])
                    for batch in prepared]
    status, raw, _ = execution.execute(None, {}, value, prepared, {})
    assert status == "completed" and keys == [prepared[0].key]
    assert raw["test_look"] == {"status": "skipped", "units": [], "added_candidates": 0}


def test_test_look_repair_has_no_source_round_left_and_its_findings_are_testing(monkeypatch):
    calls = []

    async def send(connection, credentials, request, **kwargs):
        calls.append(request)
        response = final(request)
        if is_test_look(request):
            if sum(map(is_test_look, calls)) == 1:
                response.output["completed_units"] = []
            else:
                response.output["findings"] = [draft_finding(request, content="No test covers the clamp")]
        return response

    monkeypatch.setattr(gateway, "send", send)
    status, raw, candidates = engine.run(None, {}, plan(), CONNECTION, LOOK, {})
    repair = [request for request in calls if is_test_look(request)][1]
    # The first look at medium effort keeps two rounds; the test look's one round went to the repair.
    assert json.loads(repair.messages[-1].content)["remaining_source_rounds"] == 0 and repair.tools == []
    assert status == "completed" and [(item["content"], item["category"]) for item in candidates] == [
        ("No test covers the clamp", "test-coverage")]
    assert raw["test_look"] == {"status": "completed", "added_candidates": 1,
                                "units": [{"key": "unit-0", "path": "app0.py", "status": "completed"}]}


@pytest.mark.parametrize("mode", ["parallel", "candidates"])
def test_test_looks_take_slots_after_first_and_second_looks(monkeypatch, mode):
    keys, outcomes = [], []

    async def send(connection, credentials, request, **kwargs):
        keys.append(task_key(request))
        response = final(request)
        response.output["findings"] = [draft_finding(request)]
        return response

    monkeypatch.setattr(gateway, "send", send)
    value = plan(2)
    prepared = engine.prepare_batches(value, CONNECTION, {**LOOK, "second_pass": mode}, {})
    status, raw, _ = execution.execute(None, {}, value, prepared, {},
                                       on_outcome=lambda key, outcome, discovery: outcomes.append((key, discovery)))
    first = [batch.key for batch in prepared]
    if mode == "parallel":
        expected = [*first, *(key + ":look:2" for key in first), *(key + ":look:tests" for key in first)]
    else:
        # The sequential second pass waits for the first pass, which the test looks join.
        expected = [*first, *(key + ":look:tests" for key in first), *(key + ":discovery:2" for key in first)]
    assert status == "completed" and keys == expected
    assert sorted(outcomes) == [(f"unit-{i}", look) for i in range(2) for look in (1, 2, 3)]
    # Each look returned the same draft: exact repeats are not added again.
    assert raw["test_look"]["added_candidates"] == 0 and raw["summary"]["findings"] == 2


def test_test_look_never_covers_a_unit_and_a_failed_look_makes_the_run_partial(monkeypatch):
    async def send(connection, credentials, request, **kwargs):
        path = json.loads(request.messages[0].content)["assigned_units"][0]["path"]
        if path == "app0.py" and not is_test_look(request):
            raise InferenceError("auth", "Fixture failure", consumption_unknown=False)
        if path == "app2.py" and is_test_look(request):
            raise InferenceError("budget", "Fixture failure", consumption_unknown=False)
        response = final(request)
        if is_test_look(request):
            response.output["findings"] = [draft_finding(request, content="Missing test")]
        return response

    monkeypatch.setattr(gateway, "send", send)
    status, raw, candidates = engine.run(None, {}, plan(3), CONNECTION, LOOK, {})
    assert status == "partial"
    assert [row["path"] for row in raw["manifest"]["coverage"]["completed"]] == ["app1.py", "app2.py"]
    assert [row["path"] for row in raw["manifest"]["coverage"]["failed"]] == ["app0.py"]
    # The completed test look of app0.py adds nothing: no other look covered the unit.
    assert [(item["path"], item["category"]) for item in candidates] == [("app1.py", "test-coverage")]
    assert raw["test_look"] == {"status": "partial", "added_candidates": 1, "units": [
        {"key": "unit-1", "path": "app1.py", "status": "completed"},
        {"key": "unit-2", "path": "app2.py", "status": "failed", "error": "budget"}]}
    assert [(row["path"], row["message"]) for row in raw["errors"]] == [
        ("app0.py", "auth"), ("app2.py", "test_look_budget")]
    assert raw["summary"]["budget_exceeded"] is True


def test_an_output_limit_drops_the_test_look_instead_of_splitting_it(monkeypatch):
    value = plan(2)
    value.batches = [value.units]
    keys = []

    async def send(connection, credentials, request, **kwargs):
        keys.append(task_key(request))
        if is_test_look(request):
            raise InferenceError("output_limit", "Too long", consumption_unknown=False, usage=Usage(total_tokens=5))
        return final(request)

    monkeypatch.setattr(gateway, "send", send)
    status, raw, _ = engine.run(None, {}, value, CONNECTION, LOOK, {})
    assert status == "partial" and len(keys) == 2 and keys[1].endswith(":look:tests")
    assert {row["message"] for row in raw["errors"]} == {"test_look_output_limit"}
    assert raw["manifest"]["coverage"]["failed"] == []


def test_runs_without_the_marker_or_option_have_no_test_look(monkeypatch):
    keys = []

    async def send(connection, credentials, request, **kwargs):
        keys.append(task_key(request))
        return final(request)

    monkeypatch.setattr(gateway, "send", send)
    for options in ({**LOOK, "_test_look_policy": None}, {**LOOK, "test_look": False}):
        status, raw, _ = engine.run(None, {}, plan(), CONNECTION, options, {})
        assert status == "completed" and "test_look" not in raw
    assert not any(key.endswith(":look:tests") for key in keys)


def test_assessment_rule_applies_only_to_test_look_candidates_of_marked_runs():
    options = {**run_policy.new_run(), "language": "English"}
    coverage = assessment_policy.instructions(options, {}, {"category": "test-coverage"})
    assert coverage.endswith(assessment_policy.TESTING_INSTRUCTIONS)
    assert "Correct behavior of the code under test is not counterevidence." in coverage
    other = assessment_policy.instructions(options, {}, {"category": "correctness"})
    # A model may call any finding "testing"; only the Engine-set category gets the rule.
    testing = assessment_policy.instructions(options, {}, {"category": "testing"})
    unmarked = assessment_policy.instructions({**options, "_test_look_policy": None}, {}, {"category": "test-coverage"})
    assert assessment_policy.TESTING_INSTRUCTIONS not in other and testing == unmarked == other
    with pytest.raises(ValueError, match="test look policy"):
        assessment_policy.instructions({**options, "_test_look_policy": "test-look/v0"}, {}, {"category": "testing"})


@pytest.mark.parametrize("review_mode", ["commits", "all"])
def test_only_test_look_findings_carry_the_reserved_category(monkeypatch, review_mode):
    async def send(connection, credentials, request, **kwargs):
        response = final(request)
        response.output["findings"] = [
            draft_finding(request, content=f"Model category {category}") | {"category": category}
            for category in ("testing", "test-coverage")]
        if is_test_look(request):
            response.output["findings"] = [draft_finding(request, content="Untested clamp")]
        return response

    monkeypatch.setattr(gateway, "send", send)
    options = {**LOOK, "review_mode": review_mode}
    status, raw, candidates = engine.run(None, {}, plan(), CONNECTION, options, {})
    rule = {item["category"]: assessment_policy.TESTING_INSTRUCTIONS in assessment_policy.instructions(
        {**options, **run_policy.new_run()}, {}, item) for item in candidates}
    # The first look keeps "testing" and loses the reserved value; only a test-look finding carries it.
    if review_mode == "all":
        assert [item["category"] for item in candidates] == ["testing", "testing"]
        assert rule == {"testing": False} and raw["test_look"]["status"] == "skipped"
    else:
        assert [item["category"] for item in candidates] == ["testing", "testing", "test-coverage"]
        assert rule == {"testing": False, "test-coverage": True}
    unmarked = engine.run(None, {}, plan(), CONNECTION, {**options, "_test_look_policy": None}, {})[2]
    assert [item["category"] for item in unmarked] == ["testing", "test-coverage"]


def test_an_unknown_marker_stops_execution_even_with_the_look_off():
    value = plan()
    prepared = engine.prepare_batches(value, CONNECTION, {**LOOK, "test_look": False, "_test_look_policy": "x"}, {})
    with pytest.raises(ValueError, match="test look policy"):
        execution.execute(None, {}, value, prepared, {})


@pytest.mark.parametrize("token_budget", [None, 1_000_000])
def test_a_token_budget_holds_test_looks_until_first_looks_settle(monkeypatch, token_budget):
    events = []

    async def send(connection, credentials, request, **kwargs):
        look = "tests" if is_test_look(request) else "first"
        events.append(("start", look))
        await asyncio.sleep(0.05)
        events.append(("end", look))
        return final(request)

    monkeypatch.setattr(gateway, "send", send)
    options = {**LOOK, "concurrency": 2, "token_budget": token_budget}
    status, raw, _ = engine.run(None, {}, plan(), CONNECTION, options, {})
    assert status == "completed" and raw["test_look"]["status"] == "completed"
    if token_budget is None:
        # Without a budget a free slot takes the test look while the first look runs.
        assert events[:2] == [("start", "first"), ("start", "tests")]
    else:
        assert events == [("start", "first"), ("end", "first"), ("start", "tests"), ("end", "tests")]


def test_a_run_saved_without_the_marker_resumes_without_the_test_look(repo, monkeypatch):
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append((options["test_look"], options["_test_look_policy"],
                     engine.test_look_policy(options)
                     and assessment_policy.TESTING_INSTRUCTIONS in assessment_policy.instructions(
                         options, {}, {"category": engine.TEST_COVERAGE_CATEGORY})))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
    assert saved["test_look"] is True and saved["test_look_policy"] == engine.TEST_LOOK_POLICY
    for key in ("test_look", "test_look_policy"):
        saved.pop(key)

    def resume(plan_):
        with History(repo) as history, history.db:
            history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(plan_), run_id))
        with pytest.raises(KeyboardInterrupt):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)

    resume(saved)
    assert seen == [(True, engine.TEST_LOOK_POLICY, True), (False, None, False)]
    with pytest.raises(ValueError, match="test look policy"):
        resume({**saved, "test_look_policy": "test-look/v0"})
    assert len(seen) == 2
