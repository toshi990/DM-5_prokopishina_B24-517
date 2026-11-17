from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from lab1.engine.ast import Formula
from lab2.engine.evaluator import evaluate_node
from lab2.engine.inspection import collect_variables
from lab2.engine.semantics import FALSE, TRUE, LogicSystem


MAX_INTERPRETATIONS = 100_000


def check_size(variable_count: int, domain_size: int) -> int:
    count = domain_size ** variable_count
    if count > MAX_INTERPRETATIONS:
        raise ValueError(
            f"Требуется {count} оценок; предел полного перебора — {MAX_INTERPRETATIONS}"
        )
    return count


def interpretations(variables: tuple[str, ...], values: tuple[Fraction, ...]):
    check_size(len(variables), len(values))
    for row in product(values, repeat=len(variables)):
        yield dict(zip(variables, row))


@dataclass(frozen=True)
class FormulaRow:
    assignment: dict[str, Fraction]
    value: Fraction


@dataclass(frozen=True)
class FormulaAnalysis:
    formula: Formula
    system: LogicSystem
    variables: tuple[str, ...]
    rows: tuple[FormulaRow, ...]

    @property
    def valid(self) -> bool:
        return all(row.value == TRUE for row in self.rows)

    @property
    def satisfiable(self) -> bool:
        return any(row.value == TRUE for row in self.rows)

    @property
    def unsatisfiable(self) -> bool:
        return not self.satisfiable

    @property
    def identically_false(self) -> bool:
        return all(row.value == FALSE for row in self.rows)

    @property
    def model(self) -> FormulaRow | None:
        return next((row for row in self.rows if row.value == TRUE), None)

    @property
    def counterexample(self) -> FormulaRow | None:
        return next((row for row in self.rows if row.value != TRUE), None)

    @property
    def properties(self) -> tuple[bool, bool, bool, bool]:
        return self.valid, self.satisfiable, self.unsatisfiable, self.identically_false


def analyze_formula(formula: Formula, system: LogicSystem) -> FormulaAnalysis:
    variables = tuple(sorted(collect_variables(formula)))
    rows = tuple(
        FormulaRow(assignment, evaluate_node(formula, assignment, system))
        for assignment in interpretations(variables, system.values)
    )
    return FormulaAnalysis(formula, system, variables, rows)


@dataclass(frozen=True)
class ComparisonRow:
    assignment: dict[str, Fraction]
    values: tuple[Fraction | None, ...]


@dataclass(frozen=True)
class PairComparison:
    left: LogicSystem
    right: LogicSystem
    common_count: int
    difference_count: int
    counterexample: ComparisonRow | None


@dataclass(frozen=True)
class Comparison:
    formula: Formula
    variables: tuple[str, ...]
    analyses: tuple[FormulaAnalysis, ...]
    rows: tuple[ComparisonRow, ...]
    pairs: tuple[PairComparison, ...]

    @property
    def same_properties(self) -> bool:
        return len({analysis.properties for analysis in self.analyses}) == 1


def compare_formula(formula: Formula, systems: tuple[LogicSystem, ...]) -> Comparison:
    if not systems or len({system.key for system in systems}) != len(systems):
        raise ValueError("Для сравнения нужен непустой список различных логик")
    variables = tuple(sorted(collect_variables(formula)))
    domain = tuple(sorted({value for system in systems for value in system.values}))
    check_size(len(variables), len(domain))
    analyses = tuple(analyze_formula(formula, system) for system in systems)
    rows = tuple(
        ComparisonRow(
            assignment,
            tuple(
                evaluate_node(formula, assignment, system)
                if all(value in system.values for value in assignment.values())
                else None
                for system in systems
            ),
        )
        for assignment in interpretations(variables, domain)
    )
    pairs = []
    for left in range(len(systems)):
        for right in range(left + 1, len(systems)):
            common = [row for row in rows if row.values[left] is not None and row.values[right] is not None]
            different = [row for row in common if row.values[left] != row.values[right]]
            pairs.append(PairComparison(
                systems[left], systems[right], len(common), len(different),
                different[0] if different else None,
            ))
    return Comparison(formula, variables, analyses, rows, tuple(pairs))


@dataclass(frozen=True)
class ConsequenceRow:
    assignment: dict[str, Fraction]
    premise_values: tuple[Fraction, ...]
    conclusion_value: Fraction

    @property
    def is_model(self) -> bool:
        return all(value == TRUE for value in self.premise_values)

    @property
    def is_counterexample(self) -> bool:
        return self.is_model and self.conclusion_value != TRUE


@dataclass(frozen=True)
class ConsequenceAnalysis:
    premises: tuple[Formula, ...]
    conclusion: Formula
    system: LogicSystem
    variables: tuple[str, ...]
    rows: tuple[ConsequenceRow, ...]

    @property
    def model_count(self) -> int:
        return sum(row.is_model for row in self.rows)

    @property
    def counterexample_count(self) -> int:
        return sum(row.is_counterexample for row in self.rows)

    @property
    def counterexample(self) -> ConsequenceRow | None:
        return next((row for row in self.rows if row.is_counterexample), None)

    @property
    def holds(self) -> bool:
        return self.counterexample is None

    @property
    def premises_satisfiable(self) -> bool:
        return self.model_count > 0


def analyze_consequence(
    premises: tuple[Formula, ...], conclusion: Formula, system: LogicSystem,
) -> ConsequenceAnalysis:
    variables = tuple(sorted(set().union(*(collect_variables(item) for item in (*premises, conclusion)))))
    rows = tuple(
        ConsequenceRow(
            assignment,
            tuple(evaluate_node(premise, assignment, system) for premise in premises),
            evaluate_node(conclusion, assignment, system),
        )
        for assignment in interpretations(variables, system.values)
    )
    return ConsequenceAnalysis(premises, conclusion, system, variables, rows)
