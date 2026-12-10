"""Проверки грамматики варианта № 8 и формы дерева разбора."""

import pytest
from lark import Token, Tree

from src.parser import ConfigSyntaxError, parse_config


def number(literal: str) -> Tree[Token]:
    """Описать ожидаемый узел числа с исходным литералом."""
    return Tree("number", [Token("NUMBER", literal)])


def reference(name: str) -> Tree[Token]:
    """Описать ожидаемую ссылку на константу."""
    return Tree("reference", [Token("NAME", name)])


def expression(operation: str, *operands: Tree[Token]) -> Tree[Token]:
    """Описать ожидаемое выражение с операцией и аргументами."""
    token_type = "ABS" if operation == "abs" else "BINARY_OP"
    return Tree("expression", [Token(token_type, operation), *operands])


@pytest.mark.parametrize(
    "literal",
    [
        "0",
        "123",
        "-15",
        "3.14",
        "-2.5",
        ".5",
        "-.25",
        "5.",
        "-10.",
        "1e3",
        "2.5E-4",
        "1e+5",
        "-1e3",
        "-2.5E-4",
        "-05.E+02",
    ],
)
def test_number_document(literal: str) -> None:
    """Сохранить написание числа в документе без объявлений."""
    assert parse_config(f" \t{literal}\n") == Tree("start", [number(literal)])


@pytest.mark.parametrize(
    "source,literals",
    [
        ("{}", ()),
        ("{ \t\n }", ()),
        ("{7.}", ("7",)),
        ("{ 1. 2. }", ("1", "2")),
        ("{ 1. 2. 3. }", ("1", "2", "3")),
        ("{ 1.2. }", ("1.2",)),
        ("{ .5. }", (".5",)),
        ("{ 5.. }", ("5.",)),
        ("{ -3.14. }", ("-3.14",)),
        ("{ 1e3. 2.5e-2. }", ("1e3", "2.5e-2")),
        ("{1..2.}", ("1.", "2")),
        ("{1.2.e3.}", ("1", "2.e3")),
        ("{1.2.3.4.5.}", ("1.2", "3.4", "5")),
        ("{1. .5.}", ("1.", "5")),
        ("{1..2.3.}", ("1.", "2.3")),
    ],
)
def test_number_arrays(source: str, literals: tuple[str, ...]) -> None:
    """Проверить количество, порядок и границы чисел перед точкой."""
    elements = [number(literal) for literal in literals]
    assert parse_config(source) == Tree("start", [Tree("array", elements)])


def test_array_with_many_elements() -> None:
    """Проверить обычный массив из нескольких десятков чисел."""
    literals = [str(index) for index in range(60)]
    source = "{ " + " ".join(f"{literal}." for literal in literals) + " }"
    expected = Tree("array", [number(literal) for literal in literals])
    assert parse_config(source) == Tree("start", [expected])


def test_nested_arrays() -> None:
    """Сохранить уровни вложенности и разрешить точки в каждом массиве."""
    source = "{ { 1. 2. }. { {3.4.}. {5..6.}. }. }"
    first = Tree("array", [number("1"), number("2")])
    second = Tree(
        "array",
        [
            Tree("array", [number("3.4")]),
            Tree("array", [number("5."), number("6")]),
        ],
    )
    expected = Tree("array", [first, second])
    assert parse_config(source) == Tree("start", [expected])


@pytest.mark.parametrize("name", ["count", "maxSize", "server1", "VALUE"])
def test_one_declaration(name: str) -> None:
    """Сохранить имя и числовое значение перед итоговым узлом."""
    document = parse_config(f"let\t{name} = 10\n0")
    declaration = Tree("declaration", [Token("NAME", name), number("10")])
    assert document == Tree("start", [declaration, number("0")])


def test_declaration_order() -> None:
    """Сохранить объявления числа, массива и выражения в исходном порядке."""
    source = (
        "let count = 10\n"
        "let values = { 1. 2. }\n"
        "let VALUE1 = ?[+ count 5]\n"
        "?[concat values VALUE1]"
    )
    expected = [
        Tree("declaration", [Token("NAME", "count"), number("10")]),
        Tree(
            "declaration",
            [
                Token("NAME", "values"),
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
        expression("concat", reference("values"), reference("VALUE1")),
    ]
    assert parse_config(source) == Tree("start", expected)


def test_adjacent_top_level_forms() -> None:
    """Разобрать объявления и итоговое значение без переносов строк."""
    expected = [
        Tree("declaration", [Token("NAME", "count"), number("1")]),
        Tree("declaration", [Token("NAME", "values"), Tree("array", [])]),
        number("10"),
    ]
    source = "let count=1 let values={}10"
    assert parse_config(source) == Tree("start", expected)


@pytest.mark.parametrize("operation", ["+", "-", "*", "/"])
def test_arithmetic_expression(operation: str) -> None:
    """Сохранить арифметическую операцию и оба её аргумента."""
    expected = expression(operation, number("10"), number("5"))
    assert parse_config(f"?[ \t{operation}\t10\r\n5 ]") == Tree(
        "start", [expected]
    )


def test_abs_expression() -> None:
    """Сохранить abs и единственный отрицательный аргумент."""
    assert parse_config("?[abs -15]") == Tree(
        "start", [expression("abs", number("-15"))]
    )


def test_concat_references() -> None:
    """Сохранить concat и порядок ссылок на константы."""
    expected = expression("concat", reference("first"), reference("second"))
    assert parse_config("?[concat first second]") == Tree("start", [expected])


@pytest.mark.parametrize(
    "source,expected",
    [
        (
            "?[* ?[+ 2 3] 4]",
            expression(
                "*", expression("+", number("2"), number("3")), number("4")
            ),
        ),
        (
            "?[abs ?[- 3 10]]",
            expression("abs", expression("-", number("3"), number("10"))),
        ),
        (
            "?[concat { 1. 2. } { 3. 4. }]",
            expression(
                "concat",
                Tree("array", [number("1"), number("2")]),
                Tree("array", [number("3"), number("4")]),
            ),
        ),
    ],
)
def test_nested_expressions(source: str, expected: Tree[Token]) -> None:
    """Сохранить вложенные выражения и массивы как аргументы."""
    assert parse_config(source) == Tree("start", [expected])


def test_expression_in_array() -> None:
    """Сохранить выражение в порядке элементов массива."""
    operands = expression("+", number("1"), number("2"))
    expected = Tree("array", [operands, number("10")])
    assert parse_config("{ ?[+ 1 2]. 10. }") == Tree("start", [expected])


def test_syntax_accepts_unchecked_semantics() -> None:
    """Сохранить повторные имена, неизвестные ссылки и деление на ноль."""
    expected = [
        Tree("declaration", [Token("NAME", "abs"), number("1")]),
        Tree("declaration", [Token("NAME", "abs"), number("2")]),
        expression("/", reference("missing"), number("0")),
    ]
    assert parse_config("let abs=1 let abs=2 ?[/ missing 0]") == Tree(
        "start", expected
    )


def test_tree_positions() -> None:
    """Сохранить диапазон массива и точные позиции чисел и операции."""
    source = "let count = 10\n{1. ?[+ count .5].}"
    document = parse_config(source)
    declaration, array = document.children
    name, _ = declaration.children
    numeric_value, call = array.children
    (literal,) = numeric_value.children
    operation, _, fractional_value = call.children

    assert (name.line, name.column) == (1, 5)
    assert (array.meta.line, array.meta.column) == (2, 1)
    assert (array.meta.end_line, array.meta.end_column) == (2, 20)
    assert (literal.line, literal.column, literal.end_column) == (2, 2, 3)
    assert (operation.line, operation.column) == (2, 7)
    assert (fractional_value.meta.line, fractional_value.meta.column) == (2, 15)


@pytest.mark.parametrize(
    "source", ["+10", "0xFF", "1e", "NaN", "Infinity", "."]
)
def test_invalid_numbers(source: str) -> None:
    """Отклонить форматы чисел вне регулярного выражения варианта."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize("name", ["_count", "max_size", "1count", "server-1"])
def test_invalid_names(name: str) -> None:
    """Отклонить недопустимое имя в объявлении и в выражении."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(f"let {name} = 1\n0")
    with pytest.raises(ConfigSyntaxError):
        parse_config(f"?[abs {name}]")


@pytest.mark.parametrize(
    "source",
    [
        "",
        " \t\n",
        "let count = 10",
        "let count = 1.2",
        "1 2",
        "{} {}",
        "let count 10\n0",
        "letcount = 10\n0",
        "letcount = 10",
        "{ 1. 2.",
        "{ 1. 2 }",
        "{ 1, 2 }",
        "{ let count = 1. }",
        "count",
        '"строка"',
        '{ "count": 1 }',
        "{ true. }",
        "# комментарий\n1",
        "1 // комментарий",
        "1 ;",
    ],
)
def test_invalid_documents(source: str) -> None:
    """Отклонить неполные документы и конструкции вне варианта."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize(
    "source",
    [
        "?[+ 1 2",
        "?[pow 1 2]",
        "?[+ 123]",
        "?[+ count5]",
        "?[+ 1 2 3]",
        "?[abs 1 2]",
        "?[concat { 1. }]",
        "?[+1 2]",
        "?[abs-15]",
        "?[+ 1-2]",
        "?[+ 1.2.3]",
        "?[concat {}{}]",
        "?[concatfirst second third]",
        "?[+ ?[+ 1 2]3]",
    ],
)
def test_invalid_expressions(source: str) -> None:
    """Отклонить нарушенную арность и отсутствие пробельных разделителей."""
    with pytest.raises(ConfigSyntaxError):
        parse_config(source)


@pytest.mark.parametrize(
    "source,position,detail",
    [
        ("let x =\n{1, 2.}", (2, 3), "Ожидалось: «.»"),
        ("{\n1.\n", (3, 1), "Неожиданный конец документа"),
        ("1 ;", (1, 3), "Неожиданный символ ';'"),
    ],
)
def test_error_details(
    source: str, position: tuple[int, int], detail: str
) -> None:
    """Указать точные координаты и причину ошибки или ожидаемый токен."""
    with pytest.raises(ConfigSyntaxError) as exc_info:
        parse_config(source)

    error = exc_info.value
    assert (error.line, error.column) == position
    assert detail in str(error)
