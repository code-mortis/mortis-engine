import sys

import pytest

from mortis_engine.review import engine, planning, preview, settings, snapshots, source
from mortis_engine.schemas import ToolCall

from .git_helpers import commit, git


def contents(value, path):
    return source.read_source(value.repo, value.env, value.head_sha, path)


def supporting_sources(value, paths):
    # Legacy runs read tests only as supporting evidence; current runs also review them.
    options = {**settings.load(value.repo, value.env, value.settings_sha), "_test_target_policy": None}
    plan = planning.plan_review(value.repo, value.env, value.base_sha, value.head_sha, value.merge_base,
                                options, lambda: False)
    calls = [ToolCall(id=str(index), name="read_source", arguments={"path": path, "start_line": 1, "end_line": 1})
             for index, path in enumerate(paths)]
    notice, sources = engine.read_sources(calls, repo=value.repo, env=value.env, plan=plan, options=options,
                                         credentials={}, authorize=lambda: None, stopped=lambda: False)
    return plan, notice, sources


@pytest.mark.parametrize("mode,expected", [("worktree", "working"), ("staged", "staged"), ("commits", "original")])
def test_supporting_tests_read_the_selected_snapshot_without_becoming_targets(repo, mode, expected):
    path, untracked = "tests/test_retry.py", "tests/test_new.py"
    base = commit(repo, {"app.py": "value = 1\n", path: "assert original\n",
                         "tests/test_unchanged.py": "assert unchanged\n"})
    commit(repo, {"app.py": "value = 2\n"})
    (repo / path).write_text("assert staged\n")
    git(repo, "add", path)
    (repo / path).write_text("assert working\n")
    (repo / untracked).write_text("assert untracked\n")
    index = (repo / ".git/index").read_bytes()
    objects = sorted(p.relative_to(repo / ".git/objects") for p in (repo / ".git/objects").rglob("*") if p.is_file())
    arguments = {"base": base} if mode == "commits" else {}
    with snapshots.snapshot(repo, mode=mode, **arguments) as value:
        (repo / path).write_text("assert later_mutation\n")
        (repo / untracked).write_text("assert later_mutation\n")
        plan, notice, sources = supporting_sources(value, [path, untracked])
        assert all(not row.path.startswith("tests/") for row in plan.selected)
        assert notice["selections"][0]["reason"] == "available"
        assert {row["path"]: row["text"] for row in sources} == {
            path: f"assert {expected}", **({untracked: "assert untracked"} if mode == "worktree" else {})}
        assert notice["selections"][1]["reason"] == ("available" if mode == "worktree" else "unavailable")
    assert (repo / ".git/index").read_bytes() == index
    assert objects == sorted(p.relative_to(repo / ".git/objects") for p in (repo / ".git/objects").rglob("*") if p.is_file())
    if mode == "worktree":
        result = preview.preview_local(repo)
        exclusions = {row["path"]: row["reason"] for row in result["excluded_files"]}
        assert {path, untracked} <= {row["path"] for row in result["selected_files"]}
        assert not {path, untracked, "tests/test_unchanged.py"} & set(exclusions)


@pytest.mark.parametrize("old,new,configuration,permitted", [
    ("tests/test_old.py", "tests/test_retry.py", "", True),
    ("tests/test_privatekey.py", "tests/test_retry.py", "", False),
    ("tests/test_retry.py", "tests/test_privatekey.py", "", False),
    ("blocked/test_retry.py", "tests/test_retry.py", '[review]\nexclusions = "blocked/**"\n', False),
    ("tests/test_retry.py", "blocked/test_retry.py", '[review.rules]\nexclude = ["blocked/**"]\n', False),
    ("fixtures/test_retry.py", "tests/test_retry.py", "", False),
])
def test_worktree_supporting_test_renames_preserve_both_endpoint_exclusions(repo, old, new, configuration, permitted):
    commit(repo, {"mortis.toml": configuration, old: "assert child_count == 0\n"})
    (repo / new).parent.mkdir(parents=True, exist_ok=True)
    (repo / old).rename(repo / new)
    with snapshots.snapshot(repo, mode="worktree") as value:
        plan, notice, sources = supporting_sources(value, [new])
        assert not plan.selected
        assert notice["selections"][0]["reason"] == ("available" if permitted else "excluded")
        assert [row["text"] for row in sources] == (["assert child_count == 0"] if permitted else [])


def test_worktree_supporting_tests_keep_snapshot_admission_limits(repo, monkeypatch):
    commit(repo, {"app.py": "value = 1\n"})
    (repo / "test_new.py").write_text("assert True\n")
    monkeypatch.setattr(snapshots, "MAX_SNAPSHOT_BYTES", 8)
    with pytest.raises(ValueError, match="100 MB snapshot admission limit"), snapshots.snapshot(repo, mode="worktree"):
        pass
    monkeypatch.setattr(snapshots, "MAX_SOURCE_BYTES", 11)
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert "20 MB read limit" in value.unavailable["test_new.py"]
        plan, _notice, sources = supporting_sources(value, ["test_new.py"])
        assert not plan.selected and not sources


def test_worktree_includes_staged_unstaged_and_untracked_with_immutable_sources(repo, tmp_path):
    original = commit(repo, {"app.py": "original\n", "removed.py": "gone\n"})
    (repo / "app.py").write_text("staged\n")
    git(repo, "add", "app.py")
    (repo / "app.py").write_text("working\n")
    (repo / "extra.py").write_text("untracked\n")
    (repo / "removed.py").unlink()
    index = (repo / ".git/index").read_bytes()
    objects_before = sorted(p.relative_to(repo / ".git/objects") for p in (repo / ".git/objects").rglob("*") if p.is_file())
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert value.base_sha == value.settings_sha == value.merge_base == original
        assert contents(value, "app.py") == "working\n"
        assert contents(value, "extra.py") == "untracked\n"
        (repo / "app.py").write_text("later mutation\n")
        assert contents(value, "app.py") == "working\n"
        with pytest.raises(ValueError, match="missing"):
            contents(value, "removed.py")
    assert (repo / ".git/index").read_bytes() == index
    assert git(repo, "rev-parse", "HEAD") == original
    assert objects_before == sorted(p.relative_to(repo / ".git/objects") for p in (repo / ".git/objects").rglob("*") if p.is_file())


def test_staged_snapshot_uses_index_only_and_retains_renames(repo):
    commit(repo, {"old.py": "original\n", "keep.py": "keep\n"})
    git(repo, "mv", "old.py", "new.py")
    (repo / "new.py").write_text("staged\n")
    git(repo, "add", "new.py")
    (repo / "new.py").write_text("working\n")
    (repo / "untracked.py").write_text("new\n")
    with snapshots.snapshot(repo, mode="staged") as value:
        assert contents(value, "new.py") == "staged\n"
        assert contents(value, "keep.py") == "keep\n"
        for missing in ("old.py", "untracked.py"):
            with pytest.raises(ValueError, match="missing"):
                contents(value, missing)


def test_staged_omits_intent_to_add_but_keeps_staged_empty_files(repo):
    commit(repo, {"app.py": "value = 1\n"})
    (repo / "draft.py").write_text("draft = 2\n")
    (repo / "empty.py").touch()
    git(repo, "add", "-N", "draft.py")
    git(repo, "add", "empty.py")
    index = (repo / ".git/index").read_bytes()

    staged = preview.preview_local(repo, mode="staged")
    assert [(row["path"], row["status"], row["source_bytes"]) for row in staged["selected_files"]] == [
        ("empty.py", "A", 0),
    ]
    worktree = preview.preview_local(repo)
    assert [row["path"] for row in worktree["selected_files"]] == ["draft.py", "empty.py"]
    assert (repo / ".git/index").read_bytes() == index


@pytest.mark.parametrize("old_name,new_name", [
    ("component.py", "component.py/value.py"),
    ("component.py/value.py", "component.py"),
])
@pytest.mark.parametrize("excluded", [False, True])
def test_worktree_file_and_directory_replacements(repo, old_name, new_name, excluded):
    commit(repo, {"app.py": "value = 1\n", old_name: "old = 1\n"})
    if excluded:
        git(repo, "update-index", "--skip-worktree", old_name)
    old, new = repo / old_name, repo / new_name
    old.unlink()
    if old.parent != repo:
        old.parent.rmdir()
    new.parent.mkdir(exist_ok=True)
    new.write_text("new = 2\n")
    (repo / "app.py").write_text("value = 2\n")
    index = (repo / ".git/index").read_bytes()

    overrides = {"rules": {"exclude": [old_name]}} if excluded else None
    result = preview.preview_local(repo, overrides=overrides)
    assert not result["errors"]
    assert [(row["path"], row["status"]) for row in result["selected_files"]] == [
        ("app.py", "M"), (new_name, "A"),
    ]
    reasons = {row["path"]: row["reason"] for row in result["excluded_files"]}
    assert reasons[old_name] == ("rule_exclusion" if excluded else "deleted")
    assert (repo / ".git/index").read_bytes() == index


def test_full_tree_uses_target_ref_and_empty_ancestor(repo):
    base = commit(repo, {"main.py": "main\n"})
    git(repo, "checkout", "-qb", "feature")
    target = commit(repo, {"feature.py": "feature\n"})
    (repo / "feature.py").write_text("uncommitted\n")
    with snapshots.snapshot(repo, mode="all", head="feature", base="main") as value:
        assert value.settings_sha == base
        assert value.base_sha == value.merge_base
        assert source.merge_base(value.repo, value.env, value.base_sha, value.head_sha) == value.base_sha
        assert contents(value, "main.py") == "main\n"
        assert contents(value, "feature.py") == "feature\n"
        assert source.git(value.repo, value.env, "ls-tree", value.base_sha) == ""
        assert source.git(value.repo, value.env, "rev-parse", value.head_sha + "^{tree}").strip() == git(repo, "rev-parse", target + "^{tree}")


def test_snapshot_cache_retains_synthetic_objects_without_mutating_original(repo, tmp_path):
    commit(repo, {"app.py": "original\n"})
    (repo / "app.py").write_text("snapshot\n")
    cache = tmp_path / "private-cache"
    with snapshots.snapshot(repo, mode="worktree", object_cache=cache) as value:
        pinned = value.head_sha
        with source.local_repository(repo, object_cache=cache) as (other, other_env):
            assert source.read_source(other, other_env, pinned, "app.py") == "snapshot\n"
    (repo / "app.py").write_text("later\n")
    with source.local_repository(repo, object_cache=cache) as (isolated, env):
        assert source.resolve_commit(isolated, env, pinned) == pinned
        assert source.read_source(isolated, env, pinned, "app.py") == "snapshot\n"
    assert cache.stat().st_mode & 0o777 == 0o700


def test_untracked_exclusions_happen_before_source_reads_and_git_ignores_are_respected(repo, monkeypatch):
    commit(repo, {"app.py": "x=1\n", ".gitignore": "ignored.py\n"})
    for name in (".env", "AGENTS.md", "ssh-private-key.py", "ignored.py", "info-excluded.py"):
        (repo / name).write_text("must not be ingested\n")
    (repo / ".git/info/exclude").write_text("info-excluded.py\n")
    seen = []
    original_read = snapshots._worktree_bytes

    def observed_read(root, path):
        seen.append(path)
        return original_read(root, path)

    monkeypatch.setattr(snapshots, "_worktree_bytes", observed_read)
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "x=1\n"
        assert set(seen).isdisjoint({".env", "AGENTS.md", "ssh-private-key.py", "ignored.py", "info-excluded.py"})
        assert {e["path"] for e in value.excluded} >= {".env", "AGENTS.md", "ssh-private-key.py"}
        for path in (".env", "AGENTS.md", "ssh-private-key.py", "ignored.py", "info-excluded.py"):
            with pytest.raises(ValueError):
                contents(value, path)


@pytest.mark.parametrize("variable", ["XDG_CONFIG_HOME", "HOME"])
def test_worktree_respects_the_default_global_ignore_file(repo, tmp_path_factory, monkeypatch, variable):
    commit(repo, {"app.py": "x=1\n"})
    (repo / ".git/info/exclude").write_text("info-excluded.py")
    home = tmp_path_factory.mktemp("home")
    dotfiles = home / "dotfiles"
    dotfiles.mkdir()
    (dotfiles / "ignore").write_text(".idea/\nscratch.py\n")
    configuration = home / ".config/git"
    configuration.mkdir(parents=True)
    (configuration / "ignore").symlink_to(dotfiles / "ignore")
    monkeypatch.setenv("HOME", str(home))
    if variable == "XDG_CONFIG_HOME":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    else:
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    (repo / ".idea").mkdir()
    for name in (".idea/workspace.xml", "scratch.py", "info-excluded.py", "kept.py"):
        (repo / name).write_text("y=2\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "kept.py") == "y=2\n"
        for path in (".idea/workspace.xml", "scratch.py", "info-excluded.py"):
            with pytest.raises(ValueError):
                contents(value, path)


def test_worktree_repository_exclude_overrides_the_global_ignore_file(repo, tmp_path_factory, monkeypatch):
    commit(repo, {"app.py": "x=1\n"})
    config = tmp_path_factory.mktemp("config")
    (config / "git").mkdir()
    (config / "git/ignore").write_text("*.txt\n!private.py")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    (repo / ".git/info/exclude").write_text("!important.txt\nprivate.py\n")
    for name in ("important.txt", "other.txt", "private.py"):
        (repo / name).write_text("y=2\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "important.txt") == "y=2\n"
        for path in ("other.txt", "private.py"):
            with pytest.raises(ValueError):
                contents(value, path)


@pytest.mark.parametrize("location", [".gitconfig", ".config/git/config"])
def test_worktree_respects_a_configured_global_ignore_file_instead_of_the_default(repo, tmp_path_factory, monkeypatch,
                                                                                  location):
    commit(repo, {"app.py": "x=1\n"})
    home = tmp_path_factory.mktemp("home")
    (home / ".config/git").mkdir(parents=True)
    (home / ".config/git/ignore").write_text("default.py\n")
    (home / ".gitignore_global").write_text("configured.py\n")
    (home / ".gitconfig").write_text("")
    (home / location).write_text("[core]\n\texcludesFile = ~/.gitignore_global\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.delenv("GIT_CONFIG_GLOBAL")
    for name in ("configured.py", "default.py"):
        (repo / name).write_text("y=2\n")
    # A repository cannot choose which file on this computer Mortis reads.
    git(repo, "config", "core.excludesFile", str(home / ".config/git/ignore"))
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "default.py") == "y=2\n"
        with pytest.raises(ValueError):
            contents(value, "configured.py")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot create these names.")
@pytest.mark.parametrize("name", ["a\\b.py", "Icon\r", "bad\x1b[31m.py"])
def test_untracked_invalid_path_is_excluded_without_stopping_the_snapshot(repo, name):
    commit(repo, {"app.py": "x=1\n"})
    (repo / name).write_text("y=2\n")
    (repo / "kept.py").write_text("z=3\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "kept.py") == "z=3\n"
        assert {"path": name, "reason": "excluded"} in value.excluded


def test_filters_hooks_fsmonitor_and_environment_do_not_execute(repo, tmp_path, monkeypatch):
    commit(repo, {"app.py": "initial\n", ".gitattributes": "*.py filter=unsafe\n"})
    marker = tmp_path / "executed"
    for option in ("filter.unsafe.clean", "filter.unsafe.smudge", "core.fsmonitor", "diff.external"):
        git(repo, "config", option, f"touch {marker}")
    hook = repo / ".git/hooks/post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    hook.chmod(0o755)
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "not-the-index"))
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.fsmonitor")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", f"touch {marker}")
    (repo / "app.py").write_text("working\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "working\n"
    assert not marker.exists()


def test_symlink_targets_are_never_read(repo, tmp_path):
    commit(repo, {"app.py": "initial\n"})
    outside = tmp_path / "outside"
    outside.write_text("outside secret\n")
    (repo / "app.py").unlink()
    (repo / "app.py").symlink_to(outside)
    with snapshots.snapshot(repo, mode="worktree") as value, pytest.raises(ValueError, match="regular"):
        contents(value, "app.py")


def test_symlink_directory_components_reject(repo, tmp_path):
    commit(repo, {"dir/app.py": "initial\n"})
    (repo / "dir/app.py").unlink()
    (repo / "dir").rmdir()
    outside = tmp_path / "outside-dir"
    outside.mkdir()
    (outside / "app.py").write_text("outside secret\n")
    (repo / "dir").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError), snapshots.snapshot(repo, mode="worktree"):
        pass


def test_worktree_requires_no_follow_support_but_staged_remains_available(repo, monkeypatch):
    commit(repo, {"app.py": "value = 1\n"})
    monkeypatch.delattr(snapshots.os, "O_NOFOLLOW", raising=False)
    with pytest.raises(ValueError, match="safe no-follow file access"), snapshots.snapshot(repo, mode="worktree"):
        pass
    with snapshots.snapshot(repo, mode="staged") as value:
        assert contents(value, "app.py") == "value = 1\n"


def test_snapshot_cache_rejects_symlinked_parent(tmp_path):
    destination = tmp_path / "destination"
    destination.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(destination, target_is_directory=True)

    with pytest.raises(ValueError, match="parent directories without symbolic links"):
        source._object_cache(alias / "objects")
    assert list(destination.iterdir()) == []


def test_worktree_subdirectory_and_linked_worktree_use_correct_root(repo, tmp_path):
    commit(repo, {"dir/app.py": "initial\n"})
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "-qb", "feature", str(linked))
    (linked / "dir/app.py").write_text("linked working\n")
    with snapshots.snapshot(linked / "dir", mode="worktree") as value:
        assert contents(value, "dir/app.py") == "linked working\n"


def test_index_conflicts_fail_explicitly(repo):
    commit(repo, {"app.py": "original\n"})
    blob = git(repo, "rev-parse", "HEAD:app.py")
    import subprocess
    subprocess.run(["git", "update-index", "--index-info"], cwd=repo,
                   input=f"0 {'0' * 40}\tapp.py\n100644 {blob} 1\tapp.py\n100644 {blob} 2\tapp.py\n".encode(), check=True)
    with pytest.raises(ValueError, match="unmerged"), snapshots.snapshot(repo, mode="staged"):
        pass


def test_private_cache_permissions_are_required(repo, tmp_path):
    commit(repo, {"app.py": "initial\n"})
    cache = tmp_path / "public-cache"
    cache.mkdir(mode=0o755)
    with pytest.raises(ValueError, match="private"), snapshots.snapshot(repo, mode="worktree", object_cache=cache):
        pass


def test_split_index_is_read_from_private_copy(repo):
    commit(repo, {"app.py": "initial\n"})
    git(repo, "update-index", "--split-index")
    index = (repo / ".git/index").read_bytes()
    (repo / "app.py").write_text("working\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "working\n"
    assert (repo / ".git/index").read_bytes() == index


def test_sparse_checkout_omissions_preserve_committed_files(repo):
    commit(repo, {"keep/app.py": "keep\n", "omitted/app.py": "omitted\n"})
    git(repo, "sparse-checkout", "init", "--cone")
    git(repo, "sparse-checkout", "set", "keep")
    assert not (repo / "omitted/app.py").exists()
    (repo / "keep/app.py").write_text("modified\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "keep/app.py") == "modified\n"
        assert contents(value, "omitted/app.py") == "omitted\n"


def test_commit_comparison_preserves_merge_base_and_ref_inputs(repo):
    ancestor = commit(repo, {"app.py": "ancestor\n"})
    git(repo, "checkout", "-qb", "feature")
    head = commit(repo, {"app.py": "feature\n"})
    git(repo, "checkout", "main")
    base = commit(repo, {"main.py": "main-only\n"})
    with snapshots.snapshot(repo, mode="commits", base="main", head="feature") as value:
        assert value.base_sha == value.settings_sha == base
        assert value.head_sha == head
        assert value.merge_base == ancestor


@pytest.mark.parametrize("arguments", [
    {"mode": "unknown"}, {"mode": "commits"},
    {"mode": "worktree", "base": "main"}, {"mode": "staged", "head": "other"},
])
def test_invalid_mode_combinations_fail_before_snapshot(repo, arguments):
    commit(repo, {"app.py": "initial\n"})
    with pytest.raises(ValueError), snapshots.snapshot(repo, **arguments):
        pass


def test_only_changed_tracked_bodies_are_written_to_the_snapshot(repo, monkeypatch):
    commit(repo, {"unchanged.py": "same\n", "changed.py": "old\n"})
    (repo / "changed.py").write_text("new\n")
    seen, read_paths = [], []
    run_git = source.git
    read_file = snapshots._worktree_bytes

    def observed(*args, **kwargs):
        if "hash-object" in args:
            seen.append(kwargs["input_bytes"])
        return run_git(*args, **kwargs)

    def read(root, path):
        read_paths.append(path)
        return read_file(root, path)

    monkeypatch.setattr(source, "git", observed)
    monkeypatch.setattr(snapshots, "_worktree_bytes", read)
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "unchanged.py") == "same\n"
        assert contents(value, "changed.py") == "new\n"
    assert read_paths == ["changed.py", "unchanged.py"]
    assert seen == [b"new\n"]


def test_excluded_file_rename_preserves_origin_for_planner_scope(repo):
    from mortis_engine.review import planning, settings

    commit(repo, {"private-key.py": "hidden = 'original'\n"})
    (repo / "private-key.py").rename(repo / "public.py")
    with snapshots.snapshot(repo, mode="worktree") as value:
        options = settings.load(value.repo, value.env, value.settings_sha)
        plan = planning.plan_review(value.repo, value.env, value.base_sha, value.head_sha, value.merge_base, options, lambda: False)
        assert not plan.selected
        assert any(item.get("old_path") == "private-key.py" for item in plan.exclusions)


def test_worktree_includes_changes_hidden_by_assume_unchanged(repo):
    commit(repo, {"app.py": "original\n"})
    git(repo, "update-index", "--assume-unchanged", "app.py")
    index = (repo / ".git/index").read_bytes()
    (repo / "app.py").write_text("hidden modification\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "hidden modification\n"
    assert (repo / ".git/index").read_bytes() == index


def test_object_store_and_cache_paths_support_unicode_spaces_and_colons(tmp_path):
    repository = tmp_path / "proyecto ñ: con espacios"
    repository.mkdir()
    git(repository, "init", "-qb", "main")
    commit(repository, {"app.py": "original\n"})
    (repository / "app.py").write_text("working\n")
    cache = tmp_path / "caché: privado"
    with snapshots.snapshot(repository, mode="worktree", object_cache=cache) as value:
        pinned = value.head_sha
        assert contents(value, "app.py") == "working\n"
    with source.local_repository(repository, object_cache=cache) as (repo, env):
        assert source.read_source(repo, env, pinned, "app.py") == "working\n"


def test_trusted_custom_exclusions_block_reads_and_snapshot_cache_ingestion(repo, tmp_path, monkeypatch):
    import zlib

    configuration = '[review]\nexclusions = "skip.py"\n[review.rules]\nexclude = ["blocked/**"]\n'
    commit(repo, {"mortis.toml": configuration, "skip.py": "old excluded reference\n", "app.py": "old\n"})
    (repo / "skip.py").write_text("must-never-be-cached-modified-excluded\n")
    (repo / "blocked").mkdir()
    (repo / "blocked/new.py").write_text("must-never-be-cached-untracked-excluded\n")
    (repo / "app.py").write_text("new\n")
    (repo / "mortis.toml").write_text('[review]\nexclusions = ""\n')
    original = snapshots._worktree_bytes
    reads = []

    def observed(root, path):
        reads.append(path)
        return original(root, path)

    monkeypatch.setattr(snapshots, "_worktree_bytes", observed)
    cache = tmp_path / "cache"
    with snapshots.snapshot(repo, mode="worktree", object_cache=cache) as value:
        assert contents(value, "app.py") == "new\n"
        assert contents(value, "skip.py") == "old excluded reference\n"
        assert {"skip.py", "blocked/new.py"}.isdisjoint(reads)
        assert {item["path"] for item in value.excluded} >= {"skip.py", "blocked/new.py"}
        assert all(b"must-never-be-cached" not in zlib.decompress(path.read_bytes())
                   for path in cache.glob("??/*") if path.is_file())


def test_worktree_snapshot_detects_same_size_content_change(repo):
    commit(repo, {"app.py": "value = 1\n"})
    (repo / "app.py").write_text("value = 2\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "value = 2\n"


def test_oversized_tracked_file_keeps_unrelated_review_units(repo, monkeypatch):
    commit(repo, {"large.py": "# " + "x" * 60 + "\n", "small.py": "port = 1\n"})
    (repo / "small.py").write_text("port = 2\n")
    monkeypatch.setattr(snapshots, "MAX_SOURCE_BYTES", 32)
    report = preview.preview_local(repo)
    assert [unit["path"] for unit in report["units"]] == ["small.py"]
    assert report["selected_files"][0]["status"] == "M"
    assert report["errors"] == [{"path": "large.py", "message": "Working-tree source exceeds the 20 MB read limit."}]
    assert not report["excluded_files"]
    with snapshots.snapshot(repo, mode="worktree") as value, pytest.raises(ValueError, match="missing"):
        contents(value, "large.py")


@pytest.mark.parametrize("old_path", ["old.py", "private-key.py"])
def test_oversized_staged_rename_retains_origin_for_preview_and_exclusions(repo, monkeypatch, old_path):
    commit(repo, {old_path: "# " + "x" * 60 + "\n"})
    git(repo, "mv", old_path, "renamed.py")
    (repo / "new.py").write_text("# " + "x" * 60 + "\n")
    monkeypatch.setattr(snapshots, "MAX_SOURCE_BYTES", 32)
    report = preview.preview_local(repo)
    assert not report["units"]
    assert [(row["path"], row["old_path"], row["status"]) for row in report["selected_files"]] == (
        [("new.py", None, "A"), ("renamed.py", old_path, "R100")] if old_path == "old.py" else [("new.py", None, "A")])
    assert report["excluded_files"] == ([] if old_path == "old.py" else [
        {"path": "renamed.py", "old_path": old_path, "reason": "mandatory_exclusion"}])


def test_worktree_snapshot_respects_text_line_endings_and_preserves_raw_bytes(repo):
    commit(repo, {".gitattributes": "app.py text eol=crlf\nraw.py -text\n",
                  "app.py": "port = 1\nkeep = 3\n", "raw.py": "raw = 1\n"})
    (repo / "app.py").unlink()
    git(repo, "checkout", "--", "app.py")
    assert (repo / "app.py").read_bytes().endswith(b"\r\n")
    assert not git(repo, "status", "--porcelain")
    assert not preview.preview_local(repo)["selected_files"]
    (repo / "app.py").write_bytes(b"port = 2\r\nkeep = 3\r\n")
    (repo / "raw.py").write_bytes(b"raw = 1\r\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        assert contents(value, "app.py") == "port = 2\nkeep = 3\n"
        assert contents(value, "raw.py") == "raw = 1\r\n"


def test_worktree_auto_text_ignores_crlf_checkout_of_normalized_content(repo):
    git(repo, "config", "core.autocrlf", "false")
    commit(repo, {".gitattributes": "*.py text=auto eol=crlf\n", "app.py": "value = 1\n"})
    app = repo / "app.py"
    app.unlink()
    git(repo, "restore", "--worktree", "--", "app.py")
    assert app.read_bytes() == b"value = 1\r\n"
    assert not git(repo, "status", "--porcelain")
    assert not preview.preview_local(repo)["selected_files"]

    app.write_bytes(b"value = 2\r\n")
    (repo / "draft.py").write_bytes(b"draft = 3\r\n")
    index = (repo / ".git/index").read_bytes()
    result = preview.preview_local(repo)
    assert [(row["path"], row["source_bytes"]) for row in result["selected_files"]] == [
        ("app.py", 10), ("draft.py", 10),
    ]
    assert (repo / ".git/index").read_bytes() == index
    git(repo, "add", "--", "app.py", "draft.py")
    assert {row["path"]: row["blob_sha"] for row in result["selected_files"]} == {
        path: git(repo, "rev-parse", f":{path}") for path in ("app.py", "draft.py")
    }


@pytest.mark.parametrize("indexed,working,canonical", [
    (b"data = 'a\x00b'\n", b"data = 'a\x00b'\r\n", b"data = 'a\x00b'\r\n"),
    (b"data = 'a\x01b'\n", b"data = 'a\x01b'\r\n", b"data = 'a\x01b'\r\n"),
    (b"data = 'a\rb'\n", b"data = 'a\rb'\r\n", b"data = 'a\rb'\r\n"),
    (b"value = 1\r\n", b"value = 2\r\n", b"value = 2\r\n"),
    (b"first = 1\r\nsecond = 2\n", b"first = 3\r\n", b"first = 3\r\n"),
    (b"data = '\xff\x00'\r\n", b"value = 2\r\n", b"value = 2\n"),
])
def test_worktree_auto_text_matches_git_binary_and_indexed_crlf(repo, indexed, working, canonical):
    git(repo, "config", "core.autocrlf", "false")
    app = repo / "app.py"
    app.write_bytes(indexed)
    commit(repo, {"keep.py": "keep = 1\n"})
    commit(repo, {".gitattributes": "*.py text=auto eol=crlf\n"})
    assert git(repo, "rev-parse", ":app.py") == snapshots.blob_sha(indexed)
    app.write_bytes(working)
    with snapshots.snapshot(repo, mode="worktree") as value:
        pinned = source.git(value.repo, value.env, "rev-parse", f"{value.head_sha}:app.py").strip()
    git(repo, "add", "--", "app.py")
    assert pinned == git(repo, "rev-parse", ":app.py") == snapshots.blob_sha(canonical)


def test_worktree_auto_text_checks_indexed_symlink_blob_without_following_link(repo):
    commit(repo, {".gitattributes": "*.py text=auto eol=crlf\n"})
    app = repo / "app.py"
    app.symlink_to("old target\r\n")
    git(repo, "add", "app.py")
    git(repo, "commit", "-qm", "symlink")
    app.unlink()
    app.write_bytes(b"value = 2\r\n")
    with snapshots.snapshot(repo, mode="worktree") as value:
        pinned = source.git(value.repo, value.env, "rev-parse", f"{value.head_sha}:app.py").strip()
    git(repo, "add", "app.py")
    assert pinned == git(repo, "rev-parse", ":app.py") == snapshots.blob_sha(b"value = 2\r\n")


def test_worktree_auto_text_reports_oversized_indexed_blob_without_dropping_other_units(repo, monkeypatch):
    commit(repo, {".gitattributes": "*.py text=auto eol=crlf\n",
                  "large.py": "# " + "x" * 60 + "\n", "small.py": "port = 1\n"})
    (repo / "large.py").write_bytes(b"value = 2\r\n")
    (repo / "small.py").write_text("port = 2\n")
    monkeypatch.setattr(snapshots, "MAX_SOURCE_BYTES", 32)

    result = preview.preview_local(repo)
    assert [unit["path"] for unit in result["units"]] == ["small.py"]
    assert result["errors"] == [{
        "path": "large.py", "message": "Indexed source exceeds the 20 MB read limit for automatic line-ending normalization.",
    }]


def test_worktree_auto_text_bounds_index_inspection_and_reuses_shared_blob_classification(repo, monkeypatch):
    shared = "# " + "x" * 32 + "\n"
    commit(repo, {".gitattributes": "*.py text=auto eol=crlf\n",
                  "a.py": shared, "b.py": shared, "c.py": "# " + "y" * 32 + "\n", "small.py": "port = 1\n"})
    for path in ("a.py", "b.py", "c.py"):
        (repo / path).write_bytes(b"value = 2\r\n")
    (repo / "small.py").write_text("port = 2\n")
    monkeypatch.setattr(snapshots, "MAX_SNAPSHOT_BYTES", 64)

    result = preview.preview_local(repo)
    assert [unit["path"] for unit in result["units"]] == ["a.py", "b.py", "small.py"]
    assert result["errors"] == [{
        "path": "c.py", "message": "Indexed source inspection exceeds the 100 MB limit for automatic line-ending normalization.",
    }]


@pytest.mark.parametrize(("mode", "flag"), [("worktree", "--others"), ("worktree", "--stage"), ("staged", "--stage")])
def test_local_snapshot_rejects_non_utf8_filenames(repo, monkeypatch, mode, flag):
    commit(repo, {"app.py": "value = 1\n"})
    run = source.subprocess.Popen

    def git_with_non_utf8_path(command, **kwargs):
        if "ls-files" in command and flag in command:
            record = b"invalid-\xff.py\0"
            if flag == "--stage":
                record = b"100644 " + b"a" * 40 + b" 0\t" + record
            command = [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({record!r})"]
        return run(command, **kwargs)

    monkeypatch.setattr(source.subprocess, "Popen", git_with_non_utf8_path)
    with pytest.raises(ValueError, match="path that is not valid UTF-8"), snapshots.snapshot(repo, mode=mode):
        pass
