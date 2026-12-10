"""Вычисление значений и константных выражений из дерева Lark."""

from collections.abc import Mapping
from copy import deepcopy
from math import isfinite

from lark import Token, Tree

from src.operations import ConfigValue, apply_operation


class ConfigSemanticError(ValueError):
    """Ошибка обработки синтаксически корректной конфигурации."""

    def __init__(self, message: str, token: Token | None = None) -> None:
        """Сохранить координаты токена, если они доступны."""
        self.line = token.line if token is not None else None
        self.column = token.column if token is not None else None
        if self.line is not None and self.column is not None:
            message = f"Строка {self.line}, столбец {self.column}. {message}"
        super().__init__(message)


def _convert_number(node: Tree) -> int | float:
    """Преобразовать исходный литерал в целое или конечное дробное число."""
    (literal,) = node.children
    converter = float if "." in literal or "e" in literal.lower() else int
    try:
        value = converter(literal)
    except (ValueError, OverflowError) as error:
        raise ConfigSemanticError(
            "Не удалось преобразовать числовой литерал.", literal
        ) from error

    if isinstance(value, float) and not isfinite(value):
        raise ConfigSemanticError(
            "Числовой литерал даёт неконечное значение float.", literal
        )
    return value


def _evaluate_array(
    node: Tree, constants: Mapping[str, ConfigValue]
) -> list[ConfigValue]:
    """Рекурсивно собрать список элементов в исходном порядке."""
    return [_evaluate_value(element, constants) for element in node.children]


def resolve_constant(
    name: str, constants: Mapping[str, ConfigValue]
) -> ConfigValue:
    """Получить значение по имени, отделив вложенные списки от таблицы."""
    try:
        value = constants[str(name)]
    except KeyError as error:
        token = name if isinstance(name, Token) else None
        raise ConfigSemanticError(
            f"Неизвестная константа «{name}».", token
        ) from error
    return deepcopy(value)


def _evaluate_expression(
    node: Tree, constants: Mapping[str, ConfigValue]
) -> ConfigValue:
    """Вычислить аргументы и вернуть результат операции."""
    operation, *operands = node.children
    arguments = [_evaluate_value(operand, constants) for operand in operands]
    try:
        return apply_operation(operation, arguments)
    except TypeError as error:
        raise ConfigSemanticError(str(error), operation) from error
    except ZeroDivisionError as error:
        raise ConfigSemanticError("Деление на ноль.", operation) from error
    except OverflowError as error:
        message = f"Неконечный результат или переполнение для «{operation}»."
        raise ConfigSemanticError(message, operation) from error


def _evaluate_value(
    node: Tree, constants: Mapping[str, ConfigValue]
) -> ConfigValue:
    """Передать узел обработчику соответствующего типа значения."""
    match node.data:
        case "number":
            return _convert_number(node)
        case "array":
            return _evaluate_array(node, constants)
        case "reference":
            (name,) = node.children
            return resolve_constant(name, constants)
        case "expression":
            return _evaluate_expression(node, constants)
        case _:
            raise TypeError(f"Неизвестный узел значения «{node.data}».")


def _declare_constant(node: Tree, constants: dict[str, ConfigValue]) -> None:
    """Проверить уникальность имени и записать обработанное значение."""
    token, value = node.children
    name = str(token)
    if name in constants:
        raise ConfigSemanticError(f"Константа «{name}» уже объявлена.", token)
    constants[name] = _evaluate_value(value, constants)


def collect_constants(tree: Tree) -> dict[str, ConfigValue]:
    """Обработать объявления документа по порядку и вернуть новую таблицу."""
    constants: dict[str, ConfigValue] = {}
    for declaration in tree.children[:-1]:
        _declare_constant(declaration, constants)
    return constants


def evaluate_tree(tree: Tree) -> ConfigValue:
    """Обработать объявления и вернуть итоговое значение дерева parse_config."""
    constants = collect_constants(tree)
    return _evaluate_value(tree.children[-1], constants)
