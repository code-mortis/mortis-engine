"""The opt-in context package adds deterministic, policy-checked supporting files to discovery."""

import argparse
import json
import os
import time

import pytest
from pydantic import ValidationError

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.review import (
    affected_callers,
    context_package,
    engine,
    planning,
    python_signatures,
    review_local,
    settings,
    snapshots,
)
from mortis_engine.review.errors import ReviewStopped
from mortis_engine.review.settings import RepoSettings
from mortis_engine.schemas import Response, Usage
from mortis_engine.security_scans import context as security_context

from .git_helpers import commit, git
from .test_execution import CONNECTION, OPTIONS, final, plan

FILES = {
    "mortis.toml": '[review]\nexclusions = "pkg/secret_*.py"\n',
    "Gemfile": "source 'https://rubygems.org'\n",
    "pyproject.toml": "[project]\nname = 'fixture'\n",
    "setup.cfg": "[metadata]\nname = fixture\n",
    "conftest.py": "import pytest\n",
    "pkg/__init__.py": "",
    "pkg/core.py": "from .helpers import helper\nfrom . import extra\nfrom .secret_store import token\n",
    "pkg/helpers.py": "def helper():\n    return 1\n",
    "pkg/extra.py": "EXTRA = 1\n",
    "pkg/secret_store.py": "token = 1\n",
    "tests/conftest.py": "import pytest\n",
    "tests/test_core.py": "from pkg.core import helper\n\ndef test_helper():\n    assert helper() == 1\n",
    "web/package.json": '{"name": "web"}\n',
    "web/tsconfig.json": '{"compilerOptions": {}}\n',
    "web/src/util.ts": "export const util = 1;\n",
    "web/src/app.ts": "import { util } from './util';\nimport data from './data.js';\nexport const app = util;\n",
    "lib/support.rb": "SUPPORT = 1\n",
    "lib/thing.rb": "require_relative 'support'\n",
}
CHANGED = ("pkg/core.py", "tests/test_core.py", "web/src/app.ts", "lib/thing.rb")


@pytest.fixture(autouse=True)
def isolated_state(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("context-package-state")))


def change(repo, files, changed):
    commit(repo, files)
    git(repo, "switch", "-qc", "topic")
    commit(repo, {path: files[path] + "VALUE = 2\n" for path in changed})


def packages(repo, *, batch_by_file=True, credentials=None, graph=None, **extra):
    with snapshots.snapshot(repo, mode="commits", base="main", head="topic") as snap:
        options = {**settings.load(snap.repo, snap.env, snap.settings_sha), "review_mode": "commits", **extra}
        value = planning.plan_review(snap.repo, snap.env, snap.base_sha, snap.head_sha, snap.merge_base, options,
                                     lambda: False, batch_by_file=batch_by_file)
        graph_by_path = graph and {path: {**item, "commit_sha": value.head_sha} for path, item in graph.items()}
        batches = engine.prepare_batches(value, CONNECTION, options, credentials or {}, repo=snap.repo, env=snap.env,
                                         graph_by_path=graph_by_path)
    return value, batches


def supplied(batch):
    payload = json.loads(batch.request.messages[0].content)
    return [(item["path"], item["relationship"]) for item in payload.get("context_package", {}).get("sources", [])]


def test_selects_nearest_manifests_relative_imports_and_test_support(repo):
    (repo / "web/src").mkdir(parents=True)
    (repo / "web/src/data.js").write_bytes(b"binary\0data\n")
    change(repo, FILES, CHANGED)
    _, batches = packages(repo, context_package=True)
    by_path = {batch.units[0].path: supplied(batch) for batch in batches}
    common = [("Gemfile", "manifest"), ("pyproject.toml", "manifest")]
    # setup.cfg is unsupported source, the secret store is excluded and data.js is binary.
    assert by_path == {
        "pkg/core.py": [*common, ("pkg/extra.py", "imports_file"), ("pkg/helpers.py", "imports_file"),
                        ("tests/test_core.py", "test_support")],
        "tests/test_core.py": [*common, ("conftest.py", "test_support"), ("tests/conftest.py", "test_support")],
        "web/src/app.ts": [*common, ("web/package.json", "manifest"), ("web/tsconfig.json", "manifest"),
                           ("web/src/util.ts", "imports_file")],
        "lib/thing.rb": [*common, ("lib/support.rb", "imports_file")],
    }
    core = next(batch for batch in batches if batch.units[0].path == "pkg/core.py")
    payload = json.loads(core.request.messages[0].content)
    cited = {row["path"] for row in payload["citation_sources"]}
    assert {"pkg/helpers.py", "tests/test_core.py"} <= cited
    assert next(item for item in core.sources if item["path"] == "pkg/helpers.py")["text"] == FILES["pkg/helpers.py"]


def test_a_python_file_that_overflows_the_parser_does_not_stop_the_review(repo):
    overflow = "from .helpers import helper\nx = " + "-" * 7000 + "1\n"  # `ast.parse` raises MemoryError.
    change(repo, FILES | {"pkg/deep.py": overflow}, [*CHANGED, "pkg/deep.py"])
    value, batches = packages(repo, context_package=True)
    by_path = {batch.units[0].path: supplied(batch) for batch in batches}
    assert by_path["pkg/deep.py"] == [("Gemfile", "manifest"), ("pyproject.toml", "manifest")]
    assert ("pkg/helpers.py", "imports_file") in by_path["pkg/core.py"]  # The other files keep their package.
    assert affected_callers._python_imports("pkg/deep.py", overflow, {"pkg.helpers": "pkg/helpers.py"}, lambda: False,
                                            relative=True) == (None, None)
    assert security_context._tree(overflow) is None
    with pytest.raises(ValueError, match="requires parseable source"):
        python_signatures.affected(repo, dict(os.environ), value.head_sha, value.head_sha, ["pkg/deep.py"], [], lambda: False)


def test_files_already_in_the_batch_are_not_repeated(repo):
    change(repo, FILES, ("pkg/core.py", "pkg/helpers.py", "tests/test_core.py"))
    _, (batch,) = packages(repo, batch_by_file=False, context_package=True)
    paths = [path for path, _ in supplied(batch)]
    assert not {"pkg/core.py", "pkg/helpers.py", "tests/test_core.py"} & set(paths)
    assert paths == ["Gemfile", "pyproject.toml", "pkg/extra.py", "conftest.py", "tests/conftest.py"]


def test_byte_cap_skips_files_that_do_not_fit_in_a_deterministic_order(repo):
    files = {"app.py": "from . import two, one, three, empty\n", "one.py": "#" * 10_000 + "\n",
             "two.py": "#" * 20_000 + "\n", "three.py": "THREE = 3\n", "empty.py": "",
             "test_app.py": "def test_app():\n    pass\n"}
    change(repo, files, ("app.py",))
    _, (first,) = packages(repo, context_package=True)
    _, (again,) = packages(repo, context_package=True)
    # two.py would pass 24 KiB and is skipped; the files after it still fit. The empty file has no lines to cite.
    assert supplied(first) == [("one.py", "imports_file"), ("three.py", "imports_file"), ("test_app.py", "test_support")]
    assert first.request == again.request and first.sources == again.sources
    assert all(source["start_line"] <= source["end_line"] for source in first.sources)


def test_a_host_without_the_pinned_repository_gets_no_package(repo):
    change(repo, FILES, CHANGED)
    with snapshots.snapshot(repo, mode="commits", base="main", head="topic") as snap:
        options = {**settings.load(snap.repo, snap.env, snap.settings_sha), "review_mode": "commits",
                   "context_package": True}
        value = planning.plan_review(snap.repo, snap.env, snap.base_sha, snap.head_sha, snap.merge_base, options,
                                     lambda: False, batch_by_file=True)
        batches = engine.prepare_batches(value, CONNECTION, options, {})
    assert batches and all(not supplied(batch) for batch in batches)
    assert {batch.package_omission for batch in batches} == {context_package.UNAVAILABLE}


def test_package_sources_are_citable_but_cannot_anchor_findings(repo):
    change(repo, FILES, ("pkg/core.py",))
    _, (batch,) = packages(repo, context_package=True)
    payload = json.loads(batch.request.messages[0].content)
    unit = payload["assigned_units"][0]
    local = next(row for row in payload["citation_sources"] if row["path"] == "pkg/core.py")
    helper = next(row for row in payload["citation_sources"] if row["path"] == "pkg/helpers.py")
    finding = {"unit_key": unit["key"], "path": "pkg/core.py", "content": "Wrong helper", "start_line": 1,
               "end_line": 1, "category": "correctness", "severity": "medium", "suggestion_code": "",
               "trigger": "Import", "consequence": "Wrong value",
               "evidence": [{"source_id": local["source_id"], "start_line": 1, "end_line": 1},
                            {"source_id": helper["source_id"], "start_line": 2, "end_line": 2}]}
    result = {"task_key": batch.key, "completed_units": [unit["key"]], "findings": [finding]}
    comment, = engine.validate_result(result, batch, batch.sources, {})["comments"]
    assert comment["evidence"][1] == {"revision": batch.sources[0]["revision"], "path": "pkg/helpers.py",
                                      "start_line": 2, "end_line": 2, "quote": "    return 1"}
    anchored = {**finding, "path": "pkg/helpers.py", "evidence": finding["evidence"][1:]}
    with pytest.raises(engine.ResultValidationError, match="assigned source unit"):
        engine.validate_result({**result, "findings": [anchored]}, batch, batch.sources, {})


def test_package_is_off_without_the_option_and_leaves_requests_unchanged(repo):
    change(repo, FILES, ("pkg/core.py",))
    _, (default,) = packages(repo)
    _, (disabled,) = packages(repo, context_package=False)
    assert default.request == disabled.request and default.sources == disabled.sources
    assert "context_package" not in json.loads(default.request.messages[0].content)
    # Unset means the Engine default, which only a new review resolves; options without it get no package.
    assert RepoSettings().context_package is None
    # Without the pinned repository the package is left out, not a failed review.
    batches = engine.prepare_batches(plan(), CONNECTION, {**OPTIONS, "context_package": True}, {})
    assert {batch.package_omission for batch in batches} == {context_package.UNAVAILABLE}


def test_setting_and_cli_flag_are_validated():
    from mortis_engine.cli import review

    assert RepoSettings(context_package=True).context_package is True
    with pytest.raises(ValidationError):
        RepoSettings.model_validate({"context_package": "yes"}, strict=True)
    parser = argparse.ArgumentParser()
    review.add_parser(parser.add_subparsers())
    assert parser.parse_args(["review"]).context_package is None
    assert parser.parse_args(["review", "--context-package"]).context_package is True
    assert parser.parse_args(["review", "--no-context-package"]).context_package is False


def test_resume_rebuilds_the_package_and_replays_without_dispatch(repo, monkeypatch):
    change(repo, FILES, ("pkg/core.py",))
    run = engine.run
    analysis = []

    def interrupt_after_analysis(*args, **kwargs):
        run(*args, **kwargs)
        raise KeyboardInterrupt

    async def send(connection, credentials, request, **kwargs):
        if "task_key" in request.output_schema["properties"]:
            analysis.append(json.loads(request.messages[0].content))
            return final(request)
        return Response(output={"narrative": "Fixture summary", "groups": []}, usage=Usage(total_tokens=1))

    monkeypatch.setattr(engine, "run", interrupt_after_analysis)
    monkeypatch.setattr(gateway, "send", send)
    kwargs = {"connection": CONNECTION, "get_credentials": dict}
    with pytest.raises(KeyboardInterrupt):
        review_local(repo, mode="commits", base="main", head="topic",
                     overrides={"context_package": True, "second_pass": False}, **kwargs)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
    monkeypatch.setattr(engine, "run", run)
    report = review_local(repo, resume=run_id, **kwargs)
    assert report["status"] == "completed" and len(analysis) == 1
    assert ("pkg/helpers.py", "imports_file") in [
        (item["path"], item["relationship"]) for item in analysis[0]["context_package"]["sources"]]


@pytest.mark.parametrize(("path", "keyword"), [("app.js", "import"), ("app.js", "require"),
                                               ("app.rb", "require_relative")])
def test_import_patterns_stay_linear_on_long_whitespace(path, keyword):
    for text in (keyword + " " * 256 * 1024, keyword + " " * 128 * 1024 + "(" + " " * 128 * 1024):
        started = time.monotonic()
        assert context_package._imports(path, text, set()) == set()
        assert time.monotonic() - started < 1
    assert context_package._imports("app.js", "const x = require ( './util' );\nimport y from './y'\n",
                                    {"util.js", "y.ts"}) == {"util.js", "y.ts"}
    assert context_package._imports("app.rb", "require_relative ( 'lib/a' )\n", {"lib/a.rb"}) == {"lib/a.rb"}


def test_symlinks_submodules_and_mandatory_exclusions_stay_out_and_package_text_is_redacted(repo):
    secret = "TOKEN-VALUE-123456789"
    files = {"Gemfile": "source 'https://rubygems.org'\n", "pkg/core.py": "from . import linked\n",
             "pkg/real.py": "X = 1\n", "lib/thing.rb": "require_relative 'real'\n", "lib/real.rb": "X = 1\n",
             "web/app.ts": "import a from './node_modules/lib';\nimport b from './.env.js';\n"
                           "import c from './linked';\nimport d from './util';\n",
             "web/node_modules/lib/index.js": "export default 1;\n", "web/.env.js": "export default 1;\n",
             "web/real.ts": "export default 1;\n", "web/util.ts": f"export const token = '{secret}';\n"}
    commit(repo, files)
    for link, target in (("pkg/linked.py", "real.py"), ("web/linked.ts", "real.ts"), ("lib/Gemfile", "../Gemfile")):
        os.symlink(target, repo / link)
    git(repo, "add", ".")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{git(repo, 'rev-parse', 'HEAD')},pkg/package.json")
    git(repo, "commit", "-qm", "links")
    git(repo, "switch", "-qc", "topic")
    commit(repo, {path: files[path] + "\n" for path in ("pkg/core.py", "web/app.ts", "lib/thing.rb")})
    _, batches = packages(repo, context_package=True, credentials={"redaction_values": [secret]})
    assert {batch.units[0].path: supplied(batch) for batch in batches} == {
        "pkg/core.py": [("Gemfile", "manifest")],
        "web/app.ts": [("Gemfile", "manifest"), ("web/util.ts", "imports_file")],
        "lib/thing.rb": [("Gemfile", "manifest"), ("lib/real.rb", "imports_file")],
    }
    web = next(batch for batch in batches if batch.units[0].path == "web/app.ts")
    assert secret not in web.request.messages[0].content and secret not in json.dumps(web.sources)


def test_cancellation_stops_package_selection(repo):
    change(repo, FILES, ("pkg/core.py",))
    with snapshots.snapshot(repo, mode="commits", base="main", head="topic") as snap:
        options = {**settings.load(snap.repo, snap.env, snap.settings_sha), "review_mode": "commits"}
        value = planning.plan_review(snap.repo, snap.env, snap.base_sha, snap.head_sha, snap.merge_base, options,
                                     lambda: False)
        with pytest.raises(ReviewStopped):
            context_package.builder(snap.repo, snap.env, value, options, {}, lambda: True)


@pytest.mark.parametrize("graph_fits", [True, False])
def test_provider_overflow_drops_the_package_before_the_graph(repo, monkeypatch, graph_fits):
    change(repo, FILES, ("pkg/core.py",))
    reserve = gateway.reservation

    def reservation(connection, request):
        payload = json.loads(request.messages[0].content)
        if "context_package" in payload or ("code_graph" in payload and not graph_fits):
            raise ValueError("Request exceeds the fixture ceiling")
        return reserve(connection, request)

    monkeypatch.setattr(gateway, "reservation", reservation)
    value, (batch,) = packages(repo, context_package=True,
                               graph={"pkg/core.py": {"sources": [{"path": "dep.py", "text": "value = 1\n"}]}})
    payload = json.loads(batch.request.messages[0].content)
    assert "context_package" not in payload and ("code_graph" in payload) is graph_fits
    assert batch.package_omission == "provider_context_limit"
    assert batch.graph_omitted == ([] if graph_fits else ["pkg/core.py"])
    assert [row["path"] for row in payload["citation_sources"]] == ["pkg/core.py", *(["dep.py"] if graph_fits else [])]
    assert [row["path"] for row in batch.sources] == [row["path"] for row in payload["citation_sources"]]
    _, report, _ = engine._report(value, [batch], {}, tokens=0)
    assert report["context_package_omissions"] == [{"task_key": batch.key, "reason": "provider_context_limit",
                                                    "unit_keys": [batch.units[0].key]}]


def test_git_timeout_leaves_the_package_out_and_reports_it(repo, monkeypatch):
    change(repo, FILES, ("pkg/core.py",))

    def timeout(*args, **kwargs):
        raise TimeoutError("Local Git inspection reached its time limit.")

    async def send(connection, credentials, request, **kwargs):
        if "task_key" in request.output_schema["properties"]:
            assert "context_package" not in json.loads(request.messages[0].content)
            return final(request)
        return Response(output={"narrative": "Fixture summary", "groups": []}, usage=Usage(total_tokens=1))

    monkeypatch.setattr(context_package, "_inventory", timeout)
    monkeypatch.setattr(gateway, "send", send)
    report = review_local(repo, mode="commits", base="main", head="topic", connection=CONNECTION,
                          get_credentials=dict, overrides={"context_package": True})
    assert report["status"] == "completed"
    assert report["context_package_omissions"] == [{"task_key": report["context_package_omissions"][0]["task_key"],
                                                    "reason": "unavailable", "unit_keys": [report["units"][0]["key"]]}]
