from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Variable:
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class Negation:
    operand: Formula

    def __str__(self) -> str:
        return f"!({self.operand})"


@dataclass(frozen=True)
class BinaryOperation:
    operator: str
    left: Formula
    right: Formula

    def __str__(self) -> str:
        return f"({self.left} {self.operator} {self.right})"


Formula = Variable | Negation | BinaryOperation