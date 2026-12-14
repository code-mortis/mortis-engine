"""New runs take their policies from one definition, which hosts use too."""

import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import (
    assessment,
    assessment_policy,
    context_package,
    engine,
    planning,
    policy,
    run_policy,
    service,
    workflows,
)

from .git_helpers import commit
from .test_execution import CONNECTION


def test_new_run_returns_current_policies_that_pass_the_resume_checks():
    options = run_policy.new_run()
    assert options["second_pass"] == "parallel" and options["context_package"] is True
    assert options["_context_package_policy"] == context_package.POLICY == "context-package/v1"
    context_package.check_policy(options)
    assert planning.supports_test_evidence(options) and planning.reviews_tests(options)
    assert policy.review_scope(options) and assessment.history_context_policy(options)
    assert workflows.assessment_order_policy(options)
    planning.affected_caller_policy(options)
    assert assessment_policy.check(options["_assessment_policy"]) == assessment_policy.ASSESSMENT_POLICY
    assert options["_prompt_version"] == engine.PROMPT_VERSION
    # A marker downgraded to None would also pass the resume checks above.
    assert all(value is not None for value in options.values())


@pytest.mark.parametrize("arguments", [{"review_sensitivity": "low-noise"}, {"second_pass": "candidate"},
                                       {"context_package": "yes"}, {"context_package": 1}])
def test_new_run_rejects_values_outside_the_settings(arguments):
    with pytest.raises(ValueError):
        run_policy.new_run(**arguments)


@pytest.mark.parametrize("arguments,scope,second_pass", [
    ({"review_sensitivity": "low_noise"}, None, "parallel"),
    ({"review_sensitivity": "broad"}, policy.REVIEW_SCOPE_POLICY, "parallel"),
    ({"second_pass": "candidates"}, policy.REVIEW_SCOPE_POLICY, "candidates"),
    ({"compares": True}, policy.REVIEW_SCOPE_POLICY, False),
    ({"compares": True, "second_pass": "candidates"}, policy.REVIEW_SCOPE_POLICY, "candidates"),
    ({"second_pass": False}, policy.REVIEW_SCOPE_POLICY, False),
    ({"second_pass": True}, policy.REVIEW_SCOPE_POLICY, True),
    ({"review_sensitivity": "low_noise", "compares": True}, None, False),
    ({"review_sensitivity": "low_noise", "second_pass": True}, None, True),
])
def test_new_run_resolves_the_scope_and_the_second_pass(arguments, scope, second_pass):
    options = run_policy.new_run(**arguments)
    assert options["_review_scope_policy"] == scope
    assert options["second_pass"] == second_pass and type(options["second_pass"]) is type(second_pass)


def test_a_new_review_saves_the_policies_that_hosts_receive(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("run-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(engine, "run", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt))
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        saved = json.loads(history.row(history.list()[0]["id"])["plan"])
    expected = run_policy.new_run()
    # The saved plan names each option marker without its leading underscore.
    assert {key: saved[key.lstrip("_")] for key in expected} == expected


@pytest.mark.parametrize("arguments,expected", [
    ({}, True), ({"compares": True}, True), ({"context_package": False}, False),
    ({"context_package": False, "compares": True}, False), ({"context_package": True}, True)])
def test_new_run_resolves_the_context_package(arguments, expected):
    options = run_policy.new_run(**arguments)
    assert options["context_package"] is expected and options["_context_package_policy"] == context_package.POLICY


def test_an_unknown_context_package_policy_fails_closed(repo):
    with pytest.raises(ValueError, match="context package policy"):
        context_package.check_policy({"_context_package_policy": "context-package/v2"})
    # The builder checks it too, before it reads the repository.
    with pytest.raises(ValueError, match="context package policy"):
        context_package.builder(None, None, None, {"_context_package_policy": "other"}, {}, lambda: False)
    context_package.check_policy({})  # an unmarked run uses the first selection


def _saved_plan(repo):
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        return run_id, json.loads(history.row(run_id)["plan"])


@pytest.mark.parametrize("overrides,saved_keys,expected", [
    (None, {"second_pass": "parallel", "context_package": True}, ("parallel", True)),
    ({"second_pass": "candidates", "context_package": False}, {}, ("candidates", False)),
    ({"incremental": True}, {"second_pass": False, "context_package": True}, (False, True)),
])
def test_new_runs_save_the_resolved_defaults_and_resume_keeps_them(
        repo, tmp_path_factory, monkeypatch, overrides, saved_keys, expected):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("run-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append((options["second_pass"], options["context_package"], options["_context_package_policy"]))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict,
                               overrides=overrides)
    run_id, saved = _saved_plan(repo)
    # Only an Engine default is recorded; an explicit choice comes back from the saved overrides.
    assert {key: saved[key] for key in ("second_pass", "context_package") if key in saved} == saved_keys
    assert saved["context_package_policy"] == context_package.POLICY
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == [(*expected, context_package.POLICY)] * 2


def test_a_run_saved_before_the_defaults_resumes_without_them(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("run-policy-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    seen = []

    def capture(repo_, env, plan_, connection, options, credentials, **kwargs):
        seen.append((options["second_pass"], options["context_package"], options["_context_package_policy"]))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    run_id, saved = _saved_plan(repo)
    for key in ("second_pass", "context_package", "context_package_policy"):
        saved.pop(key)

    def resume(plan):
        with History(repo) as history, history.db:
            history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(plan), run_id))
        with pytest.raises(KeyboardInterrupt):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)

    resume(saved)
    assert seen[-1] == (False, False, None)
    with pytest.raises(ValueError, match="context package policy"):
        resume({**saved, "context_package_policy": "context-package/v0"})
    assert len(seen) == 2
