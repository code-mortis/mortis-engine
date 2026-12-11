import hashlib
import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import assessment, assessment_policy, engine, planning, service, workflows

from .git_helpers import commit
from .test_execution import CONNECTION

V1, V2 = assessment_policy.LEGACY_ASSESSMENT_POLICY, assessment_policy.ASSESSMENT_POLICY
# SHA-256 of the assessment instructions Engine 0.1.11 (v1) and 0.1.12 (v2) sent for each selection.
GOLDEN = {
    V1: {("low_noise", "commits"): "d0062e283765a2e2ef3b8c792952b2f8a95083a08308c5d924237626d2cfb6c5",
         ("low_noise", "all"): "afd4caf99b2f06ca159b2580e0488a65dbdd1f6a7409e4e939b9e17eff5808e7",
         ("balanced", "commits"): "ce1a8cace49faca87f0dd07fd54fa19d02f9b06e6dba1fcb83d94ce3a71e9250",
         ("balanced", "all"): "fbfebb1ef7efcb19e66b0caf9d5e60412b9a8f87213eecf902bdbdef607240c8",
         ("broad", "commits"): "418a149ae2751872a62c0815781b34963de8ff43d87962e29b06f0439401eded",
         ("broad", "all"): "ccd0ddb6f43aee7cc0f4804c03e4cec255455d8fc3086d894d4d9b7c7f856aa9"},
    V2: {("low_noise", "commits"): "14647213130b9bbaad226e972863ff998ea20ae3ceb1fb6f9759987556a2548b",
         ("low_noise", "all"): "0e8a6c98e44a19031e73b5b64b732cd2add6ff5a77006673e30d9e355e0812bd",
         ("balanced", "commits"): "d65af0d10fe890ecaf8711f9da3021609219ca9cba85b97741dc5a822dbe5281",
         ("balanced", "all"): "113bda455a190563f2a59beffe7091c65ac804bbe3b7708dd686bfa571231ddf",
         ("broad", "commits"): "ae6e0fc21707b3c0ebbb61725f53212cdc49d04753cd944031b24ad3c211ed58",
         ("broad", "all"): "12a9e0abf876f578f443c2e59f4fa1a0625bbb848ff7b1f5f9163e28c4f65970"},
}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize("version", [V1, V2])
@pytest.mark.parametrize("sensitivity", ["low_noise", "balanced", "broad"])
@pytest.mark.parametrize("mode", ["commits", "all"])
def test_each_policy_keeps_the_exact_released_instructions(version, sensitivity, mode):
    options = {"review_sensitivity": sensitivity, "review_mode": mode}
    assert digest(assessment_policy.instructions(options, {}, version=version)) == GOLDEN[version][sensitivity, mode]


def test_context_adds_attribution_and_deleted_file_guidance():
    options = {"review_sensitivity": "balanced"}
    context = {"attribution": {"version": 1, "affected_changes": [{"old_path": "a.py"}]}}
    text = assessment_policy.instructions(options, context, {"affected_triggers": ["a.py"]})
    assert text.startswith(assessment_policy.instructions(options, {}))
    assert assessment.ATTRIBUTION_INSTRUCTIONS in text and assessment.AFFECTED_CHANGE_INSTRUCTIONS in text
    assert assessment_policy.DELETED_FILE_INSTRUCTIONS in text


@pytest.mark.parametrize(("version", "sensitivity", "result", "refutes"), [
    (V2, "low_noise", {"verdict": "confirmed"}, True),
    (V2, "low_noise", {"verdict": "confirmed", "required_paths": ["a.py"]}, False),
    (V2, "low_noise", {"verdict": "confirmed", "required_base_paths": ["a.py"]}, False),
    (V2, "low_noise", {"verdict": "rejected"}, False),
    (V2, "low_noise", {"verdict": "uncertain"}, False),
    (V2, "balanced", {"verdict": "confirmed"}, False),
    (V2, "broad", {"verdict": "confirmed"}, False),
    (V1, "low_noise", {"verdict": "confirmed"}, False),
])
def test_refutation_applies_only_to_v2_low_noise_confirmations(version, sensitivity, result, refutes):
    suffix = assessment_policy.refutation({"review_sensitivity": sensitivity}, result, version=version)
    assert suffix == (assessment.REFUTE_INSTRUCTIONS if refutes else None)


def test_unknown_policy_and_prompt_versions_are_rejected():
    with pytest.raises(ValueError, match="assessment policy is unsupported"):
        assessment_policy.instructions({}, {}, version="mortis-assessment/v9")
    with pytest.raises(ValueError, match="assessment policy is unsupported"):
        assessment_policy.refutation({}, {"verdict": "confirmed"}, version="mortis-assessment/v9")
    with pytest.raises(ValueError, match="PR prompt version is unsupported"):
        assessment_policy.review_rule("app.py", prompt_version="mortis-pr-prompt/v9")


def test_review_rule_follows_the_prompt_version():
    assert assessment_policy.review_rule("app.py") == planning.system_rule("app.py")
    legacy = assessment_policy.review_rule("app.py", prompt_version="mortis-pr-prompt/v2")
    assert legacy == planning.system_rule("app.py", legacy=True)
    assert "Report only concrete introduced defects" in legacy
    assert assessment_policy.review_rule("app.py", full_tree=True) == planning.system_rule("app.py", full_tree=True)


@pytest.mark.parametrize(("saved", "expected"), [
    ({"_assessment_policy": V1}, V1),
    ({"_assessment_policy": V2}, V2),
    ({"_prompt_version": engine.PROMPT_VERSION}, V2),
    ({"_prompt_version": "mortis-pr-prompt/v2"}, V1),
    ({}, V1),
])
def test_saved_inputs_keep_the_policy_they_were_assessed_with(saved, expected):
    assert workflows.saved_assessment_policy(saved) == expected
    assert workflows.saved_assessment_policy({key[1:]: value for key, value in saved.items()}, prefix="") == expected


@pytest.mark.parametrize(("marker", "expected"), [("keep", V2), ("engine-0.1.12", V2), ("older", V1)])
def test_resume_keeps_the_saved_assessment_policy(repo, tmp_path_factory, monkeypatch, marker, expected):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("assessment-policy-state")))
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
        assert saved["assessment_policy"] == V2
        if marker != "keep":
            del saved["assessment_policy"]
        if marker == "older":
            del saved["prompt_version"]
        with history.db:
            history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))

    seen = []

    def resumed(_repo, _env, _plan, _connection, options, *args, **kwargs):
        seen.append(options["_assessment_policy"])
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", resumed)
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert seen == [expected]


def test_a_recurrence_reopens_a_resolved_finding_and_keeps_user_triage():
    assert assessment_policy.status_on_recurrence("resolved") == "open"
    assert [assessment_policy.status_on_recurrence(status) for status in ("open", "dismissed")] == ["open", "dismissed"]
