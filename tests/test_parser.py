"""Проверки грамматики варианта № 8 и формы дерева разбора."""

import pytest
from lark import Token, Tree

from src.parser import ConfigSyntaxError, parse_config


def number(literal: str) -> Tree[Token]:
    """Описать ожидаемый числовой узел с исходным литералом."""
    return Tree("number", [Token("NUMBER", literal)])


def reference(name: str) -> Tree[Token]:
    """Описать ожидаемую ссылку на константу."""
    return Tree("reference", [Token("NAME", name)])


def expression(operation: str, *operands: Tree[Token]) -> Tree[Token]:
    """Описать ожидаемое выражение с операцией и аргументами."""
    token_type = "ABS" if operation == "abs" else "BINARY_OP"
    return Tree("expression", [Token(token_type, operation), *operands])


def test_number_document() -> None:
    """Сохранить конечную точку числового литерала вне массива."""
    assert parse_config(" \t5.\n") == Tree("start", [number("5.")])


def test_number_array() -> None:
    """Сохранить исходные форматы чисел и порядок элементов массива."""
    source = (
        "{ 0. 123. -15. 3.14. -2.5. .5. -.25. -10.. 1e3. 2.5E-4. 1e+5. -1e3. }"
    )
    literals = (
        "0",
        "123",
        "-15",
        "3.14",
        "-2.5",
        ".5",
        "-.25",
        "-10.",
        "1e3",
        "2.5E-4",
        "1e+5",
        "-1e3",
    )
    document = parse_config(source)
    expected_array = Tree("array", [number(literal) for literal in literals])
    assert document == Tree("start", [expected_array])

    (array,) = document.children
    (first,) = array.children[0].children
    assert (first.line, first.column, first.end_column) == (1, 3, 4)


@pytest.mark.parametrize(
    "source,literals",
    [
        pytest.param("{1..2.}", ("1.", "2"), id="prefer-longest"),
        pytest.param("{1.2.e3.}", ("1", "2.e3"), id="require-valid-remainder"),
    ],
)
def test_array_dot_ambiguity(source: str, literals: tuple[str, ...]) -> None:
    """Выбрать самый длинный литерал среди корректных разборов массива."""
    expected_array = Tree("array", [number(literal) for literal in literals])
    assert parse_config(source) == Tree("start", [expected_array])


def test_document_with_declarations() -> None:
    """Сохранить порядок объявлений, имена и выражения в дереве документа."""
    source = (
        "let\tcount = 10\n"
        "let sampleValues = { 1. 2. }\n"
        "let VALUE1 = ?[+ count 5]\n"
        "{ ?[+ VALUE1 2]. 5.. }"
    )
    expected = [
        Tree("declaration", [Token("NAME", "count"), number("10")]),
        Tree(
            "declaration",
            [
                Token("NAME", "sampleValues"),
                Tree("array", [number("1"), number("2")]),
            ],
        ),
        Tree(
            "declaration",
            [
                Token("NAME", "VALUE1"),
                expression("+", reference("count"), number("5")),
            ],
        ),
        Tree(
            "array",
            [expression("+", reference("VALUE1"), number("2")), number("5.")],
        ),
    ]
    assert parse_config(source) == Tree("start", expected)


def test_nested_expressions() -> None:
    """Сохранить порядок аргументов вложенных арифметических выражений."""
    source = "?[abs ?[- ?[* 2 3]\t?[/ 10\n5]]]"
    product = expression("*", number("2"), number("3"))
    quotient = expression("/", number("10"), number("5"))
    expected = expression("abs", expression("-", product, quotient))
    assert parse_config(source) == Tree("start", [expected])


def test_concat_with_array_arguments() -> None:
    """Сохранить пустой и вложенные массивы в аргументах concat."""
    first = Tree("array", [Tree("array", []), Tree("array", [number("1.2")])])
    second = Tree("array", [number("3")])
    expected = expression("concat", first, second)
    assert parse_config("?[concat { {}. { 1.2. }. } {3.}]") == Tree(
        "start", [expected]
    )


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("", id="empty"),
        pytest.param("let count = 1.2", id="missing-final-value"),
        pytest.param("1 2", id="multiple-final-values"),
        pytest.param("let count 10\n0", id="missing-assignment"),
        pytest.param("letcount = 10\n0", id="missing-keyword-separator"),
    ],
)
def test_invalid_documents(source: str) -> None:
    """Отклонить ошибки структуры документа и объявления констант."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize("source", ["+10", "0xFF", "1e"])
def test_invalid_numbers(source: str) -> None:
    """Отклонить неподдерживаемые форматы и неполный показатель степени."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize("source", ["let 1count = 1\n0", "?[abs max_size]"])
def test_invalid_names(source: str) -> None:
    """Отклонить начальную цифру в объявлении и подчёркивание в ссылке."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize(
    "source,position,detail",
    [
        pytest.param(
            "{\n1.\n", (3, 1), "Неожиданный конец документа", id="unclosed"
        ),
        pytest.param("{\n1, 2.}", (2, 2), "Ожидалось: «.»", id="comma"),
        pytest.param("{ 1. 2 }", (1, 8), "Ожидалось: «.»", id="missing-dot"),
    ],
)
def test_invalid_arrays(
    source: str, position: tuple[int, int], detail: str
) -> None:
    """Указать точное положение и причину ошибки в записи массива."""
    with pytest.raises(ConfigSyntaxError, match=detail) as exc_info:
        parse_config(source)

    error = exc_info.value
    assert (error.line, error.column) == position


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("?[+ 1 2", id="unclosed"),
        pytest.param("?[pow 1 2]", id="unknown-operation"),
        pytest.param("?[+ 123]", id="missing-operand"),
        pytest.param("?[+ 1 2 3]", id="extra-binary-operand"),
        pytest.param("?[abs 1 2]", id="extra-unary-operand"),
        pytest.param("?[+1 2]", id="no-operator-separator"),
        pytest.param("?[+ 1-2]", id="no-operand-separator"),
    ],
)
def test_invalid_expressions(source: str) -> None:
    """Отклонить неверную операцию, арность или пробельные разделители."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize(
    "source",
    [
        pytest.param('"строка"', id="string"),
        pytest.param('{ "count": 1 }', id="dictionary"),
        pytest.param("{ true. }", id="boolean"),
        pytest.param("# комментарий\n1", id="comment"),
    ],
)
def test_unsupported_syntax(source: str) -> None:
    """Отклонить конструкции, отсутствующие в варианте № 8."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)
