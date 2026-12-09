"""New plans pin the final repair; saved runs keep the round-limit behavior they started with."""

import json

import pytest

from mortis_engine.history import History
from mortis_engine.review import engine, service

from .git_helpers import commit
from .test_execution import CONNECTION


@pytest.mark.parametrize("saved_policy", ["current", "absent", "unsupported/v99"])
def test_resume_keeps_the_saved_final_repair_policy(repo, tmp_path_factory, monkeypatch, saved_policy):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("final-repair-state")))
    base = commit(repo, {"app.py": "result = 1\n"})
    head = commit(repo, {"app.py": "result = 1 / 0\n"})
    with pytest.raises(KeyboardInterrupt), monkeypatch.context() as patch:
        patch.setattr(engine, "run", lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt))
        service.review_commits(repo, base=base, head=head, connection=CONNECTION, get_credentials=dict)
    with History(repo) as history:
        run_id = history.list()[0]["id"]
        saved = json.loads(history.row(run_id)["plan"])
        assert saved["final_repair_policy"] == engine.FINAL_REPAIR_POLICY
        if saved_policy != "current":
            del saved["final_repair_policy"]
            if saved_policy != "absent":
                saved["final_repair_policy"] = saved_policy
            with history.db:
                history.db.execute("UPDATE runs SET plan=? WHERE id=?", (json.dumps(saved), run_id))

    if saved_policy == "unsupported/v99":
        with pytest.raises(ValueError, match="final repair policy is unsupported"):
            service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
        return
    captured = []

    def capture(repo, env, plan, connection, options, *args, **kwargs):
        captured.append(options.get("_final_repair_policy"))
        raise KeyboardInterrupt

    monkeypatch.setattr(engine, "run", capture)
    with pytest.raises(KeyboardInterrupt):
        service.review_local(repo, connection=CONNECTION, get_credentials=dict, resume=run_id)
    assert captured == [engine.FINAL_REPAIR_POLICY if saved_policy == "current" else None]
