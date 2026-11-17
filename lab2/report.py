import csv
import io
from pathlib import Path

from lab2.engine.analysis import compare_formula
from lab2.engine.semantics import SYSTEMS, format_value
from lab2.output import assignment_text, yes_no
from lab2.variant import FORMULAS, RELATIONS, VariantResults


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    def row_text(row):
        return "| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |"
    return "\n".join([row_text(headers), row_text(["---"] * len(headers)), *(row_text(row) for row in rows)])


def csv_text(headers: list[str], rows: list[list[str]]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";", lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue()


def make_report(results: VariantResults) -> str:
    sections = [
        "# Лабораторная работа №2\n\nВариант 4. Группа Б24-517.",
        "## Цель работы\n\nРазработать интерпретатор классической двузначной логики, сильной трёхзначной логики Клини и трёхзначной логики Лукасевича. Исследовать свойства формул и отношения семантического следования.",
        "## Математическая основа\n\nВ классической логике множество значений равно {0, 1}; в K3 и L3 — {0, 1/2, 1}. Выделенное значение во всех системах — 1. Значение 1/2 означает неопределённость и не считается истиной.\n\n"
        "Отрицание: ¬a = 1 − a. Конъюнкция: a ∧ b = min(a, b). Дизъюнкция: a ∨ b = max(a, b). "
        "Импликация в классической логике и K3: max(1 − a, b). В L3: min(1, 1 − a + b).\n\n"
        "Общезначимость означает значение 1 на всех оценках; выполнимость — существование оценки со значением 1. "
        "Невыполнимость означает отсутствие таких оценок, а тождественная ложность — значение 0 на каждой оценке.\n\n"
        "Следование A1, …, An ⊨ B выполняется, если нет оценки, где все посылки равны 1, а заключение отлично от 1. "
        "При отсутствии совместных моделей посылок следование выполняется по определению; программа отдельно сообщает о несовместности посылок.",
        "## Реализация\n\nИспользованы лексер, синтаксический анализатор и дерево формулы из ЛР1. "
        "Значения вычисляются рекурсивным обходом дерева. Для анализа перебирается декартово произведение допустимых значений: "
        "2^n или 3^n оценок для n различных переменных. В отношениях следования учитываются переменные всех посылок и заключения. "
        "Для точных вычислений используется Fraction. Программа написана на Python со стандартной библиотекой.\n\n"
        "Основные модули: engine/semantics.py — операции логик; engine/evaluator.py — вычисление; "
        "engine/analysis.py — таблицы и следование; variant.py — задания варианта 4; main.py — консоль; report.py — отчёт и CSV.",
        "## Исследование формул",
    ]
    for name, analyses in results.formulas.items():
        sections.append(f"### {name}\n\n`{FORMULAS[name]}`")
        summary = [[a.system.name, str(len(a.rows)), *(yes_no(value) for value in a.properties)] for a in analyses]
        sections.append(markdown_table(["Логика", "Оценок", "Общезначима", "Выполнима", "Невыполнима", "Тождественно ложна"], summary))
        comparison = compare_formula(analyses[0].formula, SYSTEMS)
        table_rows = [[*(format_value(row.assignment[key]) for key in comparison.variables),
                       *("—" if value is None else format_value(value) for value in row.values)] for row in comparison.rows]
        sections.append(markdown_table([*comparison.variables, *(system.name for system in SYSTEMS)], table_rows))
        sections.append("Символ — означает, что оценка недопустима в соответствующей логике.")
        for a in analyses:
            model = a.model
            counter = a.counterexample
            sections.append(f"{a.system.name}: модель — "
                            + (f"{assignment_text(model.assignment)}, F=1" if model else "отсутствует")
                            + "; контрпример общезначимости — "
                            + (f"{assignment_text(counter.assignment)}, F={format_value(counter.value)}." if counter else "отсутствует."))
    sections.append("## Проверка логического следования")
    for name, analyses in results.relations.items():
        premises, conclusion = RELATIONS[name]
        sections.append(f"### {name}\n\nПосылки: " + "; ".join(f"`{item}`" for item in premises) + f".\n\nЗаключение: `{conclusion}`.")
        rows = [[a.system.name, str(len(a.rows)), str(a.model_count), str(a.counterexample_count), yes_no(a.holds)] for a in analyses]
        sections.append(markdown_table(["Логика", "Оценок", "Моделей посылок", "Контрпримеров", "Следование"], rows))
        for a in analyses:
            row = a.counterexample
            if row is not None:
                sections.append(f"{a.system.name}: контрпример {assignment_text(row.assignment)}.\n\n"
                                + markdown_table(["Формула", "Значение"],
                                                 [[f"A{i}: {formula}", format_value(value)] for i, (formula, value)
                                                  in enumerate(zip(a.premises, row.premise_values), 1)]
                                                 + [[f"B: {a.conclusion}", format_value(row.conclusion_value)]]))
    sections.extend([
        "## Анализ результатов\n\nF1 общезначима в классической логике и L3, но не в K3: при p=1/2 импликация p → p равна 1/2 в K3 и 1 в L3. "
        "F2 и F4 общезначимы только в классической логике. F3 выполнима и не общезначима во всех системах. "
        "F5 невыполнима во всех системах; в классической логике она тождественно ложна, а в K3 и L3 может принимать значение 1/2.\n\n"
        "R1 выполняется во всех системах. R2 выполняется в классической логике и K3, но нарушается в L3. "
        "R3 выполняется только в классической логике. R4 не выполняется ни в одной из трёх систем. "
        "В R2 для L3 оценка всех переменных значением 1/2 делает посылки истинными, а заключение равным 1/2. "
        "В R3 значения p=0, q=1/2, r=s=t=u=1 дают контрпример для K3 и L3. "
        "Для R4 подходит p=0, q=1, r=0, s=1, t=0, u=0 во всех системах.",
        "## Проверка программы\n\nПроверены все значения отрицания и все пары аргументов бинарных операций, "
        "разбор формул, допустимость оценок, генерация таблиц, свойства формул, сравнение логик и следование. "
        "Отдельно проверены несовместные посылки и контрпримеры со значением заключения 1/2. "
        "Выполнен полный перебор всех оценок для пяти формул и четырёх отношений варианта 4. "
        "Полные таблицы сохранены в CSV. Команда проверки: `python3 -m unittest discover -s lab2/tests -p 'test*.py' -v`.",
        "## Заключение\n\nБыл реализован интерпретатор трёх логических систем. Были построены таблицы истинности, "
        "установлены семантические свойства заданных формул и проверены отношения следования варианта 4. "
        "Было установлено, что различия семантики импликации и наличие неопределённого значения изменяют общезначимость формул и выполнение отношений следования.",
        "## Файлы результатов\n\n`formulas.csv` — свойства формул; `relations.csv` — сводка следования. "
        "Файлы `F1_classical.csv` … `F5_l3.csv` содержат полные таблицы формул. "
        "Файлы `R1_classical.csv` … `R4_l3.csv` содержат все оценки, значения каждой посылки и заключения, а также признаки модели и контрпримера.",
    ])
    return "\n\n".join(sections) + "\n"


def save_results(results: VariantResults, directory: Path) -> tuple[Path, ...]:
    payloads = {"report.md": make_report(results)}
    formula_summary = []
    relation_summary = []
    for name, analyses in results.formulas.items():
        for a in analyses:
            formula_summary.append([name, str(a.formula), a.system.key, str(len(a.rows)),
                                    *(yes_no(value) for value in a.properties)])
            rows = [[*(format_value(row.assignment[key]) for key in a.variables), format_value(row.value)] for row in a.rows]
            payloads[f"{name}_{a.system.key}.csv"] = csv_text([*a.variables, str(a.formula)], rows)
    for name, analyses in results.relations.items():
        for a in analyses:
            relation_summary.append([name, a.system.key, str(len(a.rows)), str(a.model_count),
                                     str(a.counterexample_count), yes_no(a.holds), yes_no(a.premises_satisfiable)])
            headers = [*a.variables, *(f"A{i}: {formula}" for i, formula in enumerate(a.premises, 1)),
                       f"B: {a.conclusion}", "Модель посылок", "Контрпример"]
            rows = [[*(format_value(row.assignment[key]) for key in a.variables),
                     *(format_value(value) for value in row.premise_values), format_value(row.conclusion_value),
                     yes_no(row.is_model), yes_no(row.is_counterexample)] for row in a.rows]
            payloads[f"{name}_{a.system.key}.csv"] = csv_text(headers, rows)
    payloads["formulas.csv"] = csv_text(
        ["Формула", "Выражение", "Логика", "Оценок", "Общезначима", "Выполнима", "Невыполнима", "Тождественно ложна"], formula_summary)
    payloads["relations.csv"] = csv_text(
        ["Отношение", "Логика", "Оценок", "Моделей посылок", "Контрпримеров", "Следует", "Посылки совместны"], relation_summary)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for filename, text in payloads.items():
        path = directory / filename
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return tuple(paths)
