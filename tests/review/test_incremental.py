import json

import pytest

from mortis_engine import gateway
from mortis_engine.history import History
from mortis_engine.review import (
    affected_callers,
    comparison,
    file_policy,
    review_commits,
    review_local,
    service,
)
from mortis_engine.schemas import Response, Usage

from .git_helpers import commit, git
from .test_workflows import decision


@pytest.fixture
def comparison_repo(repo, tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    paths = [f"{letter}.py" for letter in "abcde"]
    commit(repo, {path: f"{path[0]} = 0\n" for path in paths})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {path: f"{path[0]} = 1\n" for path in paths})
    return paths


@pytest.fixture
def provider(monkeypatch):
    requests = {"analysis": [], "summary": []}
    behavior = {"report_finding": False, "fail_summary": False}

    async def send(connection, credentials, request, **kwargs):
        properties = request.output_schema["properties"]
        content = request.messages[0].content
        payload = json.loads(content.split("\n\n", 2)[1] if content.startswith("# ") else content)
        if "narrative" in properties:
            requests["summary"].append(payload["paths"])
            if behavior["fail_summary"]:
                raise TimeoutError("Fixture summary timeout")
            output = {"narrative": "Fixture summary", "groups": []}
        elif "verdict" in properties:
            source_id = next(key for key, item in payload["citation_sources"].items()
                             if item["revision"] == "current" and item["path"] == "a.py")
            output = decision(evidence=[{"source_id": source_id, "start_line": 1, "end_line": 1}])
        else:
            units = payload["assigned_units"]
            requests["analysis"].append(units)
            findings = []
            if behavior["report_finding"]:
                for unit, source in zip(units, payload["citation_sources"], strict=True):
                    if unit["path"] == "a.py":
                        findings.append({"unit_key": unit["key"], "path": "a.py", "start_line": 1, "end_line": 1,
                            "severity": "high", "category": "correctness", "content": "Invalid fixture value",
                            "trigger": "The fixture value is read", "consequence": "The wrong value is returned",
                            "evidence": [{"source_id": source["source_id"], "start_line": 1, "end_line": 1}]})
            output = {"task_key": payload["task_key"], "completed_units": [unit["key"] for unit in units],
                      "findings": findings}
        return Response(output=output, usage=Usage(total_tokens=3))

    monkeypatch.setattr(gateway, "send", send)
    return requests, behavior


@pytest.fixture
def connection():
    return {"provider": "custom", "protocol": "openai", "model": "fixture", "options": {}}


def paths(report, coverage):
    return [item["path"] for item in report["coverage"][coverage]]


def test_incremental_review_and_unchanged_skip(repo, comparison_repo, provider, connection):
    requests, behavior = provider
    behavior["report_finding"] = True

    def review(get_credentials=dict, **overrides):
        return review_commits(repo, base="main", connection=connection, get_credentials=get_credentials,
                              overrides={"incremental": True, "skip_unchanged": True, **overrides})

    base = git(repo, "rev-parse", "main")
    first = review()
    assert first["comparison"]["reason"] == "no_baseline"
    assert paths(first, "completed") == comparison_repo
    finding, = first["findings"]
    behavior["report_finding"] = False

    current = first
    for file in ("b.py", "c.py"):
        head = commit(repo, {file: f"{file[0]} = 2\n"})
        previous = current
        refs = git(repo, "show-ref")
        objects = git(repo, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)")
        index = (repo / ".git" / "index").read_bytes()
        current = review()
        assert (current["base_sha"], current["merge_base"], current["head_sha"], current["settings_sha"]) == (
            base, base, head, base)
        assert current["comparison"]["strategy"] == "incremental"
        assert current["comparison"]["baseline_run_id"] == previous["run_id"]
        assert paths(current, "completed") == [file]
        assert paths(current, "reused") == [path for path in comparison_repo if path != file]
        unit, = requests["analysis"][-1]
        assert unit["path"] == file and f"-{file[0]} = 0" in unit["diff"]
        assert requests["summary"][-1] == comparison_repo
        retained, = current["history"]
        assert (retained["id"], retained["status"], retained["observation"]) == (finding["id"], "open", "not_observed")
        assert git(repo, "status", "--porcelain") == ""
        assert git(repo, "show-ref") == refs and (repo / ".git" / "index").read_bytes() == index
        assert git(repo, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)") == objects

    git(repo, "commit", "--allow-empty", "-qm", "empty")
    before = {stage: len(items) for stage, items in requests.items()}
    skipped = review(get_credentials=lambda: pytest.fail("Unchanged comparison loaded credentials"))
    assert skipped["status"] == "skipped" and skipped["head_sha"] != current["head_sha"]
    assert skipped["comparison"]["strategy"] == "skipped_unchanged"
    assert skipped["comparison"]["baseline_run_id"] == current["run_id"]
    assert skipped["usage"]["total_tokens"] == 0 and skipped["usage"]["requests"] == []
    assert skipped["findings"] == [] and skipped["history"][0]["status"] == "open"
    assert {stage: len(items) for stage, items in requests.items()} == before
    assert paths(skipped, "completed") == [] and paths(skipped, "reused") == comparison_repo
    git(repo, "commit", "--amend", "--allow-empty", "-qm", "rewrite empty commit")
    rewritten = review(incremental=False, get_credentials=lambda: pytest.fail("Rewritten head loaded credentials"))
    assert rewritten["comparison"]["strategy"] == "skipped_unchanged"
    assert rewritten["comparison"]["baseline_run_id"] == skipped["run_id"]
    assert {stage: len(items) for stage, items in requests.items()} == before
    assert paths(review(incremental=False, skip_unchanged=False), "completed") == comparison_repo


def test_exported_review_is_the_baseline_in_another_history(repo, comparison_repo, provider, connection,
                                                             tmp_path_factory, monkeypatch):
    requests, behavior = provider
    behavior["report_finding"] = True
    base = git(repo, "rev-parse", "main")
    overrides = {"incremental": True, "skip_unchanged": True}
    first = review_commits(repo, base=base, head=git(repo, "rev-parse", "HEAD"), connection=connection,
                           get_credentials=dict, overrides=overrides)
    finding, = first["findings"]
    assert first["open_findings"] == [{"id": finding["id"], "severity": "high"}]
    assert first["earlier_open_findings"] == []
    assert first["fully_covered"] is True
    assert first["verified_fixes"] == []
    with History(repo) as history:
        exported = json.loads(json.dumps(history.export_review(first["run_id"])))
    assert exported["triage"] == [] and "summary" not in exported["report"]

    behavior["report_finding"] = False
    head = commit(repo, {"b.py": "b = 2\n"})
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("next-job-state")))
    with History(repo) as history:
        assert history.import_review(exported, base=base, head=head) == first["run_id"]
        with pytest.raises(ValueError, match="already has the review"):
            history.import_review(exported, base=base, head=head)
    second = review_commits(repo, base=base, head=head, connection=connection, get_credentials=dict,
                            overrides=overrides)
    assert second["comparison"] == {"strategy": "incremental", "reason": "compatible_ancestor",
                                    "baseline_run_id": first["run_id"], "baseline_head_sha": first["head_sha"]}
    assert paths(second, "completed") == ["b.py"] and requests["analysis"][-1][0]["path"] == "b.py"
    assert second["findings"] == [] and second["open_findings"] == [{"id": finding["id"], "severity": "high"}]
    earlier, = second["earlier_open_findings"]
    assert earlier["id"] == finding["id"] and earlier["source_sha"] == first["head_sha"]


def test_reverting_reviewed_dependency_rechecks_caller(repo, tmp_path_factory, monkeypatch, provider, connection):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    original = "def total(amount):\n    return amount\n"
    commit(repo, {"billing.py": original, "checkout.py": "from billing import total\nprice = total(10)\n"})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"billing.py": "def total(amount, currency):\n    return amount\n",
                  "checkout.py": "from billing import total\nprice = total(10, 'USD')\n"})

    kwargs = {"base": "main", "connection": connection, "get_credentials": dict,
              "overrides": {"incremental": True, "skip_unchanged": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["billing.py", "checkout.py"]
    commit(repo, {"billing.py": original})
    analysis = provider[0]["analysis"]
    analysis.clear()
    second = review_commits(repo, **kwargs)
    assert [unit["path"] for batch in analysis for unit in batch] == ["checkout.py"]
    assert second["comparison"]["strategy"] == "full"
    assert second["comparison"]["reason"] == "reverted_paths_require_full_review"
    assert paths(second, "completed") == ["checkout.py"]
    assert paths(second, "reused") == []


@pytest.mark.parametrize(("declaration", "recheck"), [
    pytest.param("", True, id="function-removed"),
    ("def total(amount, currency, tax):\n    return amount\n", True),
    ("def total(amount, currency, *, tax):\n    return amount\n", True),
    ("def total(amount, currency, tax=0):\n    return amount\n", False),
    ("def total(amount, currency):\n    return round(amount)\n", False),
    pytest.param(
        "def total(amount, currency): return amount\n"
        "class Invoice:\n    def total(self, tax): return tax\n"
        "def make_quote():\n    def total(tax): return tax\n    return total\n",
        False, id="nested-functions-and-methods",
    ),
])
def test_incremental_review_rechecks_importers_of_changed_signature(
    repo, tmp_path_factory, monkeypatch, provider, connection, declaration, recheck,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    billing = "packages/api-client/backend/shop/billing.py"
    checkout = "packages/api-client/backend/shop/checkout.py"
    script = "packages/api-client/backend/shop/script.py"
    same_module = "same_module.py"
    qualified = "qualified.py"
    unrelated = "unrelated.py"
    helpers = "def rate():\n    return 5\n"
    commit(repo, {"mortis.toml": "[review]\nexclusions = 'private.py'\n",
                  "private.py": "private = 1\n",
                  billing: "def total(amount):\n    return amount\n" + helpers,
                  checkout: "from .billing import total as quote\nprice = quote(10)\n",
                  script: "from billing import total\nprice = total(10)\n",
                  same_module: "from shop.billing import rate\ntax = rate()\n",
                  qualified: "import shop.billing as billing\nprice = billing.total(10)\n",
                  unrelated: "items = 1\n"})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {billing: "def total(amount, currency):\n    return amount\n" + helpers,
                  checkout: "from .billing import total as quote\nprice = quote(10, 'USD')\n",
                  script: "from billing import total\nprice = total(10, 'USD')\n",
                  same_module: "from shop.billing import rate\ntax = rate() * 2\n",
                  qualified: "import shop.billing as billing\nprice = billing.total(10, 'USD')\n",
                  unrelated: "items = 2\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict,
              "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == sorted([billing, checkout, script, same_module, qualified, unrelated])
    commit(repo, {billing: declaration + helpers, "private.py": "if\n"})
    analysis = provider[0]["analysis"]
    analysis.clear()
    second = review_commits(repo, **kwargs)
    expected = sorted([billing, checkout, script, qualified] if recheck else [billing])
    assert second["comparison"]["strategy"] == "incremental"
    assert paths(second, "completed") == expected
    assert sorted(unit["path"] for batch in analysis for unit in batch) == expected
    assert paths(second, "reused") == sorted([same_module, unrelated] if recheck else [
        checkout, script, same_module, qualified, unrelated,
    ])


@pytest.mark.parametrize(("before", "after", "call", "recheck"), [
    ("amount, currency='USD'", "amount, denomination='USD'", "total(10, currency='JPY')", True),
    ("amount, *, currency='USD'", "amount", "total(10, currency='JPY')", True),
    ("amount, currency='USD'", "amount, *, currency='USD'", "total(10, 'JPY')", True),
    ("amount, currency='USD'", "amount, tax=0, currency='USD'", "total(10, 'JPY')", True),
    ("amount, *, currency='USD'", "amount, *, currency='EUR', tax=0", "total(10, currency='JPY')", False),
    ("*items, amount=0", "amount=0, *items", "total(1, amount=2)", True),
    ("amount=0, /, **meta", "amount=0, **meta", "total(1, amount=2)", True),
    ("value=0, /, *, amount=0", "amount=0", "total(1, amount=2)", True),
    ("amount=0, /", "amount=0", "total(1)", False),
    ("amount, *items", "amount, *items, tax=0", "total(1, 2)", False),
    pytest.param("amount, currency, /", "currency, amount, /", "total(10, 'JPY')", True,
                 id="reordered-positional-only"),
    pytest.param("amount, currency, /", "amount, unit, /", "total(10, 'JPY')", False,
                 id="renamed-positional-only"),
    pytest.param("amount, currency='USD', /", "amount, unit='USD', /, currency='USD'",
                 "total(10, 'JPY')", True, id="displaced-optional-positional-only"),
    pytest.param("amount, currency='USD', /", "amount, unit='USD', /, *, currency='USD'",
                 "total(10, 'JPY')", True, id="positional-only-moved-to-keyword-only"),
    pytest.param("amount, **meta", "amount, *, quantity=1, **meta", "total(10, quantity=2)", True,
                 id="keyword-only-captures-kwargs"),
    pytest.param("amount, **meta", "amount, quantity=1, **meta", "total(10, quantity=2)", True,
                 id="positional-or-keyword-captures-kwargs"),
    pytest.param("amount, *, quantity=1, **meta", "amount, *, quantity=2, **meta", "total(10, quantity=3)", False,
                 id="same-explicit-keyword-with-kwargs"),
    pytest.param("amount, /, **meta", "amount, quantity=1, /, **meta", "total(10, quantity=2)", False,
                 id="positional-only-addition-leaves-kwargs"),
])
def test_incremental_review_tracks_argument_bindings(
    repo, tmp_path_factory, monkeypatch, provider, connection, before, after, call, recheck,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    commit(repo, {"billing.py": f"def total({before}): return amount\n"})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"checkout.py": f"from billing import total\nprice = {call}\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["checkout.py"]
    commit(repo, {"billing.py": f"def total({after}): return amount\n"})
    analysis = provider[0]["analysis"]
    analysis.clear()
    second = review_commits(repo, **kwargs)
    expected = ["billing.py", "checkout.py"] if recheck else ["billing.py"]
    assert second["comparison"]["strategy"] == "incremental"
    assert paths(second, "completed") == expected
    assert paths(second, "reused") == ([] if recheck else ["checkout.py"])
    assert sorted(unit["path"] for batch in analysis for unit in batch) == expected


@pytest.mark.parametrize(("before", "after", "caller", "recheck"), [
    pytest.param("async def total(amount): return amount\n", "def total(amount): return amount\n",
                 "async def quote(): return await total(10)\n", True, id="async-to-sync"),
    pytest.param("def total(amount): return amount\n", "async def total(amount): return amount\n",
                 "price = total(10) + 1\n", True, id="sync-to-async"),
    pytest.param("async def total(amount): return amount\n", "async def total(amount): return round(amount)\n",
                 "async def quote(): return await total(10)\n", False, id="async-body-only"),
])
def test_incremental_review_tracks_async_definition(
    repo, tmp_path_factory, monkeypatch, provider, connection, before, after, caller, recheck,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    commit(repo, {"billing.py": before})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"checkout.py": "from billing import total\n" + caller, "inventory.py": "items = 1\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict,
              "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["checkout.py", "inventory.py"]

    commit(repo, {"billing.py": after})
    analysis = provider[0]["analysis"]
    analysis.clear()
    second = review_commits(repo, **kwargs)
    assigned = ["billing.py", "checkout.py"] if recheck else ["billing.py"]
    assert second["comparison"]["strategy"] == "incremental"
    assert second["comparison"]["baseline_run_id"] == first["run_id"]
    assert paths(second, "completed") == assigned
    assert paths(second, "reused") == (["inventory.py"] if recheck else ["checkout.py", "inventory.py"])
    assert sorted(unit["path"] for batch in analysis for unit in batch) == assigned


@pytest.mark.parametrize(("definition", "module"), [
    pytest.param("if __debug__:\n    def total({params}): return amount\n", "billing", id="module-conditional"),
    pytest.param("def total({params}): return amount\n", ".billing", id="root-relative-import"),
])
def test_incremental_review_rechecks_module_scope_importer(
    repo, tmp_path_factory, monkeypatch, provider, connection, definition, module,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    commit(repo, {"__init__.py": "", "billing.py": definition.format(params="amount")})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"checkout.py": f"from {module} import total\nprice = total(10)\n", "unrelated.py": "items = 1\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["checkout.py", "unrelated.py"]

    commit(repo, {"billing.py": definition.format(params="amount, currency")})
    analysis = provider[0]["analysis"]
    analysis.clear()
    second = review_commits(repo, **kwargs)
    assert second["comparison"]["strategy"] == "incremental"
    assert paths(second, "completed") == ["billing.py", "checkout.py"]
    assert paths(second, "reused") == ["unrelated.py"]
    assert sorted(unit["path"] for batch in analysis for unit in batch) == ["billing.py", "checkout.py"]


@pytest.mark.parametrize(("parameters", "caller"), [
    pytest.param("amount, *extras", "from shop.billing import total\nprice = total(10, 2)\n", id="remove-varargs"),
    pytest.param("amount, **options", "from shop.billing import total\nprice = total(10, tax=2)\n", id="remove-kwargs"),
    pytest.param("amount, currency", "import shop.billing.rates\nprice = shop.billing.total(10, 'USD')\n",
                 id="import-submodule"),
])
def test_incremental_review_rechecks_package_callers(
    repo, tmp_path_factory, monkeypatch, provider, connection, parameters, caller,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    billing = "shop/billing/__init__.py"
    commit(repo, {"shop/__init__.py": "", billing: f"def total({parameters}): return amount\n",
                  "shop/billing/rates.py": "", "shop/billing_tools.py": ""})
    git(repo, "switch", "-qc", "topic")
    commit(repo, {"checkout.py": caller, "unrelated.py": "import shop.billing_tools\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["checkout.py", "unrelated.py"]

    commit(repo, {billing: "def total(amount): return amount\n"})
    second = review_commits(repo, **kwargs)
    assert second["comparison"]["strategy"] == "incremental"
    assert paths(second, "completed") == ["checkout.py", billing]
    assert paths(second, "reused") == ["unrelated.py"]


@pytest.mark.parametrize("failure", ["syntax", "read_limit"])
def test_incremental_review_fails_closed_when_python_caller_cannot_be_inspected(
    repo, tmp_path_factory, monkeypatch, provider, connection, failure,
):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("incremental-state")))
    commit(repo, {"billing.py": "def total(amount):\n    return amount\n", "checkout.py": "price = 0\n"})
    git(repo, "switch", "-qc", "topic")
    caller = "from billing import total\nprice = total(10)\n"
    commit(repo, {"checkout.py": caller + ("if\n" if failure == "syntax" else "")})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict,
              "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    assert paths(first, "completed") == ["checkout.py"]

    if failure == "read_limit":
        # The two dependency revisions exhaust the budget before reading the caller.
        monkeypatch.setattr(affected_callers, "MAX_OBJECT_READS", 2)
    commit(repo, {"billing.py": "def total(amount, currency):\n    return amount\n"})
    second = review_commits(repo, **kwargs)
    assert second["comparison"]["strategy"] == "full"
    assert second["comparison"]["reason"] == "python_caller_inspection_incomplete"
    assert paths(second, "completed") == ["billing.py", "checkout.py"]
    assert paths(second, "reused") == []


def test_incremental_rename_and_revert(repo, comparison_repo, provider, connection):
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": {"incremental": True}}
    review_commits(repo, **kwargs)
    git(repo, "mv", "a.py", "renamed.py")
    commit(repo, {"b.py": "b = 0\n"})
    report = review_commits(repo, **kwargs)
    assert paths(report, "selected") == ["c.py", "d.py", "e.py", "renamed.py"]
    assert report["comparison"]["strategy"] == "full"
    assert report["comparison"]["reason"] == "affected_callers_require_full_review"
    assert paths(report, "completed") == paths(report, "selected")
    assert paths(report, "reused") == []
    assert provider[0]["summary"][-1] == ["a.py", *paths(report, "selected")]


@pytest.mark.parametrize("change", ["base", "model", "partial", "force_push", "legacy", "limit"])
def test_incompatible_or_incomplete_history_does_not_waive_full_review(
    repo, comparison_repo, provider, connection, change,
):
    _, behavior = provider
    behavior["fail_summary"] = change == "partial"
    overrides = {"incremental": True, "skip_unchanged": True}
    if change == "limit":
        overrides["max_files"] = len(comparison_repo)
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": overrides}
    first = review_commits(repo, **kwargs)
    behavior["fail_summary"] = False
    if change == "base":
        git(repo, "switch", "-q", "main")
        commit(repo, {"mortis.toml": '[[review.rules.rules]]\npath = "**/*.py"\nrule = "Check numeric bounds."\n'})
        git(repo, "switch", "-q", "topic")
    elif change == "model":
        kwargs["connection"] = {**connection, "model": "other-model"}
    elif change == "legacy":
        with History(repo) as history:
            plan = json.loads(history.row(first["run_id"])["plan"])
            del plan["comparison"]
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(plan), first["run_id"]))
    if change == "force_push":
        git(repo, "reset", "--hard", "main")
        commit(repo, {file: f"{file[0]} = 2\n" for file in comparison_repo})
    elif change == "limit":
        commit(repo, {"f.py": "f = 1\n"})
    else:
        commit(repo, {"b.py": "b = 2\n"})
    result = review_commits(repo, **kwargs)
    assert paths(result, "reused") == []
    if change == "limit":
        assert result["comparison"]["strategy"] == "incremental"
        assert paths(result, "waived") == [*comparison_repo, "f.py"]
    else:
        assert result["comparison"]["strategy"] == "full"
        assert paths(result, "completed") == comparison_repo


def test_new_reuse_policy_requires_one_fresh_baseline(repo, comparison_repo, provider, connection, monkeypatch):
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict,
              "overrides": {"incremental": True, "skip_unchanged": True}}
    with monkeypatch.context() as old:
        old.setattr(comparison, "REUSE_POLICY", "python-caller-signatures/v5")
        previous = review_commits(repo, **kwargs)
    current = review_commits(repo, **kwargs)
    assert current["head_sha"] == previous["head_sha"]
    assert current["comparison"]["reason"] == "incompatible_baseline"
    assert paths(current, "completed") == comparison_repo
    next_review = review_commits(repo, **kwargs)
    assert next_review["comparison"]["strategy"] == "skipped_unchanged"
    assert next_review["comparison"]["baseline_run_id"] == current["run_id"]


def test_resume_keeps_pinned_incremental_selection(repo, comparison_repo, provider, connection, monkeypatch):
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict, "overrides": {"incremental": True}}
    first = review_commits(repo, **kwargs)
    head = commit(repo, {"b.py": "b = 2\n"})

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(service.engine, "run", interrupt)
        review_commits(repo, **kwargs)
    with History(repo) as history:
        run = history.list()[0]
        saved = json.loads(history.row(run["id"])["plan"])
        assert saved["comparison"]["baseline_run_id"] == first["run_id"]
        assert not run["finished"]

    commit(repo, {"c.py": "c = 3\n"})
    review_commits(repo, **kwargs)
    result = review_local(repo, connection=connection, get_credentials=dict, resume=run["id"])
    assert result["head_sha"] == head and result["comparison"]["baseline_run_id"] == first["run_id"]
    assert paths(result, "completed") == ["b.py"]


def test_selected_files_without_batches_load_credentials_for_the_summary(repo, comparison_repo, provider, connection,
                                                                          monkeypatch):
    requests, _ = provider
    planned = service.plan_snapshot

    def failed_planning(*args, **kwargs):
        plan = planned(*args, **kwargs)
        for item in plan.selected:
            item.error, item.units = "Fixture planning failure", []
        plan.units, plan.batches = [], []
        return plan

    monkeypatch.setattr(service, "plan_snapshot", failed_planning)
    loaded = []
    report = review_commits(repo, base="main", connection=connection,
                            get_credentials=lambda: loaded.append(True) or {})
    assert loaded == [True] and requests["analysis"] == []
    assert requests["summary"] == [comparison_repo] and report["summary"]["status"] == "completed"


def test_deadline_during_planning_still_saves_a_deadline_report(repo, comparison_repo, provider, connection, monkeypatch):
    requests, _ = provider
    planned, clock = service.plan_snapshot, service.time.monotonic

    def slow_planning(snap, options, stopped, **kwargs):
        monkeypatch.setattr(service.time, "monotonic", lambda: clock() + 10**6)
        return planned(snap, options, stopped, **kwargs)

    monkeypatch.setattr(service, "plan_snapshot", slow_planning)
    report = review_commits(repo, base="main", connection=connection, get_credentials=lambda: {},
                            overrides={"timeout_seconds": 60})
    assert requests["analysis"] == [] and report["status"] == "failed"
    assert report["units"] and all(unit["error"] == "deadline" for unit in report["units"])
    with History(repo) as history:
        assert history.report(report["run_id"])["status"] == "failed"


def test_resume_after_the_time_limit_keeps_validated_results(repo, comparison_repo, provider, connection, monkeypatch):
    requests, behavior = provider
    behavior["report_finding"] = True
    run_engine = service.engine.run

    def interrupt(*args, **kwargs):
        run_engine(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(service.engine, "run", interrupt)
        review_commits(repo, base="main", connection=connection, get_credentials=dict, overrides={"timeout_seconds": 60})
    assert requests["analysis"]
    requests["analysis"].clear()
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        with history.db:
            history.db.execute("UPDATE runs SET started = started - 3600")

    report = review_local(repo, connection=connection, get_credentials=dict, resume=run_id)
    assert requests["analysis"] == [] and paths(report, "completed") == comparison_repo
    # Assessment needs a new request, which the expired limit refuses; the candidate stays visible.
    assert report["status"] == "partial" and [row["status"] for row in report["candidates"]] == ["failed"]


def test_resume_of_a_run_planned_before_key_files_were_excluded_never_sends_them(
        repo, comparison_repo, provider, connection, monkeypatch):
    commit(repo, {"deploy/id_rsa": "fixture key\n"})
    kwargs = {"base": "main", "connection": connection, "get_credentials": dict}
    requests, _ = provider
    run_engine = service.engine.run

    def interrupt(*args, **kwargs):
        run_engine(*args, **kwargs)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(file_policy, "VERSION", 3)
        patch.setattr(file_policy, "PATH_PATTERNS", [p for p in file_policy.PATH_PATTERNS if p != "**/id_rsa"])
        patch.setattr(file_policy, "key_file", lambda name: False)
        patch.setattr(service.engine, "run", interrupt)
        review_commits(repo, **kwargs)
    assert "deploy/id_rsa" in {unit["path"] for units in requests["analysis"] for unit in units}
    requests["analysis"].clear()
    with History(repo) as history:
        run_id = history.list()[0]["id"]

    report = review_local(repo, connection=connection, get_credentials=dict, resume=run_id)
    assert report["status"] == "completed" and sorted(paths(report, "completed")) == comparison_repo
    assert "deploy/id_rsa" in {row["path"] for row in report["excluded_files"]}
    assert "deploy/id_rsa" not in {unit["path"] for units in requests["analysis"] for unit in units}


def test_test_look_choice_is_part_of_the_comparison_signature(repo, comparison_repo, provider, connection):
    def review(**overrides):
        return review_commits(repo, base="main", connection=connection, get_credentials=dict, overrides=overrides)

    # A default review signs its test look as off, so a default incremental review can reuse it.
    assert "test_look" in review()
    commit(repo, {"a.py": "a = 2\n"})
    assert review(incremental=True)["comparison"]["strategy"] == "incremental"
    # An explicit test look needs a baseline with the same choice.
    commit(repo, {"b.py": "b = 2\n"})
    explicit = review(incremental=True, test_look=True)
    assert explicit["comparison"] == {**explicit["comparison"], "strategy": "full", "reason": "incompatible_baseline"}
    assert explicit["test_look"]["status"] == "completed"
    commit(repo, {"c.py": "c = 2\n"})
    assert review(incremental=True, test_look=True)["comparison"]["strategy"] == "incremental"
