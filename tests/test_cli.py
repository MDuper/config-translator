"""Тесты аргументов CLI, трансляции файлов и обработки ошибок."""

from pathlib import Path

import pytest

from src.main import create_parser, main

ARGUMENT_ERROR_EXIT_STATUS = 2
TRANSLATION_ERROR_EXIT_STATUS = 1


def assert_translation_error(
    input_path: Path,
    output_path: Path,
    capsys: pytest.CaptureFixture[str],
    message: str,
) -> str:
    """Вызвать CLI и проверить код ошибки и сообщение в stderr."""
    status = main(["-i", str(input_path), "-o", str(output_path)])
    captured = capsys.readouterr()
    assert status == TRANSLATION_ERROR_EXIT_STATUS
    assert message in captured.err
    assert "Traceback" not in captured.err
    return captured.err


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


@pytest.mark.parametrize(
    "source,output",
    [
        pytest.param(
            "let count = 10\n{ ?[+ count 5]. { 1. 2. }. }",
            "[\n    15,\n    [\n        1,\n        2\n    ]\n]\n",
            id="expression-and-nested-array",
        ),
        pytest.param("3.5", "3.5\n", id="root-number"),
    ],
)
def test_translation(
    source: str,
    output: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Перезаписать выходной файл JSON нужной формы и с отступами."""
    input_path = tmp_path / "input.cfg"
    input_path.write_text(source, encoding="utf-8")
    output_path = tmp_path / "result.json"
    output_path.write_text("старое содержимое", encoding="utf-8")

    status = main(["-i", str(input_path), "-o", str(output_path)])

    assert status == 0
    assert output_path.read_text(encoding="utf-8") == output
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "source,message,location",
    [
        pytest.param(
            "{ 1. 2 }",
            "Синтаксическая ошибка",
            "Строка 1, столбец 8",
            id="syntax",
        ),
        pytest.param(
            "\n?[/ 1 0]",
            "Семантическая ошибка",
            "Строка 2, столбец 3",
            id="semantic",
        ),
    ],
)
def test_invalid_config_preserves_output(
    source: str,
    message: str,
    location: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Сохранить прежний результат и указать положение ошибки в файле."""
    input_path = tmp_path / "input.cfg"
    input_path.write_text(source, encoding="utf-8")
    output_path = tmp_path / "result.json"
    original = b"[42]\n"
    output_path.write_bytes(original)

    stderr = assert_translation_error(input_path, output_path, capsys, message)

    assert location in stderr
    assert output_path.read_bytes() == original


@pytest.mark.parametrize(
    "payload,message",
    [
        pytest.param(None, "не найден", id="missing"),
        pytest.param(b"\xff", "некорректный UTF-8", id="invalid-utf8"),
    ],
)
def test_input_errors(
    payload: bytes | None,
    message: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Сообщить об отсутствующем или неверно закодированном входном файле."""
    input_path = tmp_path / "input.cfg"
    if payload is not None:
        input_path.write_bytes(payload)
    output_path = tmp_path / "result.json"

    assert_translation_error(input_path, output_path, capsys, message)

    assert not output_path.exists()


def test_output_write_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Сообщить об ошибке записи, если выходной путь занят каталогом."""
    input_path = tmp_path / "input.cfg"
    input_path.write_text("1", encoding="utf-8")
    output_path = tmp_path / "result.json"
    output_path.mkdir()

    message = "Не удалось записать выходной файл"
    assert_translation_error(input_path, output_path, capsys, message)
    assert output_path.is_dir()


def test_same_input_and_output_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Защитить входной файл при записи по его жёсткой ссылке."""
    input_path = tmp_path / "input.cfg"
    source = b"?[+ 1 2]\n"
    input_path.write_bytes(source)
    output_path = tmp_path / "result.json"
    output_path.hardlink_to(input_path)

    message = "Входной и выходной пути указывают на один файл"
    assert_translation_error(input_path, output_path, capsys, message)
    assert input_path.read_bytes() == source


def test_serialization_error_preserves_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Проверить запрет неконечных значений до открытия выходного файла."""
    input_path = tmp_path / "input.cfg"
    input_path.write_text("1", encoding="utf-8")
    output_path = tmp_path / "result.json"
    original = b"[]\n"
    output_path.write_bytes(original)
    monkeypatch.setattr("src.main.evaluate_tree", lambda _tree: float("inf"))

    message = "Не удалось сериализовать результат в корректный JSON"
    assert_translation_error(input_path, output_path, capsys, message)
    assert output_path.read_bytes() == original
