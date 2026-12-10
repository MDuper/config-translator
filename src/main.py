"""Интерфейс командной строки транслятора."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path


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
        help="путь к выходному файлу",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Разобрать аргументы и вернуть код незавершённой трансляции."""
    create_parser().parse_args(argv)
    print("Трансляция ещё не реализована.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
