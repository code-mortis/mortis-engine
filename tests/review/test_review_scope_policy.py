"""New runs report verified low-severity review issues; saved runs keep the scope they started with."""

import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import assessment_policy, engine, policy, service

from .git_helpers import commit
from .test_execution import CONNECTION

OPTIONS = {"review_sensitivity": "balanced", "review_mode": "commits"}
SCOPED = {**OPTIONS, "_review_scope_policy": policy.REVIEW_SCOPE_POLICY}


def test_reporting_policy_admits_low_severity_issues_only_with_the_marker():
    assert policy.EXCLUDED in policy.instructions(OPTIONS)
    scoped = policy.instructions(SCOPED)
    assert policy.SCOPE_EXCLUDED in scoped and policy.EXCLUDED not in scoped
    assert "style, formatting" in scoped and "preference" not in scoped
    # Legacy assessment bars keep their original exclusion.
    assert policy.EXCLUDED in policy.instructions(SCOPED, legacy=True)
    # Discovery defers the evidence bar, and the exclusion, to assessment.
    assert policy.instructions(SCOPED, discovery=True) == policy.instructions(OPTIONS, discovery=True)
    with pytest.raises(ValueError, match="review scope policy is unsupported"):
        policy.instructions({**OPTIONS, "_review_scope_policy": "review-scope/v99"})


def test_broad_bar_applies_to_runtime_defects_only_with_the_marker():
    broad = {**OPTIONS, "review_sensitivity": "broad"}
    assert policy.POLICIES["broad"].count(policy.BROAD_BAR) == 1
    for discovery in (False, True):
        plain = policy.instructions(broad, discovery=discovery)
        scoped = policy.instructions({**SCOPED, "review_sensitivity": "broad"}, discovery=discovery)
        assert policy.BROAD_BAR in plain and policy.SCOPE_BROAD_BAR not in plain
        assert policy.SCOPE_BROAD_BAR in scoped and policy.BROAD_BAR not in scoped
    assert policy.BROAD_BAR in policy.instructions({**SCOPED, "review_sensitivity": "broad"}, legacy=True)


def test_assessment_confirms_verified_low_severity_issues_only_with_the_marker():
    context = {}
    plain = assessment_policy.instructions(OPTIONS, context)
    scoped = assessment_policy.instructions(SCOPED, context)
    assert assessment_policy._SCOPE_CONFIRM not in plain
    assert scoped.count(assessment_policy._SCOPE_CONFIRM) == 1
    assert assessment_policy._PREFERENCE_REJECT in plain
    assert assessment_policy._SCOPE_REJECT in scoped and "preference-only" not in scoped
    legacy = assessment_policy.instructions(SCOPED, context, version=assessment_policy.LEGACY_ASSESSMENT_POLICY)
    assert assessment_policy._SCOPE_CONFIRM not in legacy


def test_discovery_prompt_replaces_the_style_exclusion():
    assert engine.INSTRUCTIONS.count(engine.STYLE_SENTENCE) == 1
    assert engine.SCOPE_SENTENCE not in engine.INSTRUCTIONS


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_the_saved_review_scope(repo, tmp_path_factory, monkeypatch, saved_policy):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("review-scope-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(engine, "run", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt))
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["review_scope_policy"] == policy.REVIEW_SCOPE_POLICY
        if saved_policy != "current":
            # Runs saved before this policy have no marker.
            del saved["review_scope_policy"]
            if saved_policy != "absent":
                saved["review_scope_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))

    if saved_policy == "unsupported/v99":
        with pytest.raises(ValueError, match="review scope policy is unsupported"):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
        return
    prepared = []
    original = engine.prepare_batches

    def capture(*args, **kwargs):
        prepared.extend(original(*args, **kwargs))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "prepare_batches", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    batch, = prepared
    scoped = saved_policy == "current"
    assert (engine.SCOPE_SENTENCE in batch.request.instructions) == scoped
    assert (engine.STYLE_SENTENCE in batch.request.instructions) != scoped


def test_new_low_noise_run_keeps_the_original_scope(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("review-scope-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    prepared = []
    original = engine.prepare_batches

    def capture(*args, **kwargs):
        prepared.extend(original(*args, **kwargs))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "prepare_batches", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict,
                               overrides={"review_sensitivity": "low_noise"})
    with History(repo) as history:
        assert json.loads(history.row(history.list()[0]["id"])["plan"])["review_scope_policy"] is None
    batch, = prepared
    assert engine.STYLE_SENTENCE in batch.request.instructions
    assert engine.SCOPE_SENTENCE not in batch.request.instructions
