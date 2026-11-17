from dataclasses import dataclass

from .errors import FormulaError


@dataclass(frozen=True)
class Token:
    value: str
    position: int


OPERATORS = {
    "!": "!",
    "¬": "!",
    "&": "&",
    "∧": "&",
    "|": "|",
    "∨": "|",
    "→": "->",
    "⊃": "->",
    "(": "(",
    ")": ")",
}


def tokenize(text: str) -> list[Token]:
    tokens = []
    index = 0

    while index < len(text):
        character = text[index]

        if character.isspace():
            index += 1
            continue

        if text.startswith("->", index):
            tokens.append(Token("->", index + 1))
            index += 2
            continue

        if "a" <= character <= "z":
            tokens.append(Token(character, index + 1))
            index += 1
            continue

        if character in OPERATORS:
            value = OPERATORS[character]
            tokens.append(Token(value, index + 1))
            index += 1
            continue

        raise FormulaError(
            f"недопустимый символ {character!r} "
            f"в позиции {index + 1}."
        )

    tokens.append(Token("EOF", len(text) + 1))
    return tokens
