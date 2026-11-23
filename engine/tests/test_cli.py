import pytest

from stratejaiz.cli import main


@pytest.mark.parametrize("command", ["demo", "serve"])
def test_every_command_creates_var_and_reports_not_implemented(command, tmp_path, monkeypatch):
    var_dir = tmp_path / "var"
    monkeypatch.setenv("VAR_DIR", str(var_dir))

    code = main([command])

    assert code == 2
    assert var_dir.is_dir()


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
