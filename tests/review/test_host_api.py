"""A host runs the Engine workflows on its own session, cancels them and adds its own inputs."""

import asyncio
import json

import pytest

from mortis_engine import workflow
from mortis_engine.review import planning, run_policy, source, verification, workflows
from mortis_engine.review.errors import Cancelled
from mortis_engine.review.settings import RepoSettings
from mortis_engine.schemas import Response, Usage

from .git_helpers import commit, git
from .test_workflows import Session as FakeSession
from .test_workflows import candidate, report


class HostSession(workflow.Session):
    """A host dispatches each request on its own durable tasks; the Engine builds and validates it."""

    def __init__(self, outputs):
        super().__init__({"options": {}}, {})
        self.outputs, self.sent = list(outputs), []

    async def send(self, stage, key, request, *, client, timeout_at, token_budget, stopped, accept):
        self.sent.append((stage, key, request))
        return accept(Response(output=self.outputs.pop(0), usage=Usage(total_tokens=1)))


def stop():
    raise Cancelled("The host cancelled the job.")


def test_a_host_session_overrides_only_the_dispatch_of_a_request(repo):
    sha = commit(repo, {"README.md": "Library for math\n"})
    session = HostSession([{"background": ""}, {"background": "A math library.", "project_summary": "Math."}])
    schema = {"type": "object", "properties": {"background": {"type": "string"}, "project_summary": {"type": "string"}}}

    def validate(value):
        if not value.get("background"):
            raise ValueError("empty")
        return value

    with source.local_repository(repo) as (isolated, env):
        result = asyncio.run(workflows.generate_background(
            isolated, env, sha, RepoSettings().model_dump(), session, instructions="Host instructions.",
            schema=schema, validate=validate, evidence={"paths": ["README.md"], "sources": {"README.md": {"text": "x"}}}))
    assert result == {"background": "A math library.", "project_summary": "Math."}
    # The Engine keeps the repair attempt, the request text and the strict schema.
    assert [(stage, key) for stage, key, _ in session.sent] == [("background", sha), ("background", sha + ":repair")]
    request = session.sent[0][2]
    assert request.instructions == "Host instructions."
    assert json.loads(request.messages[0].content)["sources"] == {"README.md": {"text": "x"}}
    assert request.output_schema["required"] == ["background", "project_summary"]


def test_cancellation_reaches_the_caller_and_is_not_a_failed_row(repo):
    base = commit(repo, {"app.py": "def inverse(value):\n    return value\n"})
    head = commit(repo, {"app.py": "def inverse(value):\n    return 1 / value\n"})
    options = RepoSettings().model_dump()
    original = {"head_sha": base, "findings": [{**candidate(base), "id": "finding-1"}]}
    with source.local_repository(repo) as (isolated, env):
        # From the stop callback, while the Engine reads source.
        for call in (
            lambda: workflows.verify(isolated, env, original, head, options, FakeSession(None), stopped=stop),
            lambda: workflows.postprocess(isolated, env, report(base, head), options, FakeSession(None), stopped=stop),
            lambda: workflows.generate_summary(isolated, env, report(base, head), options, FakeSession(None), stopped=stop),
            lambda: workflows.generate_background(isolated, env, head, options, FakeSession(None), stopped=stop),
            # From the session, while a request is in flight.
            lambda: workflows.verify(isolated, env, original, head, options, FakeSession(lambda *_: stop())),
            lambda: workflows.postprocess(isolated, env, report(base, head), options, FakeSession(lambda *_: stop())),
        ):
            with pytest.raises(Cancelled):
                asyncio.run(call())


def test_a_summary_that_still_describes_the_change_is_kept_word_for_word(repo):
    base = commit(repo, {"app.py": "def inverse(value):\n    return value\n"})
    head = commit(repo, {"app.py": "def inverse(value):\n    return 1 / value\n"})
    previous = {"narrative": "Changes inverse", "groups": []}
    session = FakeSession(lambda stage, context: {"narrative": "Rewritten text", "groups": [], "unchanged": True})
    with source.local_repository(repo) as (isolated, env):
        kept = asyncio.run(workflows.generate_summary(isolated, env, report(base, head), RepoSettings().model_dump(),
                                                      session, previous=previous, previous_paths=["app.py"]))
        stage, request = session.calls[0]
        assert request["context"]["previous_summary"] == previous and "unchanged" in request["schema"]["properties"]
        assert kept["result"]["narrative"] == "Changes inverse"
        # A path outside the earlier scope is a change that the earlier summary never described.
        session = FakeSession(lambda stage, context: {"narrative": "New text", "groups": []})
        fresh = asyncio.run(workflows.generate_summary(isolated, env, report(base, head), RepoSettings().model_dump(),
                                                       session, previous=previous, previous_paths=["other.py"]))
    assert "previous_summary" not in session.calls[0][1]["context"]
    assert "unchanged" not in session.calls[0][1]["schema"]["properties"]
    assert fresh["result"]["narrative"] == "New text"


def test_a_new_run_asks_for_verification_in_the_configured_language(repo):
    base = commit(repo, {"app.py": "def inverse(value):\n    return value\n"})
    head = commit(repo, {"app.py": "def inverse(value):\n    return 1 / value\n"})
    assert run_policy.new_run()["_verification_language_policy"] == verification.LANGUAGE_POLICY
    with source.local_repository(repo) as (isolated, env):
        for marker, expected in ((verification.LANGUAGE_POLICY, True), (None, False)):
            options = {**RepoSettings(language="Spanish").model_dump(), "_verification_language_policy": marker}
            _, instructions = workflows._verification_context(isolated, env, candidate(base), base, head, options)
            assert instructions.endswith("\nLanguage: Spanish") is expected


def test_a_host_supplies_rules_instructions_and_one_file_per_batch(repo):
    base = commit(repo, {"a.py": "a = 1\n", "b.py": "b = 1\n", "rules/rule.json": json.dumps(
        {"rules": [{"path": "**/*.py", "rule": "Project rule."}]})})
    head = commit(repo, {"a.py": "a = 2\n", "b.py": "b = 2\n"})
    options = RepoSettings().model_dump()
    with source.local_repository(repo) as (isolated, env):
        merge_base = git(repo, "merge-base", base, head)
        plan = planning.plan_review(isolated, env, base, head, merge_base, options, lambda: False)
        assert len(plan.batches) == 1
        trusted = planning.plan_review(isolated, env, base, head, merge_base,
                                       {**options, "_trusted_rule_path": "rules/rule.json"}, lambda: False)
        assert all(unit.rule == "Project rule." for unit in trusted.units)
        assert trusted.rules["inputs"][0]["path"] == "rules/rule.json" and trusted.rules_digest != plan.rules_digest
        rules = {**plan.rules, "digest": "host-digest"}
        hosted = planning.plan_review(isolated, env, base, head, merge_base, options, lambda: False, rules=rules,
                                      instructions_for=lambda path: "Host rule for " + path, batch_by_file=True)
    assert [[unit.path for unit in batch] for batch in hosted.batches] == [["a.py"], ["b.py"]]
    assert [unit.rule for unit in hosted.units] == ["Host rule for a.py", "Host rule for b.py"]
    assert hosted.rules_digest == "host-digest"


def test_background_truncation_leaves_the_host_evidence_unchanged(repo):
    from mortis_engine.review import background

    # Saved background runs replay this exact text; a change makes their request digest differ.
    assert background.INSTRUCTIONS.endswith("Return only the requested background result.")
    sha = commit(repo, {"README.md": "Library\n"})
    evidence = {"paths": [f"dir/{number:05}.py" for number in range(6000)], "tree_truncated": False,
                "sources": {"README.md": {"text": "x"}}}
    original = json.loads(json.dumps(evidence))
    session = HostSession([{"background": "One."}, {"background": "Two."}])
    with source.local_repository(repo) as (isolated, env):
        for _ in range(2):
            asyncio.run(workflows.generate_background(isolated, env, sha, RepoSettings().model_dump(), session,
                                                      evidence=evidence))
    assert evidence == original
    sent = [json.loads(request.messages[0].content) for _, _, request in session.sent]
    assert sent[0] == sent[1] and sent[0]["tree_truncated"] is True
