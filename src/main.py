"""Трансляция файлов учебного конфигурационного языка через CLI."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from src.evaluator import ConfigSemanticError, ConfigValue, evaluate_tree
from src.parser import ConfigSyntaxError, parse_config


class _TranslationError(Exception):
    """Ожидаемая ошибка чтения, записи или сериализации результата."""


def create_parser() -> argparse.ArgumentParser:
    """Создать парсер путей к входному и выходному файлам."""
    parser = argparse.ArgumentParser(
        prog="config-translator",
        description="Транслятор учебного конфигурационного языка в JSON.",
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        required=True,
        help="путь к входному файлу",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="путь к выходному JSON-файлу",
    )
    return parser


def _read_input(path: Path) -> str:
    """Прочитать файл в UTF-8 с диагностикой ошибок ввода."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise _TranslationError(f"Входной файл «{path}» не найден.") from error
    except UnicodeDecodeError as error:
        message = f"Входной файл «{path}» содержит некорректный UTF-8."
        raise _TranslationError(message) from error
    except OSError as error:
        message = f"Не удалось прочитать входной файл «{path}»."
        raise _TranslationError(message) from error


def _serialize_result(value: ConfigValue) -> str:
    """Подготовить JSON с отступами и завершающим переводом строки."""
    try:
        return (
            json.dumps(value, ensure_ascii=False, indent=4, allow_nan=False)
            + "\n"
        )
    except (TypeError, ValueError, RecursionError) as error:
        message = "Не удалось сериализовать результат в корректный JSON."
        raise _TranslationError(message) from error


def _same_file(input_path: Path, output_path: Path) -> bool:
    """Проверить, ведут ли пути к одному файлу, включая файловые ссылки."""
    try:
        return input_path.samefile(output_path)
    except FileNotFoundError:
        return False


def _write_output(input_path: Path, output_path: Path, content: str) -> None:
    """Записать готовый JSON в UTF-8, защитив входной файл от перезаписи."""
    try:
        if _same_file(input_path, output_path):
            raise _TranslationError(
                "Входной и выходной пути указывают на один файл."
            )
        output_path.write_text(content, encoding="utf-8")
    except OSError as error:
        message = f"Не удалось записать выходной файл «{output_path}»."
        raise _TranslationError(message) from error


def main(argv: Sequence[str] | None = None) -> int:
    """Выполнить трансляцию и вернуть код завершения для CLI."""
    args = create_parser().parse_args(argv)
    try:
        source = _read_input(args.input)
        value = evaluate_tree(parse_config(source))
        result = _serialize_result(value)
        _write_output(args.input, args.output, result)
    except ConfigSyntaxError as error:
        print(
            f"Синтаксическая ошибка в «{args.input}». {error}", file=sys.stderr
        )
    except ConfigSemanticError as error:
        print(
            f"Семантическая ошибка в «{args.input}». {error}", file=sys.stderr
        )
    except _TranslationError as error:
        print(error, file=sys.stderr)
    else:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
