from dataclasses import dataclass

from lab1.engine.ast import BinaryOperation, Formula, Negation, Variable
from lab1.engine.lexer import tokenize
from lab1.engine.parser import parse_formula


@dataclass(frozen=True)
class FormulaInfo:
    formula: Formula
    tokens: tuple[str, ...]
    variables: tuple[str, ...]


def collect_variables(formula: Formula) -> set[str]:
    if isinstance(formula, Variable):
        return {formula.name}

    if isinstance(formula, Negation):
        return collect_variables(formula.operand)

    if isinstance(formula, BinaryOperation):
        return collect_variables(formula.left) | collect_variables(formula.right)

    raise TypeError(f"Неизвестный узел формулы: {type(formula).__name__}")


def inspect_formula(text: str) -> FormulaInfo:
    formula = parse_formula(text)
    tokens = tuple(token.value for token in tokenize(text) if token.value != "EOF")
    return FormulaInfo(
        formula=formula,
        tokens=tokens,
        variables=tuple(sorted(collect_variables(formula))),
    )


def format_tree(formula: Formula) -> str:
    lines: list[str] = []
    names = {"&": "конъюнкция", "|": "дизъюнкция", "->": "импликация"}

    def visit(node: Formula, depth: int, label: str = "") -> None:
        prefix = "  " * depth + label

        if isinstance(node, Variable):
            lines.append(f"{prefix}переменная {node.name}")
        elif isinstance(node, Negation):
            lines.append(f"{prefix}отрицание (!)")
            visit(node.operand, depth + 1, "аргумент: ")
        elif isinstance(node, BinaryOperation):
            lines.append(f"{prefix}{names[node.operator]} ({node.operator})")
            visit(node.left, depth + 1, "слева: ")
            visit(node.right, depth + 1, "справа: ")
        else:
            raise TypeError(f"Неизвестный узел формулы: {type(node).__name__}")

    visit(formula, 0)
    return "\n".join(lines)
