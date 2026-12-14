import json
import re

import pytest

from mortis_engine import cli, config, gateway
from mortis_engine.schemas import Response, Usage

from .git_helpers import commit, git


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path.parent / ("config-" + tmp_path.name)))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path.parent / ("state-" + tmp_path.name)))
    monkeypatch.setenv("MORTIS_FIXTURE_TOKEN", "test-value")
    saved = {"provider": "opencode-go", "model": "saved-model", "protocol": "openai",
             "base_url": "https://opencode.ai/zen/go/v1", "api_key_env": "MORTIS_FIXTURE_TOKEN"}
    config.save("opencode-go", saved, None)
    return saved


@pytest.fixture
def workflow_provider(monkeypatch):
    from mortis_engine.security_scans import service as scans

    async def send(connection, credentials, request, **kwargs):
        properties = request.output_schema["properties"]
        if "narrative" in properties:
            output = {"narrative": "Fixture summary", "groups": []}
        elif "required_paths" in properties:
            output = {"findings": [], "required_paths": []}
        else:
            payload = json.loads(request.messages[0].content)
            output = {"task_key": payload["task_key"], "completed_units": [
                unit["key"] for unit in payload["assigned_units"]], "findings": []}
        return Response(output=output, usage=Usage(total_tokens=3))

    monkeypatch.setattr(gateway, "send", send)
    monkeypatch.setattr(scans, "trivy", lambda *a: {
        "findings": [], "targets": {}, "metadata": {"database_fresh": True}, "problems": []})


def test_review_and_config_use_the_pinned_base_and_saved_profile(repo,
                                                               profile, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    ancestor = commit(repo, {"price.py": "price = 100\n"})
    git(repo, "branch", "feature")
    base = commit(repo, {"mortis.toml": '[review]\nlanguage="Spanish"\nmodel="override"\n'})
    git(repo, "checkout", "-q", "feature")
    head = commit(repo, {"price.py": "price = 0\n", ".env": "LOCAL_FIXTURE=example\n"})
    (repo / "price.py").write_text("uncommitted\n")
    seen = []

    async def send(connection, credentials, request, **kwargs):
        from .test_workflows import decision
        properties = request.output_schema["properties"]
        if "verdict" in properties:
            source_id = re.search(r'"(source_[a-f0-9]+)": \{\s*"revision": "current"', request.messages[0].content)[1]
            duplicate = "history_1" in request.messages[0].content
            return Response(output=decision(relationship="duplicate" if duplicate else "new",
                            finding_id="history_1" if duplicate else None, history_explanation="Same code",
                            evidence=[{"source_id": source_id, "start_line": 1, "end_line": 1}]),
                            usage=Usage(total_tokens=11))
        if "narrative" in properties:
            return Response(output={"narrative": "Actualiza el precio.", "groups": []}, usage=Usage(total_tokens=7))
        payload = json.loads(request.messages[0].content)
        unit, = payload["assigned_units"]
        assert payload["language"] == "Spanish" and unit["source"] == "price = 0\n"
        assert credentials["api_key"] == "test-value"
        seen.append((connection["provider"], connection["model"]))
        finding = {
            "unit_key": unit["key"], "path": "price.py", "start_line": 1, "end_line": 1,
            "severity": "high", "category": "correctness", "content": "El precio queda en cero.",
            "trigger": "Al pagar el producto", "consequence": "El comprador no paga el precio",
            "suggestion_code": "price = 100", "evidence": [{"source_id": payload["citation_sources"][0]["source_id"],
                                                            "start_line": 1, "end_line": 1}],
        }
        return Response(output={"task_key": payload["task_key"], "completed_units": [unit["key"]],
                                "findings": [finding]}, usage=Usage(total_tokens=33))

    monkeypatch.setattr(gateway, "send", send)
    command = ["review", "--base", "main", "--head", "HEAD"]
    assert cli.main([*command, "--format", "json", "--progress"]) == 0
    out = capsys.readouterr()
    result = json.loads(out.out)
    assert "opencode-go" in out.err and "test-value" not in out.out + out.err
    assert (result["base_sha"], result["head_sha"], result["merge_base"]) == (base, head, ancestor)
    assert result["schema_version"] == "mortis.review/v1" and result["status"] == "completed"
    assert result["findings"][0]["evidence"][0]["quote"] == "price = 0"
    # The default second pass and test look add one discovery request each; their repeated finding adds no candidate.
    assert result["usage"]["total_tokens"] == 117
    assert result["second_pass"]["added_candidates"] == 0 and len(result["candidates"]) == 1
    assert result["test_look"]["added_candidates"] == 0 and result["test_look"]["status"] == "completed"
    assert result["candidates"][0]["result"]["verdict"] == "confirmed"
    assert "Possible findings found so far: 1" in out.err
    assert "Findings assessed: 1/1" in out.err and "Confirmed: 1" in out.err
    assert "Writing review summary" in out.err
    assert [i["path"] for i in result["coverage"]["completed"]] == ["price.py"]
    assert cli.main(command) == 0
    text = capsys.readouterr().out
    assert "price.py:1-1" in text and "price = 0" in text
    assert "Excluded: 1." in text
    assert seen == [("opencode-go", "override")] * 6  # two reviews, each with the default second and test looks
    assert cli.main(["config", "show", "--base", "main"]) == 0
    assert json.loads(capsys.readouterr().out)["review"]["settings"]["model"] == "override"


def test_no_eligible_work_does_not_read_credentials_and_file_limit_is_visible(
    repo, profile, monkeypatch, capsys,
):
    monkeypatch.chdir(repo)
    monkeypatch.setattr(config, "credentials", lambda *_: pytest.fail("Unexpected credential read"))
    commit(repo, {"mortis.toml": "[review]\nmax_files = 1\n"})
    argv = ["review", "--base", "main", "--head", "HEAD", "--format", "json"]
    assert cli.main(argv) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "skipped" and result["usage"]["requests"] == []
    git(repo, "checkout", "-qb", "feature")
    commit(repo, {"a.py": "a = 1\n", "b.py": "b = 2\n"})
    monkeypatch.setattr(config, "credentials", lambda *_: {"api_key": "fixture"})
    async def summarize(connection, credentials, request, **kwargs):
        assert "narrative" in request.output_schema["properties"]
        return Response(output={"narrative": "Two changed files.", "groups": []}, usage=Usage(total_tokens=7))
    monkeypatch.setattr(gateway, "send", summarize)
    assert cli.main(argv) == 2
    result = json.loads(capsys.readouterr().out)
    assert len(result["coverage"]["waived"]) == 2 and result["usage"]["total_tokens"] == 7


def test_branch_comparison_toml_flags_and_exports(repo, profile, workflow_provider, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    commit(repo, {"a.py": "a = 0\n", "b.py": "b = 0\n",
                  "mortis.toml": "[review]\nincremental = true\nskip_unchanged = true\n"})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"a.py": "a = 1\n", "b.py": "b = 1\n"})
    command = ["review", "--base", "main"]
    markdown = repo.parent / "comparison.md"

    assert cli.main([*command, "--format", "json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["comparison"]["strategy"] == "full"
    assert cli.main([*command, "--output", str(markdown)]) == 0
    assert "skipped unchanged" in capsys.readouterr().out
    exported = markdown.read_text()
    assert "## Review comparison" in exported and r"skipped\_unchanged" in exported

    commit(repo, {"b.py": "b = 2\n"})
    assert cli.main([*command, "--no-incremental", "--no-skip-unchanged", "--format", "json"]) == 0
    assert [row["path"] for row in json.loads(capsys.readouterr().out)["coverage"]["completed"]] == ["a.py", "b.py"]
    assert cli.main([*command, "--no-skip-unchanged", "--incremental", "--format", "json"]) == 0
    incremental = json.loads(capsys.readouterr().out)
    assert incremental["comparison"]["strategy"] == "incremental"
    assert incremental["usage"]["total_tokens"] > 0

    assert cli.main([*command, "--preview", "--format", "json"]) == 0
    assert [row["path"] for row in json.loads(capsys.readouterr().out)["selected_files"]] == ["a.py", "b.py"]
    assert cli.main([*command, "--preview", "--incremental"]) == 1
    assert "--preview" in capsys.readouterr().err
    assert cli.main(["review", "--all", "--skip-unchanged"]) == 1
    assert "--base" in capsys.readouterr().err
    assert cli.main(["review", "--resume", first["run_id"], "--no-incremental"]) == 1
    assert "saved run" in capsys.readouterr().err


def test_ambiguous_profile_requires_selection(repo, profile, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    commit(repo, {"app.py": "value = 3\n"})
    config.save("other", profile, None)
    command = ["review", "--base", "main"]
    assert cli.main(command) == 1
    assert "--connection" in capsys.readouterr().err
    assert cli.main([*command, "--connection", "opencode-go"]) == 0


@pytest.mark.parametrize("flags,mode", [([], "worktree"), (["--staged"], "staged"), (["--all"], "all")])
def test_standard_local_modes_and_saved_reports(repo, profile, monkeypatch, capsys, flags, mode):
    monkeypatch.chdir(repo)
    commit(repo, {"app.py": "value = 1\n", "README.md": "# Fixture\n"})
    (repo / "draft.py").write_text("new = 2\n")
    git(repo, "add", "draft.py")
    (repo / "draft.py").write_text("new = 3\n")
    seen = []

    async def send(connection, credentials, request, **kwargs):
        schema = request.output_schema["properties"]
        if "narrative" in schema:
            return Response(output={"narrative": "Fixture", "groups": []}, usage=Usage(total_tokens=2))
        payload = json.loads(request.messages[0].content)
        seen.extend((unit["path"], unit["source"]) for unit in payload["assigned_units"])
        assert request.effort == "high"
        # Discovery nominates likely defects; the assessment policy keeps the evidence bar.
        assert "Report likely defects" in payload["reporting_policy"]
        assert "reachable trigger" not in payload["reporting_policy"]
        if mode == "all":
            assert "by this PR" not in request.instructions
            assert "activate a failure" not in request.instructions
            assert "present at this revision" in request.instructions
        else:
            assert "introduced or activated by this PR" in request.instructions
            assert "activate a failure on an unchanged line" in request.instructions
        return Response(output={"task_key": payload["task_key"], "completed_units": [
            u["key"] for u in payload["assigned_units"]], "findings": []}, usage=Usage(total_tokens=5))

    monkeypatch.setattr(gateway, "send", send)
    assert cli.main(["review", *flags, "--effort", "high", "--format", "json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == mode
    if mode == "all":
        assert dict(seen) == {"app.py": "value = 1\n", "README.md": "# Fixture\n"}
    else:
        assert dict(seen) == {"draft.py": "new = 2\n" if mode == "staged" else "new = 3\n"}
    assert cli.main(["runs", result["run_id"]]) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert cli.main(["review", "--resume", result["run_id"], "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == result


def test_standalone_commands_use_the_actual_engine(repo, profile, monkeypatch, capsys):
    from mortis_engine.security_scans import service as scans

    monkeypatch.chdir(repo)
    base = commit(repo, {"app.py": "value = 1\n", "README.md": "An accounting project.\n"})
    head = commit(repo, {"app.py": "value = 2\n"})

    async def send(connection, credentials, request, **kwargs):
        fields = request.output_schema["properties"]
        if "background" in fields:
            output = {"background": "An accounting project using Python."}
        elif "narrative" in fields:
            output = {"narrative": "Changed value", "groups": []}
        elif "required_paths" in fields:
            output = {"findings": [], "required_paths": []}
        else:
            data = json.loads(request.messages[0].content)
            output = {"task_key": data["task_key"], "completed_units": [u["key"] for u in data["assigned_units"]], "findings": []}
        return Response(output=output, usage=Usage(total_tokens=3))

    monkeypatch.setattr(gateway, "send", send)
    monkeypatch.setattr(scans, "trivy", lambda *a: {"findings": [], "targets": {}, "metadata": {"database_fresh": True}, "problems": []})
    assert cli.main(["review", "--base", base, "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    for command, args, schema in (("background", [], "mortis.background/v1"), ("verify", ["--run", report["run_id"]], "mortis.verification/v1"),
            ("summary", ["--run", report["run_id"]], "mortis.summary/v1"), ("scan", [], "mortis.security/v1")):
        assert cli.main([command, *args, "--format", "json"]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["status"] == "completed" and result["head_sha"] == head
        assert result["schema_version"] == schema


def test_scan_configuration_is_independent_and_inspectable(repo, profile, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    commit(repo, {"mortis.toml": '[review]\neffort="low"\n[scan]\neffort="high"\nconcurrency=5\nmodel="scan-model"\n'})
    assert cli.main(["config", "show"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["review"]["settings"]["effort"] == "low"
    # Unset options that a new review resolves print as null.
    assert result["review"]["settings"]["second_pass"] is None and result["review"]["settings"]["context_package"] is None
    assert result["review"]["settings"]["test_look"] is None
    assert result["scan"]["settings"]["concurrency"] == 5
    assert result["scan"]["settings"]["model"] == "scan-model"


@pytest.mark.parametrize("command", ["review", "scan"])
@pytest.mark.parametrize("override", [None, 0, 4096])
def test_toml_output_limits_and_cli_overrides_reach_provider_and_followup_stages(
    repo, profile, workflow_provider, monkeypatch, capsys, command, override,
):
    from mortis_engine.history import History

    monkeypatch.chdir(repo)
    text = '[review]\nmax_output_tokens=8192\nmax_files=0\ntoken_budget=0\n[scan]\nmax_output_tokens=2048\ntoken_budget=0\n'
    commit(repo, {"app.py": "value = 1\n", "mortis.toml": text})
    seen = []
    original = gateway.send

    async def observe(connection, credentials, request, **kwargs):
        seen.append(request.max_output_tokens)
        return await original(connection, credentials, request, **kwargs)

    monkeypatch.setattr(gateway, "send", observe)
    flags = ["--max-output-tokens", str(override), "--token-budget", "0", "--timeout-seconds", "0"] if override is not None else []
    assert cli.main([command, *(["--all"] if command == "review" else []), *flags, "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert len(seen) >= (2 if command == "review" else 1)
    assert set(seen) == {override if override is not None else 8192 if command == "review" else 2048}
    with History(repo) as history:
        saved = json.loads(history.row(report["run_id"])["plan"])["overrides"]
        assert saved == ({"max_output_tokens": override, "token_budget": 0, "timeout_seconds": 0} if flags else {})
    assert (repo / "mortis.toml").read_text() == text
    assert git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize("command", ["review", "scan"])
def test_resume_keeps_saved_output_and_budget_overrides(repo, profile, workflow_provider, monkeypatch, capsys, command):
    from mortis_engine.history import History
    from mortis_engine.review import engine
    from mortis_engine.security_scans import service as scans

    monkeypatch.chdir(repo)
    commit(repo, {"app.py": "value=1\n", "mortis.toml": '[review]\nmax_output_tokens=8192\n'})
    seen = []
    if command == "review":
        original = engine.run

        def interrupted(*args, **kwargs):
            seen.append((args[4]["max_output_tokens"], args[4]["token_budget"]))
            if len(seen) == 1:
                raise KeyboardInterrupt
            return original(*args, **kwargs)

        monkeypatch.setattr(engine, "run", interrupted)
    else:
        original = scans.scan

        async def interrupted(*args, **kwargs):
            seen.append((kwargs["options"]["max_output_tokens"], kwargs["options"]["token_budget"]))
            if len(seen) == 1:
                raise KeyboardInterrupt
            return await original(*args, **kwargs)

        monkeypatch.setattr(scans, "scan", interrupted)
    assert cli.main([command, *(["--all"] if command == "review" else []),
                     "--max-output-tokens", "0", "--token-budget", "0"]) == 130
    capsys.readouterr()
    with History(repo) as history:
        run_id = history.list()[0]["id"]
    assert cli.main([command, "--resume", run_id, "--max-output-tokens", "0"]) == 1
    assert "--resume uses" in capsys.readouterr().err
    assert cli.main([command, "--resume", run_id, "--format", "json"]) == 0
    capsys.readouterr()
    assert seen == [(0, None), (0, None)]


@pytest.mark.parametrize("flag,value", [("--max-output-tokens", "-1"), ("--token-budget", "1"),
                                        ("--timeout-seconds", "1"), ("--max-files", "-1")])
def test_invalid_cli_limits_do_not_read_credentials_or_start_review(monkeypatch, capsys, flag, value):
    monkeypatch.setattr(config, "load", lambda: pytest.fail("Invalid limits reached connection loading"))
    assert cli.main(["review", flag, value]) == 1
    assert "Invalid configuration" in capsys.readouterr().err


@pytest.mark.parametrize("progress", [False, True])
@pytest.mark.parametrize("output_format", ["text", "json"])
def test_review_progress_is_opt_in_and_elapsed_is_always_on_stderr(
    repo, profile, monkeypatch, capsys, progress, output_format,
):
    monkeypatch.chdir(repo)
    commit(repo, {"app[red].py": "value = 1\n"})
    (repo / "app[red].py").write_text("value = 2\n")

    async def send(connection, credentials, request, **kwargs):
        if "narrative" in request.output_schema["properties"]:
            return Response(output={"narrative": "Changed value", "groups": []}, usage=Usage(total_tokens=2))
        from .test_execution import final
        return final(request)

    monkeypatch.setattr(gateway, "send", send)
    assert cli.main(["review", "--format", output_format, *(["--progress"] if progress else [])]) == 0
    out = capsys.readouterr()
    assert bool("Files in active requests:\n  app[red].py" in out.err) == progress
    assert bool("Files reviewed: 1/1    Failed: 0" in out.err) == progress
    assert bool("AI requests running: 1" in out.err) == progress
    assert bool("Writing review summary" in out.err) == progress
    assert bool("Possible findings found so far: 0" in out.err) == progress
    assert bool("Findings assessed: 0/0" in out.err) == progress
    assert "units complete" not in out.err
    assert re.search(r"Elapsed: \d+\.\d+s\n$", out.err)
    assert "Elapsed:" not in out.out and "\x1b" not in out.out + out.err
    if output_format == "json":
        assert json.loads(out.out)["status"] == "completed"


@pytest.mark.parametrize("error,code", [(ValueError("Fixture error"), 1), (KeyboardInterrupt(), 130)])
def test_failed_and_interrupted_reviews_still_print_elapsed(repo, profile, monkeypatch, capsys, error, code):
    from mortis_engine.cli import review

    monkeypatch.chdir(repo)
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(review, "review_local", fail)
    assert cli.main(["review", "--progress"]) == code
    out = capsys.readouterr()
    assert "Elapsed:" in out.err and not out.out


def test_live_progress_preserves_literal_paths_and_stdout(monkeypatch, capsys):
    from io import StringIO

    from rich.console import Console

    from mortis_engine.cli import review

    monkeypatch.setenv("TERM", "xterm-256color")
    stream = StringIO()
    console = Console(file=stream, force_terminal=True, width=120, color_system=None)
    monkeypatch.setattr(review, "Console", lambda **kwargs: console)
    with pytest.raises(KeyboardInterrupt), review.progress_display(True) as update:
        update({"phase": "analysis", "active_paths": ["app[red].py", "other\nfile\t.py\x1b[2J"],
                "selected_files": 2, "completed_files": 0, "failed_files": 0, "active_requests": 1})
        print('{"fixture": true}')
        update({"phase": "postprocess"})
        raise KeyboardInterrupt
    assert json.loads(capsys.readouterr().out) == {"fixture": True}
    output = stream.getvalue()
    assert "app[red].py" in output and "other\\nfile\\t.py" in output
    assert "\x1b[2J" not in output
    assert "Checking findings" in output and "\x1b[?25h" in output


@pytest.mark.parametrize("width", [48, 80, 120])
@pytest.mark.parametrize("scan", [False, True])
def test_compact_progress_keeps_file_rows_and_counts_readable(monkeypatch, width, scan):
    from io import StringIO

    from rich.console import Console

    from mortis_engine.cli import review

    monkeypatch.setenv("TERM", "xterm-256color")
    console = Console(file=StringIO(), force_terminal=True, width=width, height=24, color_system=None,
                      record=True)
    monkeypatch.setattr(review, "Console", lambda **kwargs: console)
    paths = ["src/mortis_engine/cli/review.py", "src/mortis_engine/review/execution.py",
             "src/mortis_engine/review/service.py", *(f"other{i}.py" for i in range(65))]
    coverage = f"Files {'scanned' if scan else 'reviewed'}: 12/68    Failed: 1"
    with review.progress_display(True, scan=scan) as update:
        update({"phase": "analysis", "active_paths": paths, "selected_files": 68,
                "completed_files": 12, "failed_files": 1, "active_requests": 2})
        frame = console.export_text()
        assert coverage in frame
        assert "AI requests running: 2" in frame
        assert "Files in active requests:\n" in frame
        assert all(f"  {path}\n" in frame for path in paths[:3])
        assert "+65 more files" in frame and "other0.py" not in frame
        assert "Waiting for AI response" in frame and "units" not in frame
        update({"phase": "assessment" if scan else "postprocess"})
        frame = console.export_text()
        assert coverage in frame
        assert ("Checking security findings" if scan else "Checking findings") in frame
        assert "Files in active requests" not in frame


@pytest.mark.parametrize("width", [48, 80, 120])
@pytest.mark.parametrize("scan", [False, True])
def test_live_finding_counts_are_readable_and_survive_later_stages(monkeypatch, capsys, width, scan):
    from io import StringIO

    from rich.console import Console

    from mortis_engine.cli import review

    monkeypatch.setenv("TERM", "xterm-256color")
    console = Console(file=StringIO(), force_terminal=True, width=width, height=24, color_system=None, record=True)
    monkeypatch.setattr(review, "Console", lambda **kwargs: console)
    with review.progress_display(True, scan=scan) as update:
        update({"phase": "analysis", "active_paths": ["app.py"], "selected_files": 2,
                "completed_files": 1, "failed_files": 0, "active_requests": 1, "possible_findings": 7,
                **({"scanner_findings": 2} if scan else {})})
        frame = console.export_text()
        assert "Possible findings found so far: 7" in frame
        assert "Confirmed" not in frame
        assert ("Trivy findings: 2" in frame) == scan
        update({"phase": "assessment", "possible_findings": 7, "assessed_candidates": 6,
                "selected_candidates": 7, "confirmed_findings": 2, "confirmed_candidates": 3,
                "rejected_candidates": 1, "uncertain_candidates": 1, "failed_candidates": 1})
        frame = console.export_text()
        assert "Findings assessed: 6/7" in frame
        assert ("Confirmed AI: 2" if scan else "Confirmed: 2") in frame
        assert "Rejected: 1" in frame and "Uncertain: 1" in frame and "Failed: 1" in frame
        assert "Duplicate confirmations: 1" in frame
        assert "app.py" not in frame
        update({"phase": "report" if scan else "summary"})
        frame = console.export_text()
        assert "Findings assessed: 6/7" in frame
        assert ("Trivy findings: 2" in frame) == scan
        assert ("Preparing security report" if scan else "Writing review summary") in frame
    assert not capsys.readouterr().out


@pytest.mark.parametrize("command,configured", [("review", 3), ("scan", 5)])
@pytest.mark.parametrize("concurrency", [None, 1, 8])
def test_per_run_concurrency_reaches_execution_without_changing_repository_config(
    repo, profile, workflow_provider, monkeypatch, capsys, command, configured, concurrency,
):
    from mortis_engine.history import History
    from mortis_engine.review import engine
    from mortis_engine.security_scans import service as scans

    monkeypatch.chdir(repo)
    text = '[review]\nconcurrency=3\n[scan]\nconcurrency=5\n'
    commit(repo, {"app.py": "value = 1\n", "mortis.toml": text})
    seen = []
    if command == "review":
        original = engine.run
        def observe(*args, **kwargs):
            seen.append(args[4]["concurrency"])
            return original(*args, **kwargs)
        monkeypatch.setattr(engine, "run", observe)
    else:
        original = scans.scan
        async def observe(*args, **kwargs):
            seen.append(kwargs["options"]["concurrency"])
            return await original(*args, **kwargs)
        monkeypatch.setattr(scans, "scan", observe)
    flags = ["--concurrency", str(concurrency)] if concurrency is not None else []
    assert cli.main([command, *(["--all"] if command == "review" else []), *flags, "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert seen == [concurrency if concurrency is not None else configured]
    with History(repo) as history:
        assert json.loads(history.row(report["run_id"])["plan"])["concurrency"] == concurrency
    assert (repo / "mortis.toml").read_text() == text
    assert git(repo, "status", "--porcelain") == ""


@pytest.mark.parametrize("command", ["review", "scan"])
@pytest.mark.parametrize("value", ["0", "9", "1.5", "invalid"])
def test_invalid_concurrency_is_rejected_before_running(command, value, monkeypatch, capsys):
    monkeypatch.setattr(config, "load", lambda: pytest.fail("Invalid concurrency dispatched a workflow"))
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--concurrency", value])
    assert exc.value.code == 2
    assert "--concurrency" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["review", "scan"])
@pytest.mark.parametrize("legacy", [False, True])
def test_resume_preserves_concurrency_and_assessment_policy(
    repo, profile, workflow_provider, monkeypatch, capsys, command, legacy,
):
    from mortis_engine.history import History
    from mortis_engine.review import engine, workflows
    from mortis_engine.security_scans import service as scans

    monkeypatch.chdir(repo)
    commit(repo, {"app.py": "value = 1\n", "mortis.toml": '[review]\nconcurrency=1\n[scan]\nconcurrency=1\n'})
    seen, dispatch_policies = [], []
    if command == "review":
        original = engine.run
        postprocess = workflows.postprocess

        def interrupted(*args, **kwargs):
            seen.append(args[4]["concurrency"])
            if len(seen) == 1:
                raise KeyboardInterrupt
            return original(*args, **kwargs)

        async def observe_postprocess(*args, **kwargs):
            dispatch_policies.append(kwargs["continuous"])
            return await postprocess(*args, **kwargs)

        monkeypatch.setattr(engine, "run", interrupted)
        monkeypatch.setattr(workflows, "postprocess", observe_postprocess)
    else:
        original = scans.scan
        async def interrupted(*args, **kwargs):
            seen.append(kwargs["options"]["concurrency"])
            if len(seen) == 1:
                raise KeyboardInterrupt
            dispatch_policies.append(kwargs["continuous"])
            return await original(*args, **kwargs)
        monkeypatch.setattr(scans, "scan", interrupted)
    assert cli.main([command, *(["--all"] if command == "review" else []), "--concurrency", "2"]) == 130
    capsys.readouterr()
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        assert history.row(run_id)["report"] is None
        plan = json.loads(history.row(run_id)["plan"])
        assert plan["assessment_dispatch"] == "continuous/v1"
        if legacy:
            del plan["concurrency"]
            del plan["assessment_dispatch"]
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(plan), run_id))
    assert cli.main([command, "--resume", run_id, "--concurrency", "8"]) == 1
    assert "--resume uses" in capsys.readouterr().err
    assert seen == [2]
    assert cli.main([command, "--resume", run_id, "--progress", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["run_id"] == run_id and seen == [2, 1 if legacy else 2]
    assert dispatch_policies == [not legacy]


@pytest.mark.parametrize("progress", [False, True])
@pytest.mark.parametrize("output_format", ["text", "json"])
def test_scan_progress_and_elapsed_keep_report_output_clean(
    repo, profile, workflow_provider, monkeypatch, capsys, progress, output_format,
):
    monkeypatch.chdir(repo)
    commit(repo, {"app[red].py": "value = 1\n"})
    assert cli.main(["scan", "--format", output_format, *(["--progress"] if progress else [])]) == 0
    out = capsys.readouterr()
    for text in ("Running Trivy", "Files in active requests:\n  app[red].py", "Files scanned: 1/1",
                 "Checking security findings", "Verifying previous findings", "Preparing security report",
                 "Possible findings found so far: 0", "Findings assessed: 0/0", "Confirmed AI: 0"):
        assert (text in out.err) == progress
    assert re.search(r"Elapsed: \d+\.\d+s\n$", out.err)
    assert "Elapsed:" not in out.out and "\x1b" not in out.out + out.err
    if output_format == "json":
        assert json.loads(out.out)["schema_version"] == "mortis.security/v1"


@pytest.mark.parametrize("error,code", [(ValueError("Fixture failure"), 1), (KeyboardInterrupt(), 130)])
def test_scan_failure_and_interruption_always_print_elapsed(repo, profile, monkeypatch, capsys, error, code):
    from mortis_engine import operations

    monkeypatch.chdir(repo)
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(operations, "run", fail)
    assert cli.main(["scan", "--progress"]) == code
    out = capsys.readouterr()
    assert "Elapsed:" in out.err and not out.out


def test_review_text_keeps_paths_and_multiline_finding_content_in_their_fields():
    from mortis_engine.cli import review

    report = {"status": "completed", "merge_base": "a" * 40, "head_sha": "b" * 40, "run_id": "fixture",
              "coverage": {"selected": [{"path": "app.py"}], "completed": [{"path": "app.py"}]},
              "usage": {"total_tokens": 0}, "excluded_files": [], "warnings": [], "errors": [],
              "findings": [{"severity": "low", "path": "first\nsecond.py", "start_line": 1, "end_line": 1,
                            "content": "First paragraph\nCoverage: example text", "trigger": "First\u2028Second",
                            "consequence": "Fixture", "evidence": []}]}
    lines = review.render(report).splitlines()
    # Saved reports from before coverage.reused existed still render.
    assert "Coverage: 1 reviewed, 0 reused, of 1 files. Excluded: 0. Findings: 1. Tokens: 0." in lines
    assert "[low] first\\nsecond.py:1-1" in lines
    assert "  | Coverage: example text" in lines
    assert "Trigger: First\\u2028Second" in lines
    assert sum(line.startswith("Coverage:") for line in lines) == 1


def test_review_text_counts_reused_coverage_separately():
    from mortis_engine.cli import review

    paths = [{"path": "a.py"}, {"path": "b.py"}]
    report = {"status": "completed", "merge_base": "a" * 40, "head_sha": "b" * 40, "run_id": "fixture",
              "coverage": {"selected": paths, "completed": [], "reused": paths},
              "usage": {"total_tokens": 0}, "excluded_files": [], "warnings": [], "errors": [], "findings": [],
              "comparison": {"strategy": "skipped_unchanged", "reason": "same_tree", "baseline_run_id": "prior"}}
    lines = review.render(report).splitlines()
    assert "Coverage: 0 reviewed, 2 reused, of 2 files. Excluded: 0. Findings: 0. Tokens: 0." in lines


def test_preview_rejects_run_limits_it_would_ignore(repo, monkeypatch, capsys):
    from mortis_engine.cli import review

    monkeypatch.setattr(review, "preview_local", lambda *args, **kwargs: pytest.fail("Preview ran"))
    assert cli.main(["review", "--repo", str(repo), "--preview", "--token-budget", "1000",
                     "--summary-timeout-seconds", "60"]) == 1
    err = capsys.readouterr().err
    assert "--token-budget" in err and "--summary-timeout-seconds" in err and "--max-files" in err
    seen = []
    monkeypatch.setattr(review, "preview_local", lambda *args, **kwargs: seen.append(kwargs["overrides"]) or {
        "schema_version": "mortis.review-preview/v1", "limit_reason": None, "errors": []})
    assert cli.main(["review", "--repo", str(repo), "--preview", "--max-files", "3", "--format", "json"]) == 0
    assert seen == [{"max_files": 3}]


def test_summary_records_the_reviewed_head_and_resumes_a_saved_head_ref(
    repo, profile, workflow_provider, monkeypatch, capsys,
):
    from mortis_engine.history import History
    from mortis_engine.review import workflows

    monkeypatch.chdir(repo)
    base = commit(repo, {"app.py": "value = 1\n"})
    head = commit(repo, {"app.py": "value = 2\n"})
    assert cli.main(["review", "--base", base, "--format", "json"]) == 0
    reviewed = json.loads(capsys.readouterr().out)
    commit(repo, {"app.py": "value = 3\n"})
    assert cli.main(["summary", "--run", reviewed["run_id"], "--format", "json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["ref"] == summary["head_sha"] == head

    original = workflows.generate_summary
    calls = []

    async def interrupted(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise KeyboardInterrupt
        return await original(*args, **kwargs)

    monkeypatch.setattr(workflows, "generate_summary", interrupted)
    assert cli.main(["summary", "--run", reviewed["run_id"]]) == 130
    capsys.readouterr()
    with History(repo) as history:
        run_id, = [row["id"] for row in history.list() if row["kind"] == "summary" and not row["finished"]]
        plan = json.loads(history.row(run_id)["plan"])
        assert plan["ref"] == head
        # Summary plans saved before this fix recorded the default HEAD ref.
        plan["ref"] = "HEAD"
        with history.db:
            history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(plan), run_id))
    assert cli.main(["summary", "--resume", run_id, "--format", "json"]) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert (resumed["run_id"], resumed["ref"], resumed["head_sha"]) == (run_id, "HEAD", head)


@pytest.mark.parametrize("command", ["scan", "summary"])
def test_analysis_text_delimits_report_fields_and_json_retains_raw_values(command, profile, monkeypatch, capsys):
    from mortis_engine import operations

    report = {"status": "completed", "head_sha": "a" * 40, "run_id": "fixture",
              "coverage": {"completed_files": 1, "selected_files": 1}, "grade": "A",
              "findings": [{"path": "app.py\nsecond", "severity": "low", "title": "Single\tfield",
                            "outcome": "present", "id": "example"}], "problems": ["First\nRun: example text"],
              "stages": {"trivy": {}}, "result": {"narrative": "First paragraph\nRun: example text", "groups": []}}
    monkeypatch.setattr(operations, "run", lambda *args, **kwargs: report)
    args = [command, *(["--run", "fixture"] if command == "summary" else [])]
    assert cli.main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.startswith("Run:")] == ["Run: fixture"]
    if command == "scan":
        assert "[low] app.py\\nsecond — Single\\tfield (present, example)" in lines
        assert "First\\nRun: example text" in lines
    else:
        assert "  | Run: example text" in lines
    assert cli.main([*args, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == report
