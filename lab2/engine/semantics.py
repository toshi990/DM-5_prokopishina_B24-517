from dataclasses import dataclass
from fractions import Fraction


FALSE = Fraction(0)
UNKNOWN = Fraction(1, 2)
TRUE = Fraction(1)


@dataclass(frozen=True)
class LogicSystem:
    key: str
    name: str
    values: tuple[Fraction, ...]

    def negate(self, value: Fraction) -> Fraction:
        return TRUE - value

    def binary(self, operator: str, left: Fraction, right: Fraction) -> Fraction:
        if operator == "&":
            return min(left, right)
        if operator == "|":
            return max(left, right)
        if operator == "->":
            if self.key == "l3":
                return min(TRUE, TRUE - left + right)
            return max(TRUE - left, right)
        raise ValueError(f"Неизвестная операция: {operator}")


CLASSICAL = LogicSystem("classical", "Классическая", (FALSE, TRUE))
K3 = LogicSystem("k3", "K3", (FALSE, UNKNOWN, TRUE))
L3 = LogicSystem("l3", "L3", (FALSE, UNKNOWN, TRUE))
SYSTEMS = (CLASSICAL, K3, L3)
SYSTEM_BY_KEY = {system.key: system for system in SYSTEMS}


def format_value(value: Fraction) -> str:
    if value == UNKNOWN:
        return "1/2"
    return str(value)


def parse_value(text: str) -> Fraction:
    try:
        value = Fraction(text.strip().replace(",", ".").replace("½", "1/2"))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"Недопустимое значение {text!r}; ожидается 0, 1/2 или 1") from None
    if value not in (FALSE, UNKNOWN, TRUE):
        raise ValueError(f"Недопустимое значение {text!r}; ожидается 0, 1/2 или 1")
    return value


def parse_assignments(items: list[str]) -> dict[str, Fraction]:
    result: dict[str, Fraction] = {}
    for item in items:
        if item.count("=") != 1:
            raise ValueError(f"Оценка {item!r}: ожидается запись p=1/2")
        name, text = (part.strip() for part in item.split("="))
        if len(name) != 1 or not "a" <= name <= "z":
            raise ValueError(f"Недопустимое имя переменной: {name!r}")
        if name in result:
            raise ValueError(f"Повторная оценка переменной {name}")
        result[name] = parse_value(text)
    return result
