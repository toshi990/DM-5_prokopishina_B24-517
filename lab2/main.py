import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab1.engine.errors import FormulaError
from lab1.engine.parser import parse_formula
from lab2.engine.analysis import analyze_formula, analyze_consequence, compare_formula
from lab2.engine.evaluator import evaluate
from lab2.engine.inspection import format_tree, inspect_formula
from lab2.engine.semantics import SYSTEMS, SYSTEM_BY_KEY, LogicSystem, format_value, parse_assignments, parse_value
from lab2.output import analysis_text, assignment_text, comparison_text, consequence_text, variant_text, yes_no
from lab2.report import save_results
from lab2.variant import run_variant


DEFAULT_OUTPUT = Path(__file__).resolve().parent / "results"


DEMO_FORMULAS = (
    "p -> !q",
    "p | q & !r",
    "p -> q -> r",
    "¬(p ∧ q) ⊃ (r ∨ p)",
    "p -> p",
    "(p -> (q -> r)) -> ((p -> q) -> (p -> r))",
    "p ->",
    "p @ q",
)


def print_formula(text: str) -> bool:
    try:
        info = inspect_formula(text)
    except FormulaError as error:
        print(f"Ошибка: {error}")
        return False

    print(f"Формула: {info.formula}")
    print(f"Токены: {' '.join(info.tokens)}")
    print(f"Переменные ({len(info.variables)}): {', '.join(info.variables)}")
    print("Дерево:")
    print(format_tree(info.formula))
    return True


def run_demo() -> None:
    for number, text in enumerate(DEMO_FORMULAS, start=1):
        if number > 1:
            print()
        print(f"Пример {number}: {text}")
        print_formula(text)


def selected_systems(key: str) -> tuple[LogicSystem, ...]:
    return SYSTEMS if key == "all" else (SYSTEM_BY_KEY[key],)


def evaluation_text(formula, assignment, systems: tuple[LogicSystem, ...]) -> str:
    lines = [f"Формула: {formula}", f"Оценка: {assignment_text(assignment)}"]
    values = []
    errors = []
    for system in systems:
        try:
            value = evaluate(formula, assignment, system)
        except ValueError as error:
            errors.append(str(error))
            lines.append(str(error))
        else:
            values.append(value)
            lines.append(f"{system.name}: {format_value(value)}")
    if not values:
        raise ValueError("; ".join(errors))
    if len(values) > 1:
        lines.append(f"Значения в допустимых логиках совпадают: {yes_no(len(set(values)) == 1)}")
    return "\n".join(lines)


def choose_systems() -> tuple[LogicSystem, ...]:
    print("1 — классическая; 2 — K3; 3 — L3; 4 — все")
    key = input("Логика [4]: ").strip() or "4"
    choices = {"1": "classical", "2": "k3", "3": "l3", "4": "all"}
    if key not in choices:
        raise ValueError("Номер логики должен быть от 1 до 4")
    return selected_systems(choices[key])


def menu_text() -> str:
    return (
        "ЛР2, вариант 4\n"
        "1 — разбор формулы и дерево\n"
        "2 — значение при заданной оценке\n"
        "3 — таблица истинности и свойства\n"
        "4 — сравнение логик\n"
        "5 — логическое следование\n"
        "6 — результаты варианта 4\n"
        "7 — сохранить вариант 4 и отчёт\n"
        "8 — примеры разбора\n"
        "0 — выход"
    )


def menu_action(command: str) -> None:
    if command == "1":
        print_formula(input("Формула: "))
    elif command == "2":
        info = inspect_formula(input("Формула: "))
        systems = choose_systems()
        assignment = {name: parse_value(input(f"{name} = ")) for name in info.variables}
        print(evaluation_text(info.formula, assignment, systems))
    elif command == "3":
        formula = parse_formula(input("Формула: "))
        for system in choose_systems():
            print(analysis_text(analyze_formula(formula, system)))
    elif command == "4":
        formula = parse_formula(input("Формула: "))
        print(comparison_text(compare_formula(formula, SYSTEMS)))
    elif command == "5":
        systems = choose_systems()
        count = int(input("Количество посылок: "))
        if count < 0:
            raise ValueError("Количество посылок не может быть отрицательным")
        premises = tuple(parse_formula(input(f"Посылка {number}: ")) for number in range(1, count + 1))
        conclusion = parse_formula(input("Заключение: "))
        for system in systems:
            print(consequence_text(analyze_consequence(premises, conclusion, system)))
    elif command == "6":
        print(variant_text(run_variant()))
    elif command == "7":
        text = input(f"Папка результатов [{DEFAULT_OUTPUT}]: ").strip()
        directory = Path(text).expanduser() if text else DEFAULT_OUTPUT
        paths = save_results(run_variant(), directory)
        print(f"Сохранено файлов: {len(paths)}")
        print(f"Отчёт: {(directory / 'report.md').resolve()}")
    elif command == "8":
        run_demo()
    else:
        print_formula(command)


def run_interactive() -> None:
    print(menu_text())

    while True:
        try:
            text = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return

        command = text.strip().lower()

        if command in ("0", "exit"):
            return
        if command == "help":
            print("Переменные: a–z. Операции: !, &, |, ->; ¬, ∧, ∨, →, ⊃")
            print("Приоритет: !, &, |, ->. Импликация связывается справа")
            print(menu_text())
            continue
        if command == "demo":
            run_demo()
            continue

        try:
            menu_action(command if command.isdigit() else text)
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except (FormulaError, ValueError, OSError) as error:
            print(f"Ошибка: {error}")
        except RecursionError:
            print("Ошибка: слишком большая глубина вложенности формулы")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ЛР2, вариант 4. Интерпретатор многозначных логик")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--formula", metavar="ФОРМУЛА", help="разобрать одну формулу")
    mode.add_argument("--demo", action="store_true", help="показать примеры разбора")
    mode.add_argument("--eval", metavar="ФОРМУЛА", help="вычислить значение при заданной оценке")
    mode.add_argument("--table", metavar="ФОРМУЛА", help="таблица истинности и свойства")
    mode.add_argument("--compare", metavar="ФОРМУЛА", help="сравнить все три логики")
    mode.add_argument("--entails", metavar="ЗАКЛЮЧЕНИЕ", help="проверить следование")
    mode.add_argument("--variant", action="store_true", help="выполнить вариант 4 во всех логиках")
    parser.add_argument("--logic", choices=[*SYSTEM_BY_KEY, "all"], default=None, help="логика; по умолчанию classical")
    parser.add_argument("--values", nargs="+", metavar="p=1/2", help="значения переменных")
    parser.add_argument("--premise", action="append", default=None, metavar="ФОРМУЛА", help="посылка; можно повторять")
    parser.add_argument("--output", type=Path, metavar="ПАПКА", help="сохранить отчёт и CSV варианта 4")
    args = parser.parse_args(argv)

    if args.values is not None and args.eval is None and args.compare is None:
        parser.error("--values используется только с --eval или --compare")
    if args.premise is not None and args.entails is None:
        parser.error("--premise используется только с --entails")
    if args.output is not None and not args.variant:
        parser.error("--output используется только с --variant")
    if args.logic is not None and args.eval is None and args.table is None and args.entails is None:
        parser.error("--logic используется с --eval, --table или --entails")

    try:
        if args.formula is not None:
            return 0 if print_formula(args.formula) else 2
        if args.demo:
            run_demo()
        elif args.eval is not None:
            formula = parse_formula(args.eval)
            values = parse_assignments(args.values or [])
            print(evaluation_text(formula, values, selected_systems(args.logic or "classical")))
        elif args.table is not None:
            formula = parse_formula(args.table)
            for system in selected_systems(args.logic or "classical"):
                print(analysis_text(analyze_formula(formula, system)))
        elif args.compare is not None:
            formula = parse_formula(args.compare)
            if args.values is not None:
                print(evaluation_text(formula, parse_assignments(args.values), SYSTEMS))
            else:
                print(comparison_text(compare_formula(formula, SYSTEMS)))
        elif args.entails is not None:
            premises = tuple(parse_formula(text) for text in args.premise or [])
            conclusion = parse_formula(args.entails)
            for system in selected_systems(args.logic or "classical"):
                print(consequence_text(analyze_consequence(premises, conclusion, system)))
        elif args.variant:
            results = run_variant()
            print(variant_text(results))
            if args.output is not None:
                paths = save_results(results, args.output.expanduser())
                print(f"Сохранено файлов: {len(paths)}")
                print(f"Отчёт: {(args.output.expanduser() / 'report.md').resolve()}")
        else:
            run_interactive()
    except (FormulaError, ValueError, OSError) as error:
        print(f"Ошибка: {error}")
        return 2
    except RecursionError:
        print("Ошибка: слишком большая глубина вложенности формулы")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
