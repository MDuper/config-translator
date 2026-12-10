"""Проверки значений Python и семантики объявлений констант."""

import sys

import pytest

from src.evaluator import (
    ConfigSemanticError,
    ConfigValue,
    _evaluate_value,
    collect_constants,
    evaluate_tree,
    resolve_constant,
)
from src.parser import parse_config


def assert_value(actual: ConfigValue, expected: ConfigValue) -> None:
    """Сравнить значения и точные типы, включая элементы списков."""
    assert type(actual) is type(expected)
    assert actual == expected
    if isinstance(actual, list) and isinstance(expected, list):
        for actual_item, expected_item in zip(actual, expected, strict=True):
            assert_value(actual_item, expected_item)


@pytest.mark.parametrize(
    "literal,expected", [("-25", -25), ("5.", 5.0), ("1e3", 1000.0)]
)
def test_number_conversion(literal: str, expected: int | float) -> None:
    """Преобразовать литерал в число нужного типа."""
    assert_value(evaluate_tree(parse_config(literal)), expected)


def test_large_integer_stays_integer() -> None:
    """Сохранить целое, превышающее диапазон конечного float."""
    literal = "9" * (sys.float_info.max_10_exp + 2)
    assert_value(evaluate_tree(parse_config(literal)), int(literal))


def test_nonfinite_number() -> None:
    """Отклонить переполнение float и указать положение литерала."""
    tree = parse_config("let limit = 10\n  -1e309")
    with pytest.raises(ConfigSemanticError, match="неконечное") as exc_info:
        evaluate_tree(tree)

    error = exc_info.value
    assert (error.line, error.column) == (2, 3)
    assert "Строка 2, столбец 3" in str(error)


def test_integer_conversion_error() -> None:
    """Сообщить о превышении действующего лимита преобразования int."""
    previous_limit = sys.get_int_max_str_digits()
    limit = sys.int_info.str_digits_check_threshold
    try:
        sys.set_int_max_str_digits(limit)
        tree = parse_config(" " + "9" * (limit + 1))
        message = "Не удалось преобразовать числовой литерал"
        with pytest.raises(ConfigSemanticError, match=message) as exc_info:
            evaluate_tree(tree)
    finally:
        sys.set_int_max_str_digits(previous_limit)

    error = exc_info.value
    assert (error.line, error.column) == (1, 2)
    assert isinstance(error.__cause__, ValueError)


@pytest.mark.parametrize(
    "source,expected",
    [
        pytest.param("{}", [], id="empty"),
        pytest.param(
            "{ 0. 2.5. -.25. 5.. 2E-3. }",
            [0, 2.5, -0.25, 5.0, 0.002],
            id="mixed",
        ),
        pytest.param(
            "{ { {}. { -2. 3.5. }. }. 1. .5. }",
            [[[], [-2, 3.5]], 1.0, 5],
            id="nested-with-ambiguous-dot",
        ),
    ],
)
def test_arrays(source: str, expected: list[ConfigValue]) -> None:
    """Сохранить типы, порядок элементов и вложенность дерева."""
    assert_value(evaluate_tree(parse_config(source)), expected)


def test_collect_constants_in_order() -> None:
    """Записать числа и вложенные массивы в порядке объявлений."""
    source = (
        "let count = 10\n"
        "let offset = -2.5\n"
        "let values = { { 1. 2. }. 3.5. }\n"
        "{ 20. 30. }"
    )
    tree = parse_config(source)
    constants = collect_constants(tree)

    assert list(constants) == ["count", "offset", "values"]
    assert_value(constants["count"], 10)
    assert_value(constants["offset"], -2.5)
    assert_value(constants["values"], [[1, 2], 3.5])
    assert_value(evaluate_tree(tree), [20, 30])


def test_constant_names_are_case_sensitive() -> None:
    """Различать два имени, которые отличаются только регистром."""
    constants = collect_constants(parse_config("let Count=10 let count=20 {}"))
    assert_value(resolve_constant("Count", constants), 10)
    assert_value(resolve_constant("count", constants), 20)


def test_resolve_reference_node() -> None:
    """Получить объявленную константу через узел reference из Lark."""
    tree = parse_config("let count=10\n?[+ count 5]")
    _, reference, _ = tree.children[-1].children
    assert_value(_evaluate_value(reference, collect_constants(tree)), 10)


def test_unknown_reference_position() -> None:
    """При ошибке поиска указать положение употребления имени."""
    tree = parse_config("let count=10\n?[+ Count 5]")
    _, reference, _ = tree.children[-1].children
    message = "Неизвестная константа «Count»"
    with pytest.raises(ConfigSemanticError, match=message) as exc_info:
        _evaluate_value(reference, collect_constants(tree))

    assert (exc_info.value.line, exc_info.value.column) == (2, 5)


def test_duplicate_declaration() -> None:
    """Отклонить повторное имя до обработки второго значения."""
    tree = parse_config("let count=10\nlet count=?[abs -10]\n0")
    message = "«count» уже объявлена"
    with pytest.raises(ConfigSemanticError, match=message) as exc_info:
        evaluate_tree(tree)

    assert (exc_info.value.line, exc_info.value.column) == (2, 5)


def test_independent_constant_tables() -> None:
    """Создавать отдельную таблицу на каждую обработку дерева."""
    first = parse_config("let count=10\n10")
    second = parse_config("let count=20\n20")

    assert_value(evaluate_tree(first), 10)
    assert_value(evaluate_tree(second), 20)
    assert_value(evaluate_tree(first), 10)
    constants = collect_constants(first)
    constants["count"] = 30
    assert_value(resolve_constant("count", collect_constants(first)), 10)


def test_resolved_array_is_independent() -> None:
    """Защитить вложенный список константы от изменения при чтении."""
    constants = collect_constants(parse_config("let values={{1.}.}\n0"))
    value = resolve_constant("values", constants)
    assert isinstance(value, list)
    (inner,) = value
    assert isinstance(inner, list)
    inner.append(2)
    assert_value(resolve_constant("values", constants), [[1]])


@pytest.mark.parametrize(
    "source",
    [
        "let count=10\n?[+ count 5]",
        "{ 1. ?[abs -10]. }",
        "let value=?[concat first second]\n0",
    ],
)
def test_expressions_are_unavailable(source: str) -> None:
    """Явно отказаться от вычисления выражения в любом контексте."""
    with pytest.raises(NotImplementedError, match="Вычисление выражений"):
        evaluate_tree(parse_config(source))
