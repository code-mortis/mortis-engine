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
                                  "server.key.1", "tls.PEM.orig.in", "server.key.", "client.pfx.old",
                                  "certs/server.key.bak1", "server.pem.~1~", "server.key.bak~1", "server.key_old",
                                  "server.key-2024", "server.pem.json", "server.key.yaml", "server.key.ts~",
                                  "#server.key#", "server.key.unknownsuffix"])
def test_review_tool_directories_and_key_copies_stay_excluded(path):
    assert file_policy.excluded(path)


def test_key_source_allowlist_stays_within_planned_source_languages():
    assert file_policy.SOURCE_SUFFIXES <= planning.CODE_SUFFIXES


def test_review_tool_pattern_stays_published_for_component_globs():
    pattern = f"**/{file_policy.REVIEW_TOOL_DIR}/**"
    assert pattern in file_policy.MANDATORY
    assert planning.rule_matches("src/.aireview/x.py", pattern)
    assert not planning.rule_matches(".github/actions/code-review/action.yml", pattern)


@pytest.mark.parametrize("path", ["deploy/id_rsa", "id_dsa", "keys/id_ecdsa", "id_ed25519", ".netrc", "home/.npmrc",
                                  ".pypirc", ".pgpass", "web/.htpasswd", "ops/prod.env", "ops/prod.env.in",
                                  "id_rsa.bak", "keys/id_rsa_backup", "id_rsa~", ".id_rsa.swp", "deploy_id_rsa",
                                  "id_ed25519_sk", "id_rsa2", ".netrc.bak", ".pgpass.old", ".NPMRC~", "ops/prod.env.bak",
                                  "prod.env~", "prod.env.local", "netrc.bak", "dotfiles/npmrc", "_netrc", "pgpass_backup",
                                  "nginx/htpasswd", "config.env/data.txt", "ops/Prod.ENV/nested/settings.yaml"])
def test_extensionless_secret_files_are_mandatory_exclusions(path):
    assert file_policy.excluded(path)


@pytest.mark.parametrize("path", ["src/environment.py", "src/id_rsa.py", "docs/env.md", "src/dotenv.ts",
                                  "src/valid_rsa.md", "src/vite.env.d.ts", "src/app.environment.yaml", "src/env/settings.yaml",
                                  "src/netrc.py", "src/mynetrc.md"])
def test_secret_file_names_leave_similar_source_eligible(path):
    assert not file_policy.excluded(path)
