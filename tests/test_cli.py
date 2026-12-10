"""Тесты интерфейса командной строки первого этапа."""

from pathlib import Path

import pytest

from src.main import create_parser, main

ARGUMENT_ERROR_EXIT_STATUS = 2


@pytest.mark.parametrize(
    "input_flag,output_flag", [("--input", "--output"), ("-i", "-o")]
)
def test_parse_paths(input_flag: str, output_flag: str) -> None:
    """Разобрать пути с полными и короткими ключами."""
    args = create_parser().parse_args(
        [input_flag, "examples/input.cfg", output_flag, "output/result.json"]
    )

    assert args.input == Path("examples/input.cfg")
    assert args.output == Path("output/result.json")


@pytest.mark.parametrize(
    "provided,missing",
    [("--output", "--input"), ("--input", "--output")],
)
def test_required_paths(
    provided: str, missing: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Отклонить вызов без каждого из обязательных ключей."""
    with pytest.raises(SystemExit) as exc_info:
        create_parser().parse_args([provided, "file.txt"])

    assert exc_info.value.code == ARGUMENT_ERROR_EXIT_STATUS
    assert capsys.readouterr().err.rstrip().endswith(missing)


def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Вывести справку и завершиться с нулевым кодом."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 0
    assert "-i" in captured.out
    assert "--input" in captured.out
    assert "-o" in captured.out
    assert "--output" in captured.out
    assert captured.err == ""


def test_translation_is_unavailable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Сообщить о незавершённой реализации и не создать результат."""
    input_path = tmp_path / "input.cfg"
    input_path.write_text("1\n", encoding="utf-8")
    output_path = tmp_path / "result.json"

    status = main(["-i", str(input_path), "-o", str(output_path)])
    captured = capsys.readouterr()

    assert status != 0
    assert captured.out == ""
    assert "Трансляция ещё не реализована." in captured.err
    assert not output_path.exists()
