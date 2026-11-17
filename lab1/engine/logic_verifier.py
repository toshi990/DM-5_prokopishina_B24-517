from dataclasses import dataclass

from .ast import BinaryOperation, Formula
from .axioms import AXIOMS, AxiomMatch, match_axiom

@dataclass(frozen=True)
class ModusPonensMatch:
    implication: Formula
    antecedent: Formula
    implication_source: str
    antecedent_source: str

@dataclass(frozen=True)
class ProofStep:
    number: int
    formula: Formula
    axiom: AxiomMatch | None
    mp: ModusPonensMatch | None = None

class Proof:
    def __init__(self):
        self.steps: list[ProofStep] = []

    def find_step(self, formula: Formula) -> ProofStep | None:
        for step in self.steps:
            if step.formula == formula:
                return step

        return None

    def try_add_axiom(self, formula: Formula) -> ProofStep | None:
        existing = self.find_step(formula)

        if existing is not None:
            return existing

        axiom = match_axiom(formula)

        if axiom is None:
            return None

        step = ProofStep(
            number=len(self.steps) + 1,
            formula=formula,
            axiom=axiom,
        )

        self.steps.append(step)
        return step

    def available_formulas(self) -> list[tuple[str, Formula]]:
        available = []

        for step in self.steps:
            available.append(
                (f"шаг №{step.number}", step.formula)
            )

        for number, axiom in enumerate(AXIOMS, start=1):
            available.append(
                (f"аксиома №{number}", axiom)
            )

        return available

    def find_mp(self, formula: Formula) -> ModusPonensMatch | None:
        available = self.available_formulas()

        for implication_source, implication in available:
            if not isinstance(implication, BinaryOperation):
                continue

            if implication.operator != "->":
                continue

            if implication.right != formula:
                continue

            for antecedent_source, antecedent in available:
                if antecedent == implication.left:
                    return ModusPonensMatch(
                        implication=implication,
                        antecedent=antecedent,
                        implication_source=implication_source,
                        antecedent_source=antecedent_source,
                    )

        return None

    def try_add_mp(self, formula: Formula) -> ProofStep | None:
        existing = self.find_step(formula)

        if existing is not None:
            return existing

        mp = self.find_mp(formula)

        if mp is None:
            return None

        step = ProofStep(
            number=len(self.steps) + 1,
            formula=formula,
            axiom=None,
            mp=mp,
        )

        self.steps.append(step)
        return step

    def verify_and_add(self, formula: Formula) -> ProofStep | None:
        step = self.try_add_axiom(formula)

        if step is not None:
            return step

        return self.try_add_mp(formula)

