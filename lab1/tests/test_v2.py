import io
import sys
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

LAB1_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB1_DIR))

import main as app
from engine.ast import BinaryOperation, Negation, Variable
from engine.axioms import match_axiom
from engine.errors import FormulaError
from engine.parser import parse_formula
from engine.storage import StorageError, backup_session, load_session, save_session
from engine.logic_verifier import Proof


PROOF = (
    "p -> ((p -> p) -> p)",
    "(p -> ((p -> p) -> p)) -> ((p -> (p -> p)) -> (p -> p))",
    "(p -> (p -> p)) -> (p -> p)",
    "p -> (p -> p)",
    "p -> p",
)

AXIOM_CASES = (
    (1, "(a & !b) -> ((c | d) -> (a & !b))"),
    (2, "((a | b) -> ((c & d) -> !e)) -> "
        "(((a | b) -> (c & d)) -> ((a | b) -> !e))"),
    (3, "((a | b) & !(c -> d)) -> (a | b)"),
    (4, "((a | b) & !(c -> d)) -> !(c -> d)"),
    (5, "(a | b) -> (!(c -> d) -> ((a | b) & !(c -> d)))"),
    (6, "(a & !b) -> ((a & !b) | (c -> d))"),
    (7, "(c -> d) -> ((a & !b) | (c -> d))"),
    (8, "((a & b) -> !c) -> "
        "(((d | e) -> !c) -> (((a & b) | (d | e)) -> !c))"),
    (9, "!(a | b) -> ((a | b) -> (c & d))"),
    (10, "((a | b) -> (c & d)) -> "
         "(((a | b) -> !(c & d)) -> !(a | b))"),
    (11, "(a -> !b) | !(a -> !b)"),
)


def make_proof(formulas=PROOF):
    proof = Proof()
    for text in formulas:
        if proof.verify_and_add(parse_formula(text)) is None:
            raise AssertionError(f"формула не принята: {text}")
    return proof


class ParserTests(unittest.TestCase):
    def test_valid_formulas_and_tree(self):
        self.assertEqual(
            parse_formula("p -> !q"),
            BinaryOperation("->", Variable("p"), Negation(Variable("q"))),
        )
        pairs = (
            ("(((a) -> b)) -> (f -> ((p -> (q))))",
             "(a -> b) -> (f -> (p -> q))"),
            ("(((p)))", "p"),
            ("¬(p ∧ q) ⊃ (r ∨ p)", "!(p & q) -> (r | p)"),
            (" p\t -> ( q -> p ) ", "p -> (q -> p)"),
            ("p | q & r", "p | (q & r)"),
            ("!p & q", "(!p) & q"),
        )
        for actual, expected in pairs:
            with self.subTest(formula=actual):
                self.assertEqual(parse_formula(actual), parse_formula(expected))

    def test_invalid_formulas(self):
        examples = (
            "p -> (p -> p))", "mn -> (p -> p)", "q -> (p p)",
            "-> a -> b -> c", "a -> b -> c ->",
            "", "   ", "()", "p q", "p1", "p @ q", "!", "p &",
        )
        for text in examples:
            with self.subTest(formula=text):
                with self.assertRaises(FormulaError):
                    parse_formula(text)

    def test_associativity_and_round_trip(self):
        self.assertEqual(
            parse_formula("p -> q -> r"), parse_formula("p -> (q -> r)")
        )
        self.assertNotEqual(
            parse_formula("p -> q -> r"), parse_formula("(p -> q) -> r")
        )
        for text in ("!!p", "p -> q -> r", "!(p | q) & (r -> s)"):
            with self.subTest(formula=text):
                tree = parse_formula(text)
                self.assertEqual(parse_formula(str(tree)), tree)


class ProofTests(unittest.TestCase):
    def test_all_axioms_and_substitutions(self):
        for number, text in AXIOM_CASES:
            with self.subTest(axiom=number):
                step = Proof().verify_and_add(parse_formula(text))
                self.assertIsNotNone(step)
                self.assertIsNotNone(step.axiom)
                self.assertEqual(step.axiom.number, number)
                self.assertIsNone(step.mp)
        result = match_axiom(parse_formula(AXIOM_CASES[0][1]))
        self.assertEqual(result.substitutions, {
            "p": parse_formula("a & !b"),
            "q": parse_formula("c | d"),
        })

    def test_inconsistent_or_unjustified_formulas(self):
        examples = (
            "a -> (b -> c)",
            "(a & !b) -> ((c | d) -> (a & b))",
            "(a -> b) -> ((a -> !c) -> !a)",
            "p", "a -> b", "p -> p",
        )
        for text in examples:
            with self.subTest(formula=text):
                proof = Proof()
                self.assertIsNone(proof.verify_and_add(parse_formula(text)))
                self.assertEqual(proof.steps, [])

    def test_full_proof_and_mp_explanations(self):
        proof = make_proof()
        self.assertEqual([s.number for s in proof.steps], [1, 2, 3, 4, 5])
        for index, number in ((0, 1), (1, 2), (3, 1)):
            self.assertEqual(proof.steps[index].axiom.number, number)
        for index, implication_index, antecedent_index in ((2, 1, 0), (4, 2, 3)):
            mp = proof.steps[index].mp
            self.assertIsNotNone(mp)
            self.assertIsNone(proof.steps[index].axiom)
            self.assertEqual(mp.implication, proof.steps[implication_index].formula)
            self.assertEqual(mp.antecedent, proof.steps[antecedent_index].formula)
        self.assertEqual(proof.steps[-1].formula, parse_formula("p -> p"))

    def test_mp_requires_previous_premises(self):
        for previous in ((), (PROOF[0],), (PROOF[1],)):
            with self.subTest(previous=previous):
                proof = make_proof(previous)
                count = len(proof.steps)
                conclusion = parse_formula(PROOF[2])
                self.assertIsNone(proof.verify_and_add(conclusion))
                self.assertEqual(len(proof.steps), count)
                for text in PROOF[:2]:
                    proof.verify_and_add(parse_formula(text))
                step = proof.verify_and_add(conclusion)
                self.assertIsNotNone(step)
                self.assertEqual(step.number, 3)
                self.assertIsNotNone(step.mp)

    def test_duplicate_and_history_lookup(self):
        proof = make_proof(PROOF[:1])
        duplicate = parse_formula("(((p))) -> (((p -> p) -> p))")
        step = proof.verify_and_add(duplicate)
        self.assertIs(step, proof.steps[0])
        self.assertIs(proof.find_step(duplicate), step)
        self.assertIsNone(proof.find_step(parse_formula("q")))
        self.assertEqual(len(proof.steps), 1)

    def test_mp_with_builtin_axiom(self):
        proof = Proof()
        a = "p -> (q -> p)"
        proof.verify_and_add(parse_formula(f"({a}) -> (z -> ({a}))"))
        step = proof.verify_and_add(parse_formula(f"z -> ({a})"))
        self.assertIsNotNone(step)
        self.assertIsNotNone(step.mp)
        self.assertEqual(step.mp.antecedent_source, "аксиома №1")


class TemporarySessionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "data" / "session.json"


class StorageTests(TemporarySessionTests):
    def test_save_restore_and_continue_proof(self):
        self.assertEqual(load_session(self.path).steps, [])
        original = make_proof(PROOF[:3])
        save_session(original, self.path)
        restored = load_session(self.path)
        self.assertEqual(restored.steps, original.steps)
        for text in PROOF[3:]:
            self.assertIsNotNone(restored.verify_and_add(parse_formula(text)))
        save_session(restored, self.path)
        self.assertEqual(load_session(self.path).steps, make_proof().steps)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["variant"], 4)
        self.assertEqual(data["formulas"], [str(s.formula) for s in restored.steps])

    def test_corrupted_sessions_are_rejected_and_preserved(self):
        base = {"format": "logic-verifier-v1", "variant": 4, "formulas": []}
        cases = [
            "{ broken JSON",
            json.dumps([]),
            json.dumps(dict(base, format="unknown")),
            json.dumps(dict(base, variant=1)),
            json.dumps(dict(base, formulas="p")),
            json.dumps(dict(base, formulas=[123])),
            json.dumps(dict(base, formulas=["p ->"])),
            json.dumps(dict(base, formulas=["a -> b"])),
            json.dumps(dict(base, formulas=[PROOF[0], PROOF[0]])),
            json.dumps(dict(base, formulas=[PROOF[2], PROOF[0], PROOF[1]])),
        ]
        self.path.parent.mkdir(parents=True)
        for text in cases:
            with self.subTest(contents=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(StorageError):
                    load_session(self.path)
                self.assertEqual(self.path.read_text(encoding="utf-8"), text)

    def test_failed_save_backup_and_retry(self):
        save_session(make_proof(PROOF[:3]), self.path)
        original = self.path.read_text(encoding="utf-8")
        with patch.object(Path, "replace", side_effect=OSError("нет доступа")):
            with self.assertRaises(StorageError):
                save_session(make_proof(), self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)
        with patch("engine.storage.copy2", side_effect=OSError("нет доступа")):
            with self.assertRaises(StorageError):
                backup_session(self.path)
        backup = backup_session(self.path)
        self.assertIsNotNone(backup)
        self.assertEqual(backup.read_text(encoding="utf-8"), original)
        save_session(make_proof(), self.path)
        self.assertEqual(len(load_session(self.path).steps), 5)
        self.assertEqual(len(load_session(backup).steps), 3)


class ConsoleTests(TemporarySessionTests):
    def run_console(self, inputs):
        output = io.StringIO()
        with patch.object(app, "SESSION_PATH", self.path):
            with patch("builtins.input", side_effect=inputs):
                with redirect_stdout(output):
                    app.main()
        return output.getvalue()

    def test_commands_errors_and_complete_proof(self):
        output = self.run_console([
            "help", "axioms", "unknown", "p ->", "a -> b",
            *PROOF, PROOF[-1], "list", "save", "exit",
        ])
        for message in (
            "команды:", "11. p | !p", "неизвестная команда",
            "ошибка:", "не обосновано:", "mp:",
            "уже есть: шаг №5", "сохранено",
        ):
            with self.subTest(message=message):
                self.assertIn(message, output)
        self.assertEqual(len(load_session(self.path).steps), 5)
        self.assertEqual(output.count("сохранено"), 1)

    def test_auto_save_before_next_input(self):
        answers = iter([PROOF[0]])

        def fake_input(_prompt):
            try:
                return next(answers)
            except StopIteration:

                self.assertTrue(self.path.is_file())
                self.assertEqual(len(load_session(self.path).steps), 1)
                raise EOFError

        output = self.run_console(fake_input)
        self.assertIn("выход", output)
        self.assertNotIn("сохранено", output)
        self.assertEqual(len(load_session(self.path).steps), 1)

    def test_new_session_and_corrupted_file_protection(self):
        save_session(make_proof(), self.path)
        output = self.run_console(["new", "list", "exit"])
        self.assertIn("загружено шагов: 5", output)
        self.assertIn("шагов пока нет", output)
        self.assertNotIn("введите 'да'", output)
        self.assertEqual(load_session(self.path).steps, [])
        backups = list(self.path.parent.glob("session.backup-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(len(load_session(backups[0]).steps), 5)

        broken = "{ broken JSON"
        self.path.write_text(broken, encoding="utf-8")
        output = self.run_console([PROOF[0], "save", "exit"])
        self.assertIn("ошибка загрузки:", output)
        self.assertEqual(self.path.read_text(encoding="utf-8"), broken)


if __name__ == "__main__":
    unittest.main()
