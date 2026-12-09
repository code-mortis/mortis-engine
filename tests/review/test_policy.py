import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import engine, policy, service

from .git_helpers import commit
from .test_execution import CONNECTION


def test_discovery_nominates_while_assessment_keeps_the_evidence_bar():
    options = {"review_sensitivity": "balanced", "review_mode": "commits"}
    assessment = policy.instructions(options)
    discovery = policy.instructions(options, discovery=True)
    assert "normal operation can produce" in assessment and "introduced by the change" in assessment
    assert "Speculation" in assessment
    assert "Report likely defects" in discovery and "normal operation" not in discovery
    assert "Security restrictions remain mandatory." in discovery
    assert discovery.startswith(assessment.split("Require")[0])
    assert "present at this revision" in policy.instructions({**options, "review_mode": "all"})
    # Legacy runs without a selected sensitivity keep their original, policy-free instructions.
    assert policy.instructions({}) == policy.instructions({}, discovery=True) == ""


def test_assessment_confirms_likely_defects_but_still_rejects_speculation():
    from mortis_engine.review import assessment

    text = assessment.INSTRUCTIONS
    assert "a specific interleaving does not need to be demonstrated" in text
    assert "no supplied counterevidence rules it out" in text
    assert "Missing context that could rebut the defect means uncertain" in text
    assert "Reject speculative future changes" in text and "disproven claims" in text


@pytest.mark.parametrize("legacy", [False, True])
def test_resume_keeps_the_saved_prompt_version(repo, tmp_path_factory, monkeypatch, legacy):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("prompt-version-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(engine, "run", interrupt)
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["prompt_version"] == engine.PROMPT_VERSION
        if legacy:
            # Runs saved before the marker began with the v2 prompt.
            del saved["prompt_version"]
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))

    prepared = []
    original = engine.prepare_batches

    def capture(*args, **kwargs):
        prepared.extend(original(*args, **kwargs))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "prepare_batches", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    batch, = prepared
    unit, = batch.units
    reporting = json.loads(batch.request.messages[0].content)["reporting_policy"]
    assert batch.prompt_version == ("mortis-pr-prompt/v2" if legacy else engine.PROMPT_VERSION)
    assert ("Report only concrete introduced defects" in unit.rule) == legacy
    current = engine.INSTRUCTIONS.replace(engine.STYLE_SENTENCE, engine.SCOPE_SENTENCE)
    assert batch.request.instructions.startswith(engine.V2_INSTRUCTIONS if legacy else current)
    assert ("a reachable trigger" in reporting) == legacy
    assert ("Report likely defects" in reporting) != legacy


def test_unknown_saved_prompt_version_is_rejected(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("prompt-version-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(engine, "run", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt))
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = {**json.loads(history.row(run_id)["plan"]), "prompt_version": "mortis-pr-prompt/v9"}
        with history.db:
            history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))
    with pytest.raises(ValueError, match="saved PR prompt version is unsupported"):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
