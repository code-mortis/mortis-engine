import copy
import subprocess

import pytest

from mortis_engine import findings
from mortis_engine.history import History
from mortis_engine.review.workflows import outcome


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=Mortis Test", "-c", "user.email=test@localhost",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-qb", "main")
    (path / "app.py").write_text("value = 1\n")
    git(path, "add", ".")
    git(path, "commit", "-qm", "fixture")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return path


REPORT = {
    "schema_version": "mortis.review/v1", "base_sha": "a" * 40, "head_sha": "b" * 40, "status": "completed",
    "workflow_status": "completed", "coverage": {"selected": [{"path": "app.py"}], "completed": [{"path": "app.py"}]},
    "errors": [], "stage_errors": [], "settings": {}, "candidates": [], "summary": {"status": "skipped"},
    "findings": [{"id": "current", "path": "app.py", "severity": "high", "status": "open", "content": "Bug"}],
    "history": [{"id": "earlier", "status": "open", "sha": "c" * 40,
                 "snapshot": {"id": "earlier", "path": "app.py", "severity": "low", "content": "Old"}}],
}


def test_export_carries_triage_decisions_into_the_imported_scope(repo, tmp_path, monkeypatch):
    with History(repo) as history:
        run = history.begin("review", "main...topic", {"comparison": {"strategy": "full"}, "connection": "x"})
        history.finish(run, REPORT)
        incomplete = history.begin("review", "main...topic", {})
        history.finish(incomplete, {"schema_version": "mortis.review/v1", "findings": []})
        with pytest.raises(ValueError, match="incomplete"):
            history.export_review(incomplete)
    findings.triage(repo, run_id=run, finding_id="earlier", state="dismissed", version=0, reason="Accepted")
    with History(repo) as history:
        exported = history.export_review(run)
    assert exported["plan"] == {"comparison": {"strategy": "full"}}
    assert exported["report"] == {key: value for key, value in REPORT.items() if key != "summary"}
    assert [(event["finding"], event["state"], event["version"]) for event in exported["triage"]] == [
        ("earlier", "dismissed", 1)]

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "next-state"))
    head = git(repo, "rev-parse", "HEAD")
    with History(repo) as history:
        for broken in ({**exported, "schema_version": "other"}, {**exported, "run_id": "../x"},
                       {**exported, "report": {**exported["report"], "errors": [float("nan")]}},
                       {**exported, "triage": [{**exported["triage"][0], "state": "fixed"}]},
                       {key: value for key, value in exported.items() if key != "triage"}):
            with pytest.raises(ValueError, match="Unsupported review export"):
                history.import_review(broken, base="main", head=head)
        history.import_review(exported, base="main", head=head)
        assert history.row(run)["scope"] == f"refs/heads/main...{head}"
    current = findings.list_findings(repo, run_id=run)["findings"]
    assert {item["id"]: (item["decision"], item["version"]) for item in current} == {
        "current": ("open", 0), "earlier": ("dismissed", 1)}


def test_outcome_lists_open_findings_full_coverage_and_verified_fixes():
    report = copy.deepcopy(REPORT)
    report["findings"].append({"id": "hidden", "severity": "high", "status": "dismissed"})
    report["history"] += [
        {"id": "hidden", "status": "open", "snapshot": {"severity": "high"}},
        {"id": "fixed", "status": "resolved", "snapshot": {}, "verification": {
            "status": "completed", "verdict": "fixed", "head_sha": "b" * 40, "original_sha": "d" * 40}},
    ]
    result = outcome(report)
    assert result["open_findings"] == [{"id": "current", "severity": "high"}, {"id": "earlier", "severity": "low"}]
    assert result["earlier_open_findings"] == [{**REPORT["history"][0]["snapshot"], "source_sha": "c" * 40}]
    assert result["fully_covered"] and result["verified_fixes"] == [{"id": "fixed", "source_sha": "d" * 40}]

    # An uncertain verdict alone leaves a fully covered review partial; its verified fixes still count.
    assert outcome({**report, "status": "partial", "workflow_status": "partial"})["verified_fixes"]
    for incomplete in ({"stage_errors": [{"stage": "summary"}]},
                       {"coverage": {**report["coverage"], "waived": [{"reason": "limit"}]}},
                       {"coverage": {**report["coverage"], "completed": []}},
                       {"affected_callers": {"status": "partial"}}):
        result = outcome({**report, **incomplete, "status": "partial", "workflow_status": "partial"})
        assert not result["fully_covered"] and result["verified_fixes"] == []
