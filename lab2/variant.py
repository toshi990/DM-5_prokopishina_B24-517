from dataclasses import dataclass

from lab1.engine.parser import parse_formula
from lab2.engine.analysis import FormulaAnalysis, ConsequenceAnalysis, analyze_formula, analyze_consequence
from lab2.engine.semantics import SYSTEMS


FORMULAS = {
    "F1": "p -> p",
    "F2": "(p | !p) -> (q | !q)",
    "F3": "(p | q) -> (p & q)",
    "F4": "(p -> (q -> r)) -> ((p -> q) -> (p -> r))",
    "F5": "(p & !p) | (q & !q)",
}

RELATIONS = {
    "R1": (("p", "p -> (q | r)", "q -> s", "r -> t", "(s | t) -> u", "u -> v"), "u"),
    "R2": (("p -> (q & r)", "q -> s", "r -> t", "(s & t) -> u", "u -> v"), "!p | u"),
    "R3": (("(p & q) | r", "p -> s", "r -> s", "s -> t", "t -> u"), "u & (q | !q)"),
    "R4": (("p | q", "p -> r", "q -> s", "(r & s) -> t", "t -> u"), "u"),
}


@dataclass(frozen=True)
class VariantResults:
    formulas: dict[str, tuple[FormulaAnalysis, ...]]
    relations: dict[str, tuple[ConsequenceAnalysis, ...]]


def run_variant() -> VariantResults:
    formulas = {
        name: tuple(analyze_formula(parse_formula(text), system) for system in SYSTEMS)
        for name, text in FORMULAS.items()
    }
    relations = {}
    for name, (texts, conclusion) in RELATIONS.items():
        premises = tuple(parse_formula(text) for text in texts)
        goal = parse_formula(conclusion)
        relations[name] = tuple(analyze_consequence(premises, goal, system) for system in SYSTEMS)
    return VariantResults(formulas, relations)
