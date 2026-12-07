"""Saved runs keep the test target policy they started with; tests are never executed."""

import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import comparison, planning, review_commits, review_local, service

from .git_helpers import commit, git
from .test_incremental import connection as connection
from .test_incremental import paths
from .test_incremental import provider as provider

TEST_PATH = "tests/test_app.py"


@pytest.fixture
def tests_repo(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("test-target-state")))
    commit(repo, {"app.py": "value = 1\n", TEST_PATH: "assert True\n"})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"app.py": "value = 2\n", TEST_PATH: "assert value == 2\n"})
    return repo


def legacy_planning(patch):
    """Plan and compare as releases before the test target policy did."""
    original = comparison.decide
    patch.setattr(planning, "reviews_tests", lambda options: False)
    patch.setattr(comparison, "decide", lambda snap, options, *args, **kwargs: original(
        snap, {key: value for key, value in options.items() if key != "_test_target_policy"}, *args, **kwargs))


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_saved_test_target_policy(tests_repo, provider, connection, monkeypatch, saved_policy):
    repo = tests_repo
    captured = []

    def interrupt(_repo, _env, plan, *_args, **_kwargs):
        captured.extend((unit.path, unit.key) for unit in plan.units)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        if saved_policy != "current":
            legacy_planning(patch)
        patch.setattr(service.engine, "run", interrupt)
        review_commits(repo, base="main", connection=connection, get_credentials=dict)

    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["test_target_policy"] == planning.TEST_TARGET_POLICY
        if saved_policy != "current":
            # Runs saved before this policy have no marker.
            del saved["test_target_policy"]
            if saved_policy != "absent":
                saved["test_target_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))

    if saved_policy not in {"current", "absent"}:
        with pytest.raises(ValueError, match="test target policy"):
            review_local(repo, connection=connection, get_credentials=dict, resume=run_id)
        return
    result = review_local(repo, connection=connection, get_credentials=dict, resume=run_id)
    assert result["status"] == "completed"
    assert [(unit["path"], unit["key"]) for unit in result["units"]] == captured
    assert (TEST_PATH in paths(result, "completed")) == (saved_policy == "current")


def test_incremental_review_does_not_reuse_a_baseline_without_test_targets(tests_repo, provider, connection,
                                                                          monkeypatch):
    repo = tests_repo
    overrides = {"incremental": True, "skip_unchanged": True}
    with monkeypatch.context() as patch:
        legacy_planning(patch)
        baseline = review_commits(repo, base="main", connection=connection, get_credentials=dict,
                                  overrides=overrides)
    assert paths(baseline, "completed") == ["app.py"]
    result = review_commits(repo, base="main", connection=connection, get_credentials=dict, overrides=overrides)
    assert result["comparison"]["reason"] == "incompatible_baseline"
    assert sorted(paths(result, "completed")) == ["app.py", TEST_PATH]
    assert paths(result, "reused") == []
