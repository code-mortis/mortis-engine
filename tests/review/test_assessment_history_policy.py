"""New runs supply each earlier assessment once; saved runs and hosts keep the repeated request form."""

import asyncio
import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import assessment, engine, service, source, workflows
from mortis_engine.review.settings import RepoSettings

from .git_helpers import commit
from .test_execution import CONNECTION
from .test_workflows import Session, candidate, decision, selected

MARKED = {"_assessment_history_policy": assessment.HISTORY_CONTEXT_POLICY}


def test_supplied_history_removes_only_exact_repeats():
    confirmed, other = {"verdict": "confirmed", "cause": "a"}, {"verdict": "confirmed", "cause": "b"}
    rejected = {"verdict": "rejected", "cause": "c"}
    supplied = {"finding": {"path": "app.py"}, "history": [
        {"id": "history_1", "assessment": confirmed, "snapshot": {"path": "app.py", "content": "x", "assessment": confirmed}},
        # A snapshot whose assessment differs from the established one is not a repeat.
        {"id": "history_2", "assessment": other, "snapshot": {"path": "app.py", "assessment": confirmed}},
        {"id": "history_3", "assessment": None, "snapshot": {"path": "app.py"}}],
        "prior_candidates": [
            {"id": "candidate-1", "snapshot": {"path": "app.py", "content": "x"}, "result": confirmed},
            {"id": "candidate-2", "snapshot": {"path": "app.py"}, "result": rejected},
            {"id": "candidate-3", "snapshot": {"path": "app.py"}, "result": None},
            # Equal assessment, but the finding does not hold this proposal text.
            {"id": "candidate-4", "snapshot": {"path": "app.py", "content": "x", "suggestion_code": "y"},
             "result": confirmed}]}
    before = json.dumps(supplied, sort_keys=True)
    result = assessment.supplied_history(supplied)
    assert json.dumps(supplied, sort_keys=True) == before
    assert result["history"][0]["snapshot"] == {"path": "app.py", "content": "x"}
    assert result["history"][0]["assessment"] == confirmed
    assert result["history"][1:] == supplied["history"][1:]
    assert [item["id"] for item in result["prior_candidates"]] == ["candidate-2", "candidate-3", "candidate-4"]
    assert result["finding"] == supplied["finding"]


def test_unknown_history_policy_fails_closed():
    assert assessment.history_context_policy({}) is False
    assert assessment.history_context_policy(MARKED) is True
    with pytest.raises(ValueError, match="assessment history policy is unsupported"):
        assessment.history_context_policy({"_assessment_history_policy": "single-history/v99"})


@pytest.mark.parametrize("marked", [True, False])
def test_second_candidate_request_supplies_the_first_assessment_once(repo, marked):
    base = commit(repo, {"app.py": "def inverse(value):\n    return value\n"})
    head = commit(repo, {"app.py": "def inverse(value):\n    return 1 / value\n"})
    # No suggestion: an unsupported suggestion would be blanked in the finding and keep the candidate distinct.
    first = {**candidate(head), "suggestion_code": ""}
    second = {**first, "content": "Negative values are not handled"}
    seen = []

    def respond(stage, context):
        if stage != "assessment":
            return {"narrative": "Changes inversion", "groups": []}
        seen.append(context)
        return decision(evidence=[selected(context)],
                        history_explanation="A different input class." if context["history"] else "")

    session = Session(respond)
    options = {**RepoSettings().model_dump(), **(MARKED if marked else {})}
    report = {"status": "completed", "base_sha": base, "head_sha": head, "findings": [first, second],
              "coverage": {"selected": [{"path": "app.py"}], "completed": [{"path": "app.py"}]}}
    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.postprocess(isolated, env, report, options, session))
    assert [row["result"]["verdict"] for row in result["candidates"]] == ["confirmed", "confirmed"]
    assert len(result["findings"]) == 2
    initial, later = seen
    assert initial["history"] == [] and initial["prior_candidates"] == []
    established, = later["history"]
    assert established["assessment"]["cause"] == "Division lacks guard"
    assert established["snapshot"]["content"] == "Zero crashes division"
    # The marked request holds the first assessment once; the unmarked request holds it three times.
    assert ("assessment" in established["snapshot"]) != marked
    assert (later["prior_candidates"] == []) == marked
    assert json.dumps(later).count("Division lacks guard") == (1 if marked else 3)


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_the_saved_assessment_history_policy(repo, tmp_path_factory, monkeypatch, saved_policy):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("history-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append(options["_assessment_history_policy"])
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["assessment_history_policy"] == assessment.HISTORY_CONTEXT_POLICY
        if saved_policy != "current":
            # Runs saved before this policy have no marker.
            del saved["assessment_history_policy"]
            if saved_policy != "absent":
                saved["assessment_history_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))
    if saved_policy == "unsupported/v99":
        with pytest.raises(ValueError, match="assessment history policy is unsupported"):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
        return
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == [assessment.HISTORY_CONTEXT_POLICY,
                    assessment.HISTORY_CONTEXT_POLICY if saved_policy == "current" else None]


def test_related_history_reports_connected_keys_without_changing_its_result():
    head = "a" * 40
    snapshot = {"path": "app.py", "existing_code": "run()", "source_sha": head}
    previous = {"findings": [
        {"id": "f1", "sha": head, "fingerprint": "x", "snapshot": {"path": "lib.py", "existing_code": "run()"},
         "assessment": {"evidence": [{"path": "util.py", "quote": "helper()"}]}},
        {"id": "f2", "sha": head, "fingerprint": "y", "snapshot": {"path": "other.py"}}],
        "prior_candidates": []}
    plain = assessment.related_history(None, None, head, snapshot, previous, lambda: False)
    keys = {("path", "seed")}
    assert assessment.related_history(None, None, head, snapshot, previous, lambda: False,
                                      connected_keys=keys) == plain
    assert [item["id"] for item in plain[0]] == ["f1"]
    assert keys == {("path", "seed"), ("path", "app.py"), ("path", "lib.py"), ("path", "util.py"),
                    ("anchor", "run()"), ("anchor", "helper()")}
