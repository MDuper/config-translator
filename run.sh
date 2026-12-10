#!/bin/sh

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P) || exit 1
python="$project_dir/.venv/bin/python"

if [ ! -x "$python" ]; then
    printf 'Не найден интерпретатор .venv: %s\n' "$python" >&2
    exit 1
fi

PYTHONPATH="$project_dir${PYTHONPATH:+:$PYTHONPATH}" exec "$python" -P -m src.main "$@"
