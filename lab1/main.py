from pathlib import Path

from engine.axioms import AXIOM_TEXTS
from engine.errors import FormulaError
from engine.parser import parse_formula
from engine.storage import (
    StorageError,
    backup_session,
    load_session,
    save_session,
)
from engine.logic_verifier import Proof, ProofStep


SESSION_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "session.json"
)


def print_help() -> None:
    print("переменные: a–z; операции: !, &, |, -> (¬, ∧, ∨, →, ⊃)")
    print("команды:")
    print("help — справка, axioms — аксиомы, list — шаги")
    print("save — сохранить, new — начать заново, exit — выход")


def print_axioms() -> None:
    for number, text in enumerate(AXIOM_TEXTS, start=1):
        print(f"{number}. {text}")


def print_step(step: ProofStep) -> None:
    print(f"{step.number}. {step.formula}")

    if step.axiom is not None:
        print(f"   аксиома №{step.axiom.number}")

    elif step.mp is not None:
        print(
            f"   mp: {step.mp.implication_source}, "
            f"{step.mp.antecedent_source}"
        )


def print_history(proof: Proof) -> None:
    if not proof.steps:
        print("шагов пока нет")
        return

    for step in proof.steps:
        print_step(step)


def save_with_message(proof: Proof) -> bool:
    try:
        save_session(proof, SESSION_PATH)
    except StorageError as error:
        print(f"ошибка сохранения: {error}")
        return False

    return True


def main() -> None:
    print("верификатор доказательств, вариант 4")

    try:
        proof = load_session(SESSION_PATH)
        saving_enabled = True
        if proof.steps:
            print(f"загружено шагов: {len(proof.steps)}")

    except StorageError as error:
        proof = Proof()
        saving_enabled = False

        print(f"ошибка загрузки: {error}")
        print("файл не изменён; new — начать заново")

    print("help — команды")

    while True:
        try:
            text = input("\n> ")
        except (EOFError, KeyboardInterrupt):
            print()

            if saving_enabled:
                if not save_with_message(proof):
                    print("завершено без сохранения последних шагов")
                    break

            print("выход")
            break

        command = text.strip().lower()

        if command == "exit":
            if saving_enabled:
                if not save_with_message(proof):
                    print("выход отменён; повтори save или exit")
                    continue

            print("выход")
            break

        if command == "help":
            print_help()
            continue

        if command == "axioms":
            print_axioms()
            continue

        if command == "list":
            print_history(proof)
            continue

        if command == "save":
            if not saving_enabled:
                print("сначала введи new")
                continue

            if save_with_message(proof):
                print("сохранено")

            continue

        if command == "new":
            new_proof = Proof()

            try:
                backup_path = backup_session(SESSION_PATH)
                save_session(new_proof, SESSION_PATH)
            except StorageError as error:
                print(f"ошибка новой сессии: {error}")
                continue

            proof = new_proof
            saving_enabled = True

            if backup_path is not None:
                print(f"резервная копия: {backup_path.name}")

            print("новое доказательство")
            continue

        if command.isalpha() and len(command) > 1:
            print("неизвестная команда; help — справка")
            continue

        if not saving_enabled:
            print("сначала введи new")
            continue

        try:
            formula = parse_formula(text)
        except FormulaError as error:
            print(f"ошибка: {error}")
            continue

        existing = proof.find_step(formula)

        if existing is not None:
            print(f"уже есть: шаг №{existing.number}")
            continue

        step = proof.verify_and_add(formula)

        if step is None:
            print("не обосновано: нужна аксиома или mp")
            continue

        print_step(step)
        save_with_message(proof)


if __name__ == "__main__":
    main()
