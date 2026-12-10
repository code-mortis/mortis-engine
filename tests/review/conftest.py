import os

import pytest

from .git_helpers import git


@pytest.fixture(autouse=True)
def isolated_user_configuration(tmp_path_factory, monkeypatch):
    # Worktree snapshots read the user's global Git ignore file; keep the developer's out of tests.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg-config")))


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-qb", "main")
    return tmp_path
