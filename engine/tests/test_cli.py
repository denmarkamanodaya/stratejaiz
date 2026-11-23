import pytest

from stratejaiz.cli import main


@pytest.mark.parametrize("command", ["demo", "serve"])
def test_serve_and_demo_refuse_to_start_without_their_inputs(command, tmp_path, monkeypatch):
    var_dir = tmp_path / "var"
    monkeypatch.setenv("VAR_DIR", str(var_dir))
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "missing"))

    code = main([command])

    assert code == 1
    assert var_dir.is_dir()


def test_hash_password_rejects_short_passwords(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("short\n"))

    assert main(["hash-password"]) == 1


def test_unknown_command_exits_with_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["nope"])

    assert exc.value.code == 2


def test_build_without_data_fails_with_a_clear_exit_code(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "missing"))

    assert main(["build"]) == 1


@pytest.mark.parametrize("command", ["train", "eval"])
def test_train_and_eval_refuse_to_run_before_their_inputs_exist(command, tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))

    assert main([command]) == 1
