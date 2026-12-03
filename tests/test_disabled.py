"""The disabled file: an off switch that lives outside the process.

conftest points both paths into the test's tmp_path, so every test here
starts switched on and creates the file it needs.
"""

import pytest

from hypruse import safety, server, verbs


@pytest.fixture
def user_file(tmp_path):
    return tmp_path / "user-disabled"


def test_switched_on_without_a_disabled_file():
    assert safety.disabled_by() is None
    safety.guard_enabled()


def test_the_user_file_switches_hypruse_off(user_file):
    user_file.touch()
    assert safety.disabled_by() == user_file
    with pytest.raises(safety.DisabledError, match="switched off"):
        safety.guard_enabled()


def test_the_user_file_defaults_under_xdg_state_home(monkeypatch, tmp_path):
    monkeypatch.delenv("HYPRUSE_DISABLED_FILE")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert safety.user_disabled_file() == tmp_path / "state" / "hypruse" / "disabled"


def test_the_system_file_wins_whatever_the_environment_says(monkeypatch, tmp_path):
    # the process being switched off controls its own environment, so the
    # system file must not depend on it
    safety.SYSTEM_DISABLED_FILE.touch()
    monkeypatch.setenv("HYPRUSE_DISABLED_FILE", str(tmp_path / "elsewhere"))
    assert safety.disabled_by() == safety.SYSTEM_DISABLED_FILE


def test_a_path_that_cannot_be_checked_counts_as_disabled(monkeypatch, tmp_path):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    monkeypatch.setenv("HYPRUSE_DISABLED_FILE", str(blocked / "disabled"))
    blocked.chmod(0)
    try:
        assert safety.disabled_by() == blocked / "disabled"
    finally:
        blocked.chmod(0o700)


def test_a_verb_is_refused_while_disabled(user_file, capsys):
    user_file.touch()
    assert verbs.main(["desktop"]) == verbs.EXIT_REFUSED
    assert "switched off" in capsys.readouterr().err


@pytest.mark.parametrize("verb", ["replay", "a11y"])
def test_owner_verbs_that_act_are_refused_while_disabled(user_file, verb):
    user_file.touch()
    assert verbs.main([verb]) == verbs.EXIT_REFUSED


def test_stop_still_runs_while_disabled(user_file, monkeypatch):
    from hypruse import cli

    user_file.touch()
    monkeypatch.setattr(cli, "stop", lambda: 0)
    assert verbs.main(["stop"]) == verbs.EXIT_OK


def test_a_running_server_refuses_tool_calls_once_disabled(user_file):
    calls = []
    wrapped = server._one_at_a_time(lambda: calls.append("ran") or "ok")
    assert wrapped() == "ok"
    user_file.touch()
    with pytest.raises(server._tool_error_class(), match="switched off"):
        wrapped()
    assert calls == ["ran"]


def test_the_server_does_not_start_while_disabled(user_file, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(server.sys, "argv", ["hypruse"])

    class Pipe:
        def isatty(self):
            return False

    monkeypatch.setattr(server.sys, "stdin", Pipe())
    monkeypatch.setattr(server.mcp, "run", lambda: pytest.fail("the server started"))
    user_file.touch()
    with pytest.raises(SystemExit) as exited:
        server.main()
    assert exited.value.code == verbs.EXIT_REFUSED
    assert not (tmp_path / "hypruse" / "state.json").exists()
