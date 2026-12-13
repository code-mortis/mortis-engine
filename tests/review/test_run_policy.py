"""New runs take their policies from one definition, which hosts use too."""

import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import (
    assessment,
    assessment_policy,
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
    assert options["second_pass"] == "candidates"
    assert planning.supports_test_evidence(options) and planning.reviews_tests(options)
    assert policy.review_scope(options) and assessment.history_context_policy(options)
    assert workflows.assessment_order_policy(options)
    planning.affected_caller_policy(options)
    assert assessment_policy.check(options["_assessment_policy"]) == assessment_policy.ASSESSMENT_POLICY
    assert options["_prompt_version"] == engine.PROMPT_VERSION
    # A marker downgraded to None would also pass the resume checks above.
    assert all(value is not None for value in options.values())


@pytest.mark.parametrize("arguments", [{"review_sensitivity": "low-noise"}, {"second_pass": "candidate"}])
def test_new_run_rejects_values_outside_the_settings(arguments):
    with pytest.raises(ValueError):
        run_policy.new_run(**arguments)


@pytest.mark.parametrize("arguments,scope,second_pass", [
    ({"review_sensitivity": "low_noise"}, None, "candidates"),
    ({"review_sensitivity": "broad"}, policy.REVIEW_SCOPE_POLICY, "candidates"),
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
