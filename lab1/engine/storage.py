import json
from pathlib import Path
from shutil import copy2
from time import time_ns

from .errors import FormulaError
from .parser import parse_formula
from .logic_verifier import Proof


class StorageError(Exception):
    pass


def save_session(proof: Proof, path: Path) -> None:
    data = {
        "format": "logic-verifier-v1",
        "variant": 4,
        "formulas": [
            str(step.formula)
            for step in proof.steps
        ],
    }

    temporary_path = path.with_suffix(path.suffix + ".tmp")

    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        text = json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        )

        temporary_path.write_text(
            text + "\n",
            encoding="utf-8",
        )

        temporary_path.replace(path)

    except OSError as error:
        raise StorageError(
            f"не удалось сохранить доказательство: {error}"
        ) from error


def load_session(path: Path) -> Proof:
    proof = Proof()

    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return proof
    except (OSError, UnicodeError) as error:
        raise StorageError(
            f"не удалось прочитать файл сессии: {error}"
        ) from error

    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise StorageError(
            "файл сессии содержит некорректный json."
        ) from error

    if not isinstance(data, dict):
        raise StorageError("в файле сессии ожидался json-объект.")

    if data.get("format") != "logic-verifier-v1":
        raise StorageError("неизвестный формат файла сессии.")

    if data.get("variant") != 4:
        raise StorageError("файл сессии относится к другому варианту.")

    formulas = data.get("formulas")

    if not isinstance(formulas, list):
        raise StorageError("в файле отсутствует список формул.")

    for number, text in enumerate(formulas, start=1):
        if not isinstance(text, str):
            raise StorageError(
                f"шаг №{number}: формула должна быть строкой."
            )

        try:
            formula = parse_formula(text)
        except FormulaError as error:
            raise StorageError(
                f"шаг №{number}: ошибка записи формулы: {error}"
            ) from error

        if proof.find_step(formula) is not None:
            raise StorageError(
                f"шаг №{number}: повтор уже принятой формулы."
            )

        step = proof.verify_and_add(formula)

        if step is None:
            raise StorageError(
                f"шаг №{number}: формула не обоснована "
                "аксиомами или предыдущими шагами по mp."
            )

    return proof


def backup_session(path: Path) -> Path | None:
    backup_path = path.with_name(
        f"{path.stem}.backup-{time_ns()}{path.suffix}"
    )

    try:
        copy2(path, backup_path)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StorageError(
            f"не удалось создать резервную копию: {error}"
        ) from error

    return backup_path
