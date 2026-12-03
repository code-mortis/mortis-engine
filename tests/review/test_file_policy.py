import pytest

from mortis_engine.review import file_policy, planning

DEFAULT_RULES = {"layers": [{"include": [], "exclude": [], "rules": []}]}


@pytest.mark.parametrize("path", [".github/actions/code-review/action.yml", "src/api.key.ts", "src/keyboard.ts",
                                  "docs/review/notes.md", "setup.py.in", "src/server.pem.py"])
def test_narrowed_rules_keep_ordinary_files_eligible(path):
    assert not file_policy.excluded(path)
    assert planning.allowed_path(path, {}, DEFAULT_RULES)


@pytest.mark.parametrize("path", [".codereview/notes.py", "a/.aireview/b.py", "src/.AIReview/x.py",
                                  "certs/server.key", "certs/server.KEY.bak", "x/cert.pem.in", "id.p12",
                                  "config/.env.in", "server.key~", "server.key.bak~", ".server.key.swp",
                                  "server.key.1", "tls.PEM.orig.in", "server.key.", "client.pfx.old"])
def test_review_tool_directories_and_key_copies_stay_excluded(path):
    assert file_policy.excluded(path)


def test_review_tool_pattern_stays_published_for_component_globs():
    pattern = f"**/{file_policy.REVIEW_TOOL_DIR}/**"
    assert pattern in file_policy.MANDATORY
    assert planning.rule_matches("src/.aireview/x.py", pattern)
    assert not planning.rule_matches(".github/actions/code-review/action.yml", pattern)
