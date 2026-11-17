from dataclasses import dataclass

from .ast import BinaryOperation, Formula, Negation, Variable
from .parser import parse_formula


AXIOM_TEXTS = [
    "p -> (q -> p)",
    "(s -> (p -> q)) -> ((s -> p) -> (s -> q))",
    "(p & q) -> p",
    "(p & q) -> q",
    "p -> (q -> (p & q))",
    "p -> (p | q)",
    "q -> (p | q)",
    "(p -> r) -> ((q -> r) -> ((p | q) -> r))",
    "!p -> (p -> q)",
    "(p -> q) -> ((p -> !q) -> !p)",
    "p | !p",
]

AXIOMS = [
    parse_formula(text)
    for text in AXIOM_TEXTS
]


@dataclass(frozen=True)
class AxiomMatch:
    number: int
    substitutions: dict[str, Formula]


def match(pattern: Formula, candidate: Formula, substitutions: dict[str, Formula]) -> bool:
    if isinstance(pattern, Variable):
        name = pattern.name

        if name in substitutions:
            return substitutions[name] == candidate

        substitutions[name] = candidate
        return True

    if isinstance(pattern, Negation):
        if not isinstance(candidate, Negation):
            return False

        return match(pattern.operand, candidate.operand, substitutions)

    if isinstance(pattern, BinaryOperation):
        if not isinstance(candidate, BinaryOperation):
            return False

        if pattern.operator != candidate.operator:
            return False

        return (
                match(pattern.left, candidate.left, substitutions)
                and
                match(pattern.right, candidate.right, substitutions)
        )

    return False


def match_axiom(formula: Formula) -> AxiomMatch | None:
    for number, pattern in enumerate(AXIOMS, start=1):
        substitutions: dict[str, Formula] = {}

        if match(pattern, formula, substitutions):
            return AxiomMatch(
                number=number,
                substitutions=substitutions,
            )

    return None