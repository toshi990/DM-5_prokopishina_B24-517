from collections.abc import Mapping
from fractions import Fraction

from lab1.engine.ast import BinaryOperation, Formula, Negation, Variable
from lab2.engine.inspection import collect_variables
from lab2.engine.semantics import LogicSystem, format_value


def validate_assignment(
    variables: tuple[str, ...],
    assignment: Mapping[str, Fraction],
    system: LogicSystem,
) -> None:
    missing = set(variables) - assignment.keys()
    extra = assignment.keys() - set(variables)
    if missing:
        raise ValueError(f"Не заданы значения: {', '.join(sorted(missing))}")
    if extra:
        raise ValueError(f"Лишние переменные: {', '.join(sorted(extra))}")
    for name, value in assignment.items():
        if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
            raise ValueError(f"Оценка {name} должна быть целым числом или Fraction")
        if value not in system.values:
            domain = ", ".join(format_value(item) for item in system.values)
            raise ValueError(f"{system.name}: {name}={value} вне множества {{{domain}}}")


def evaluate_node(
    formula: Formula,
    assignment: Mapping[str, Fraction],
    system: LogicSystem,
) -> Fraction:
    if isinstance(formula, Variable):
        return Fraction(assignment[formula.name])
    if isinstance(formula, Negation):
        return system.negate(evaluate_node(formula.operand, assignment, system))
    if isinstance(formula, BinaryOperation):
        left = evaluate_node(formula.left, assignment, system)
        right = evaluate_node(formula.right, assignment, system)
        return system.binary(formula.operator, left, right)
    raise TypeError(f"Неизвестный узел формулы: {type(formula).__name__}")


def evaluate(
    formula: Formula,
    assignment: Mapping[str, Fraction],
    system: LogicSystem,
) -> Fraction:
    variables = tuple(sorted(collect_variables(formula)))
    validate_assignment(variables, assignment, system)
    return evaluate_node(formula, assignment, system)
