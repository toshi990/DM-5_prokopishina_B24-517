from fractions import Fraction

from lab2.engine.analysis import Comparison, ConsequenceAnalysis, FormulaAnalysis
from lab2.engine.semantics import format_value
from lab2.variant import FORMULAS, RELATIONS, VariantResults


def yes_no(value: bool) -> str:
    return "да" if value else "нет"


def assignment_text(assignment: dict[str, Fraction]) -> str:
    return ", ".join(f"{name}={format_value(value)}" for name, value in assignment.items()) or "∅"


def table_text(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(row[index]) for row in [headers, *rows]) for index in range(len(headers))]
    return "\n".join("  ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip()
                     for row in [headers, *rows])


def analysis_text(result: FormulaAnalysis, with_table: bool = True) -> str:
    lines = [f"{result.system.name}: {result.formula}", f"Оценок: {len(result.rows)}"]
    if with_table:
        rows = [[*(format_value(row.assignment[name]) for name in result.variables), format_value(row.value)]
                for row in result.rows]
        lines.append(table_text([*result.variables, "F"], rows))
    lines.extend([
        f"Общезначима: {yes_no(result.valid)}",
        f"Выполнима: {yes_no(result.satisfiable)}",
        f"Невыполнима: {yes_no(result.unsatisfiable)}",
        f"Тождественно ложна: {yes_no(result.identically_false)}",
    ])
    if result.model is not None:
        lines.append(f"Модель: {assignment_text(result.model.assignment)}; F=1")
    else:
        lines.append("Модель: отсутствует")
    if result.counterexample is not None:
        row = result.counterexample
        lines.append(f"Контрпример общезначимости: {assignment_text(row.assignment)}; F={format_value(row.value)}")
    else:
        lines.append("Контрпример общезначимости: отсутствует")
    return "\n".join(lines)


def comparison_text(result: Comparison) -> str:
    systems = tuple(analysis.system for analysis in result.analyses)
    rows = [[*(format_value(row.assignment[name]) for name in result.variables),
             *("—" if value is None else format_value(value) for value in row.values)] for row in result.rows]
    lines = [f"Формула: {result.formula}", table_text([*result.variables, *(s.name for s in systems)], rows)]
    if any(None in row.values for row in result.rows):
        lines.append("—: оценка вне множества значений этой логики")
    for pair in result.pairs:
        lines.append(f"{pair.left.name} / {pair.right.name}: общих оценок {pair.common_count}; различий {pair.difference_count}")
        if pair.counterexample is not None:
            row = pair.counterexample
            values = dict(zip((system.key for system in systems), row.values))
            lines.append(f"Различие: {assignment_text(row.assignment)}; "
                         f"{pair.left.name}={format_value(values[pair.left.key])}; "
                         f"{pair.right.name}={format_value(values[pair.right.key])}")
    property_rows = [[a.system.name, *(yes_no(value) for value in a.properties)] for a in result.analyses]
    lines.append(table_text(["Логика", "Общезначима", "Выполнима", "Невыполнима", "Тождественно ложна"], property_rows))
    lines.append(f"Семантические свойства совпадают: {yes_no(result.same_properties)}")
    return "\n".join(lines)


def consequence_text(result: ConsequenceAnalysis) -> str:
    premises = ", ".join(str(formula) for formula in result.premises) or "∅"
    lines = [f"{result.system.name}: {premises} ⊨ {result.conclusion}",
             f"Оценок: {len(result.rows)}",
             f"Совместных моделей посылок: {result.model_count}",
             f"Контрпримеров: {result.counterexample_count}",
             f"Следование выполняется: {yes_no(result.holds)}"]
    if not result.premises_satisfiable:
        lines.append("Посылки несовместны: ни одна оценка не делает все посылки равными 1")
    row = result.counterexample
    if row is not None:
        lines.append(f"Контрпример: {assignment_text(row.assignment)}")
        lines.extend(f"A{index}={format_value(value)}: {formula}"
                     for index, (formula, value) in enumerate(zip(result.premises, row.premise_values), 1))
        lines.append(f"B={format_value(row.conclusion_value)}: {result.conclusion}")
    return "\n".join(lines)


def variant_text(results: VariantResults) -> str:
    lines = ["Вариант 4", "Формулы"]
    formula_rows = []
    for name, analyses in results.formulas.items():
        lines.append(f"{name} = {FORMULAS[name]}")
        for a in analyses:
            formula_rows.append([name, a.system.name, str(len(a.rows)), *(yes_no(value) for value in a.properties)])
    lines.append(table_text(["Формула", "Логика", "Оценок", "Общезначима", "Выполнима", "Невыполнима", "Тожд. ложна"], formula_rows))
    lines.append("Следование")
    relation_rows = []
    for name, analyses in results.relations.items():
        premises, conclusion = RELATIONS[name]
        lines.append(f"{name}: {', '.join(premises)} ⊨ {conclusion}")
        for a in analyses:
            relation_rows.append([name, a.system.name, str(len(a.rows)), str(a.model_count),
                                  str(a.counterexample_count), yes_no(a.holds)])
    lines.append(table_text(["Отношение", "Логика", "Оценок", "Моделей посылок", "Контрпримеров", "Следует"], relation_rows))
    for name, analyses in results.relations.items():
        for a in analyses:
            if not a.holds or not a.premises_satisfiable:
                lines.extend([name, consequence_text(a)])
    return "\n".join(lines)
