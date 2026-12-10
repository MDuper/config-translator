"""Синтаксический анализ конфигураций варианта № 8 средствами Lark."""

from functools import cache
from pathlib import Path

from lark import Lark, Tree, UnexpectedCharacters, UnexpectedEOF, Visitor

_EXPECTED = {
    "ABS": "операция abs",
    "ARRAY_INTEGER": "число",
    "BINARY_OP": "операция +, -, *, / или concat",
    "NAME": "имя константы",
    "NUMBER": "число",
    "_ASSIGN": "«=»",
    "_CLOSE_ARRAY": "«}»",
    "_CLOSE_EXPRESSION": "«]»",
    "_DOT": "«.»",
    "_LET": "«let»",
    "_OPEN_ARRAY": "«{»",
    "_OPEN_EXPRESSION": "«?[»",
    "_WS": "пробельный разделитель",
}


class ConfigSyntaxError(ValueError):
    """Синтаксическая ошибка с номером строки и столбца от единицы."""

    def __init__(self, message: str, line: int, column: int) -> None:
        """Сохранить положение ошибки и подготовить сообщение."""
        super().__init__(f"Строка {line}, столбец {column}. {message}")
        self.line = line
        self.column = column


def _first_literal_length(alternative: Tree) -> int:
    """Оценить ветвь array_items по длине первого числа.

    Варианты расходятся на NUMBER и ARRAY_INTEGER в начале списка.
    """
    number = alternative.children[0]
    (literal,) = number.children
    return len(literal)


class _ArrayVisitor(Visitor):
    """Собрать массивы из выбранных ветвей и унифицировать токены чисел."""

    def array(self, tree: Tree) -> None:
        """Выбрать числовые ветви слева направо и собрать список элементов."""
        (items,) = tree.children
        elements = []
        while items.children:
            if items.data == "_ambig":
                items = max(items.children, key=_first_literal_length)
            value, items = items.children
            elements.append(value)
        tree.children = elements

    def number(self, tree: Tree) -> None:
        """Привести тип числового токена к NUMBER с сохранением позиции."""
        (literal,) = tree.children
        if literal.type == "ARRAY_INTEGER":
            tree.children = [literal.update(type="NUMBER")]


@cache
def _get_parser() -> Lark:
    """Загрузить соседнюю грамматику один раз для последующих вызовов."""
    grammar = Path(__file__).resolve().with_name("grammar.lark")
    return Lark(
        grammar.read_text(encoding="utf-8"),
        parser="earley",
        lexer="dynamic",
        ambiguity="explicit",
        propagate_positions=True,
    )


def _describe_error(
    error: UnexpectedCharacters | UnexpectedEOF, source: str
) -> ConfigSyntaxError:
    """Преобразовать диагностику Lark в сообщение о тексте конфигурации."""
    if isinstance(error, UnexpectedEOF):
        line = source.count("\n") + 1
        column = len(source.rsplit("\n", 1)[-1]) + 1
        message = "Неожиданный конец документа."
        expected = error.expected
    else:
        line, column = error.line, error.column
        message = f"Неожиданный символ {error.char!r}."
        expected = error.allowed

    if expected:
        labels = ", ".join(sorted({_EXPECTED[name] for name in expected}))
        message = f"{message} Ожидалось: {labels}."
    return ConfigSyntaxError(message, line, column)


def parse_config(source: str) -> Tree:
    """Вернуть дерево разбора или возбудить ConfigSyntaxError."""
    parser = _get_parser()
    try:
        tree = parser.parse(source)
    except (UnexpectedCharacters, UnexpectedEOF) as error:
        raise _describe_error(error, source) from error

    return _ArrayVisitor().visit_topdown(tree)
