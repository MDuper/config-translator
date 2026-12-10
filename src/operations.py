"""Операции варианта № 8 над вычисленными значениями конфигурации."""

from math import isfinite
from operator import add, mul, sub, truediv

type ConfigValue = int | float | list[ConfigValue]

_NUMERIC_OPERATIONS = {
    "+": add,
    "-": sub,
    "*": mul,
    "/": truediv,
    "abs": abs,
}


def _concat(left: ConfigValue, right: ConfigValue) -> list[ConfigValue]:
    """Объединить два списка в новый список с сохранением вложенности."""
    if not isinstance(left, list) or not isinstance(right, list):
        raise TypeError("Операция «concat» принимает два массива.")
    return left + right


def apply_operation(
    operation: str, arguments: list[ConfigValue]
) -> ConfigValue:
    """Проверить типы аргументов и выполнить допустимую грамматикой операцию."""
    if operation == "concat":
        return _concat(*arguments)

    if any(type(value) not in (int, float) for value in arguments):
        raise TypeError(f"Операция «{operation}» принимает только числа.")

    result = _NUMERIC_OPERATIONS[operation](*arguments)
    if isinstance(result, float) and not isfinite(result):
        raise OverflowError("Неконечный результат вычисления.")
    return result
