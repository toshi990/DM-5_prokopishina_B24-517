from .ast import BinaryOperation, Formula, Negation, Variable
from .errors import FormulaError
from .lexer import Token, tokenize


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0

    def current(self) -> Token:
        return self.tokens[self.index]

    def match(self, value: str) -> bool:
        if self.current().value == value:
            self.index += 1
            return True

        return False

    def parse(self) -> Formula:
        tree = self.parse_implication()

        if self.current().value != "EOF":
            token = self.current()
            raise FormulaError(
                f"лишний элемент {token.value!r} "
                f"в позиции {token.position}."
            )

        return tree

    def parse_implication(self) -> Formula:
        left = self.parse_disjunction()

        if self.match("->"):
            right = self.parse_implication()
            return BinaryOperation("->", left, right)

        return left

    def parse_disjunction(self) -> Formula:
        left = self.parse_conjunction()

        while self.match("|"):
            right = self.parse_conjunction()
            left = BinaryOperation("|", left, right)

        return left

    def parse_conjunction(self) -> Formula:
        left = self.parse_unary()

        while self.match("&"):
            right = self.parse_unary()
            left = BinaryOperation("&", left, right)

        return left

    def parse_unary(self) -> Formula:
        if self.match("!"):
            return Negation(self.parse_unary())

        if self.match("("):
            tree = self.parse_implication()

            if not self.match(")"):
                token = self.current()
                raise FormulaError(
                    f"ожидалась закрывающая скобка ')' "
                    f"в позиции {token.position}."
                )

            return tree

        token = self.current()

        if len(token.value) == 1 and "a" <= token.value <= "z":
            self.index += 1
            return Variable(token.value)

        found = (
            "конец строки"
            if token.value == "EOF"
            else repr(token.value)
        )

        raise FormulaError(
            f"ожидалась переменная, отрицание или открывающая "
            f"скобка в позиции {token.position}; получено: {found}."
        )


def parse_formula(text: str) -> Formula:
    if not text.strip():
        raise FormulaError("формула не должна быть пустой.")

    tokens = tokenize(text)
    parser = Parser(tokens)
    return parser.parse()
