import json
import math
from pathlib import Path


TERMS = ("low", "medium", "high")
VARIABLES = ("impact", "urgency")
OPERATIONS = {
    "minmax": "минимум / максимум",
    "probabilistic": "произведение / вероятностная сумма",
}

RULES = (
    ("R1", ("and", ("impact", "low"), ("urgency", "low"))),
    ("R2", ("and", ("impact", "low"), ("urgency", "medium"))),
    ("R3", ("and", ("impact", "medium"), ("urgency", "low"))),
    ("R4", ("and", ("impact", "medium"), ("urgency", "medium"))),
    ("R5", ("or", ("and", ("impact", "low"), ("urgency", "high")),
            ("and", ("impact", "high"), ("urgency", "low")))),
    ("R6", ("or", ("and", ("impact", "medium"), ("urgency", "high")),
            ("and", ("impact", "high"), ("urgency", "medium")))),
    ("R7", ("and", ("impact", "high"), ("urgency", "high"))),
)


def number(value, name, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}: требуется число")
    try:
        result = float(value)
    except OverflowError:
        raise ValueError(f"{name}: слишком большое число") from None
    if not math.isfinite(result):
        raise ValueError(f"{name}: число должно быть конечным")
    if low is not None and result < low:
        raise ValueError(f"{name}: значение должно быть не меньше {low}")
    if high is not None and result > high:
        raise ValueError(f"{name}: значение должно быть не больше {high}")
    return result


def fields(value, required, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name}: требуется объект JSON")
    for key in required:
        if key not in value:
            raise ValueError(f"{name}: отсутствует поле {key}")


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        raise ValueError(f"Не удалось прочитать {path}: {error}") from None


def validate_function(spec, name):
    fields(spec, ("type",), name)
    kind = spec["type"]
    parameters = {
        "sigmoid": ("a", "c"),
        "gaussian": ("c", "sigma"),
        "bell": ("a", "b", "c"),
    }
    if not isinstance(kind, str) or kind not in parameters:
        raise ValueError(f"{name}: неизвестный тип функции")
    fields(spec, parameters[kind], name)
    for key in parameters[kind]:
        number(spec[key], f"{name}.{key}")
    if kind == "sigmoid" and spec["a"] == 0:
        raise ValueError(f"{name}: a не должно быть равно нулю")
    if kind == "gaussian" and spec["sigma"] <= 0:
        raise ValueError(f"{name}: sigma должно быть положительным")
    if kind == "bell" and (spec["a"] <= 0 or spec["b"] <= 0):
        raise ValueError(f"{name}: a и b должны быть положительными")


def membership(x, spec):
    x = number(x, "Аргумент функции")
    validate_function(spec, "Функция принадлежности")
    c = float(spec["c"])
    if spec["type"] == "sigmoid":
        t = float(spec["a"]) * (x - c)
        if t >= 0:
            value = 1 / (1 + math.exp(-t))
        else:
            e = math.exp(t)
            value = e / (1 + e)
    elif spec["type"] == "gaussian":
        distance = (x - c) / float(spec["sigma"])
        value = math.exp(-0.5 * distance * distance)
    else:
        distance = abs((x - c) / float(spec["a"]))
        if distance == 0:
            value = 1.0
        else:
            t = float(spec["b"]) * (2 * math.log(distance))
            if t >= 0:
                e = math.exp(-t)
                value = e / (1 + e)
            else:
                value = 1 / (1 + math.exp(t))
    return number(value, "Степень принадлежности", 0, 1)


def validate_config(config):
    fields(config, ("operations", "membership", "consequents"), "Конфигурация")
    if not isinstance(config["operations"], str) or config["operations"] not in OPERATIONS:
        raise ValueError("operations: выберите minmax или probabilistic")
    fields(config["membership"], VARIABLES, "membership")
    for variable in VARIABLES:
        functions = config["membership"][variable]
        fields(functions, TERMS, f"membership.{variable}")
        for term in TERMS:
            validate_function(functions[term], f"{variable}.{term}")
    fields(config["consequents"], [name for name, _ in RULES], "consequents")
    for name, _ in RULES:
        number(config["consequents"][name], f"consequents.{name}", 0, 100)
    return config


def load_config(path):
    return validate_config(read_json(path))


def validate_incidents(data):
    fields(data, ("incidents",), "Входные данные")
    incidents = data["incidents"]
    if not isinstance(incidents, list) or not incidents:
        raise ValueError("incidents: требуется непустой список")
    checked = []
    identifiers = set()
    for index, item in enumerate(incidents, 1):
        label = f"Инцидент {index}"
        fields(item, ("id", "impact", "urgency"), label)
        if not isinstance(item["id"], str) or not item["id"].strip():
            raise ValueError(f"{label}: id должен быть непустой строкой")
        identifier = item["id"].strip()
        if identifier in identifiers:
            raise ValueError(f"Повторяется идентификатор {identifier}")
        identifiers.add(identifier)
        incident = dict(item)
        incident["id"] = identifier
        incident["impact"] = number(item["impact"], f"{identifier}.impact", 0, 100)
        incident["urgency"] = number(item["urgency"], f"{identifier}.urgency", 0, 10)
        for key in ("description", "reason"):
            if key in item and (not isinstance(item[key], str) or not item[key].strip()):
                raise ValueError(f"{identifier}.{key}: требуется непустая строка")
        if "n_total" in item or "n_affected" in item:
            fields(item, ("n_total", "n_affected"), identifier)
            for key in ("n_total", "n_affected"):
                if isinstance(item[key], bool) or not isinstance(item[key], int):
                    raise ValueError(f"{identifier}.{key}: требуется целое число")
                number(item[key], f"{identifier}.{key}", 0)
            if item["n_total"] <= 0 or item["n_affected"] > item["n_total"]:
                raise ValueError(f"{identifier}: неверное количество пользователей")
            impact = item["n_affected"] / item["n_total"] * 100
            if not math.isclose(impact, incident["impact"], rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError(f"{identifier}: impact не совпадает с долей пользователей")
        checked.append(incident)
    return checked


def load_incidents(path):
    return validate_incidents(read_json(path))


def logical_operation(a, b, operator, operations):
    number(a, "Левый аргумент операции", 0, 1)
    number(b, "Правый аргумент операции", 0, 1)
    if operations not in OPERATIONS or operator not in ("and", "or"):
        raise ValueError("Неизвестная логическая операция")
    if operations == "minmax":
        return min(a, b) if operator == "and" else max(a, b)
    return a * b if operator == "and" else a + b - a * b


def activate(condition, degrees, operations, steps):
    kind = condition[0]
    if kind in VARIABLES:
        term = condition[1]
        return degrees[kind][term], f"{kind.title()}.{term.title()}"
    a, left = activate(condition[1], degrees, operations, steps)
    b, right = activate(condition[2], degrees, operations, steps)
    value = logical_operation(a, b, kind, operations)
    label = f"t{len(steps) + 1}"
    steps.append({"name": label, "operator": kind, "left": left, "right": right,
                  "a": a, "b": b, "value": value})
    return value, label


def calculate(incident, config):
    validate_config(config)
    incident = validate_incidents({"incidents": [incident]})[0]
    degrees = {}
    for variable in VARIABLES:
        degrees[variable] = {}
        for term in TERMS:
            degrees[variable][term] = membership(
                incident[variable], config["membership"][variable][term])
    rules = []
    for name, condition in RULES:
        steps = []
        alpha, _ = activate(condition, degrees, config["operations"], steps)
        z = float(config["consequents"][name])
        rules.append({"id": name, "alpha": alpha, "z": z, "steps": steps,
                      "weighted": alpha * z, "weighted_square": alpha * z * z})
    total = math.fsum(rule["alpha"] for rule in rules)
    if total <= 0:
        raise ValueError(f"{incident['id']}: ни одно правило не активировано; проверьте настройки")
    weighted = math.fsum(rule["weighted"] for rule in rules)
    weighted_square = math.fsum(rule["weighted_square"] for rule in rules)
    for rule in rules:
        rule["wa_contribution"] = rule["weighted"] / total
        rule["rms_square_contribution"] = rule["weighted_square"] / total
    wa = number(min(100.0, weighted / total), "Priority WA", 0, 100)
    rms = number(min(100.0, math.sqrt(weighted_square / total)), "Priority RMS", 0, 100)
    return {"incident": incident, "operations": config["operations"], "degrees": degrees, "rules": rules,
            "alpha_sum": total, "weighted_sum": weighted,
            "weighted_square_sum": weighted_square, "wa": wa, "rms": rms}


def process(incidents, config):
    incidents = validate_incidents({"incidents": incidents})
    return [calculate(incident, config) for incident in incidents]


def ranking(results, method):
    if method not in ("wa", "rms"):
        raise ValueError("Метод ранжирования: wa или rms")
    return sorted(results, key=lambda result: -result[method])
