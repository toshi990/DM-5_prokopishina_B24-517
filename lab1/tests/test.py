import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main as app

from engine.ast import BinaryOperation, Negation, Variable
from engine.axioms import AXIOM_TEXTS, match_axiom
from engine.errors import FormulaError
from engine.parser import parse_formula
from engine.storage import (
    StorageError,
    backup_session,
    load_session,
    save_session,
)
from engine.logic_verifier import Proof


PROOF_P_TO_P = (
    "p -> ((p -> p) -> p)",
    "(p -> ((p -> p) -> p)) -> "
    "((p -> (p -> p)) -> (p -> p))",
    "(p -> (p -> p)) -> (p -> p)",
    "p -> (p -> p)",
    "p -> p",
)


COMPLEX_AXIOMS = (
    (
        1,
        "(a & !b) -> ((c | d) -> (a & !b))",
        {"p": "a & !b", "q": "c | d"},
    ),
    (
        2,
        "((a | b) -> ((c & d) -> !e)) -> "
        "(((a | b) -> (c & d)) -> ((a | b) -> !e))",
        {"s": "a | b", "p": "c & d", "q": "!e"},
    ),
    (
        3,
        "((a | b) & !(c -> d)) -> (a | b)",
        {"p": "a | b", "q": "!(c -> d)"},
    ),
    (
        4,
        "((a | b) & !(c -> d)) -> !(c -> d)",
        {"p": "a | b", "q": "!(c -> d)"},
    ),
    (
        5,
        "(a | b) -> "
        "(!(c -> d) -> ((a | b) & !(c -> d)))",
        {"p": "a | b", "q": "!(c -> d)"},
    ),
    (
        6,
        "(a & !b) -> ((a & !b) | (c -> d))",
        {"p": "a & !b", "q": "c -> d"},
    ),
    (
        7,
        "(c -> d) -> ((a & !b) | (c -> d))",
        {"p": "a & !b", "q": "c -> d"},
    ),
    (
        8,
        "((a & b) -> !c) -> "
        "(((d | e) -> !c) -> "
        "(((a & b) | (d | e)) -> !c))",
        {"p": "a & b", "q": "d | e", "r": "!c"},
    ),
    (
        9,
        "!(a | b) -> ((a | b) -> (c & d))",
        {"p": "a | b", "q": "c & d"},
    ),
    (
        10,
        "((a | b) -> (c & d)) -> "
        "(((a | b) -> !(c & d)) -> !(a | b))",
        {"p": "a | b", "q": "c & d"},
    ),
    (
        11,
        "(a -> !b) | !(a -> !b)",
        {"p": "a -> !b"},
    ),
)


def make_proof(formulas=PROOF_P_TO_P):
    proof = Proof()

    for text in formulas:
        step = proof.verify_and_add(parse_formula(text))

        if step is None:
            raise AssertionError(
                f"не удалось принять формулу: {text}"
            )

    return proof


class ParserTests(unittest.TestCase):

    def test_variable_tree(self):
        self.assertEqual(
            parse_formula("p"),
            Variable("p"),
        )

    def test_negation_tree(self):
        self.assertEqual(
            parse_formula("!p"),
            Negation(Variable("p")),
        )

    def test_binary_tree(self):
        self.assertEqual(
            parse_formula("p -> !q"),
            BinaryOperation(
                "->",
                Variable("p"),
                Negation(Variable("q")),
            ),
        )

    def test_valid_example_from_methodical_material(self):
        actual = parse_formula(
            "(((a) -> b)) -> (f -> ((p -> (q))))"
        )
        expected = parse_formula(
            "(a -> b) -> (f -> (p -> q))"
        )

        self.assertEqual(actual, expected)

    def test_invalid_examples_from_methodical_material(self):
        examples = (
            "p -> (p -> p))",
            "mn -> (p -> p)",
            "q -> (p p)",
            "-> a -> b -> c",
            "a -> b -> c ->",
        )

        for text in examples:
            with self.subTest(formula=text):
                with self.assertRaises(FormulaError):
                    parse_formula(text)

    def test_other_invalid_inputs(self):
        examples = (
            "",
            "   ",
            "()",
            "p q",
            "pq",
            "p1",
            "p ->",
            "(p -> q",
            "p -> q)",
            "p @ q",
            "p / q",
            "!",
            "p &",
            "| p",
            "p || q",
        )

        for text in examples:
            with self.subTest(formula=text):
                with self.assertRaises(FormulaError):
                    parse_formula(text)

    def test_redundant_parentheses(self):
        examples = (
            "p",
            "(p)",
            "(((p)))",
        )

        for text in examples:
            with self.subTest(formula=text):
                self.assertEqual(
                    parse_formula(text),
                    Variable("p"),
                )

    def test_spaces_do_not_change_tree(self):
        self.assertEqual(
            parse_formula(" p\t -> \t( q -> p ) "),
            parse_formula("p->(q->p)"),
        )

    def test_operator_aliases(self):
        expected = parse_formula(
            "!(p & q) -> (r | p)"
        )

        examples = (
            "¬(p ∧ q) → (r ∨ p)",
            "¬(p ∧ q) ⊃ (r ∨ p)",
        )

        for text in examples:
            with self.subTest(formula=text):
                self.assertEqual(
                    parse_formula(text),
                    expected,
                )

    def test_operator_precedence(self):
        pairs = (
            ("!p & q", "(!p) & q"),
            ("p | q & r", "p | (q & r)"),
            ("p & q -> r | s", "(p & q) -> (r | s)"),
        )

        for actual, expected in pairs:
            with self.subTest(formula=actual):
                self.assertEqual(
                    parse_formula(actual),
                    parse_formula(expected),
                )

    def test_implication_is_right_associative(self):
        self.assertEqual(
            parse_formula("p -> q -> r"),
            parse_formula("p -> (q -> r)"),
        )

        self.assertNotEqual(
            parse_formula("p -> q -> r"),
            parse_formula("(p -> q) -> r"),
        )

    def test_parentheses_override_precedence(self):
        self.assertNotEqual(
            parse_formula("(p | q) & r"),
            parse_formula("p | (q & r)"),
        )

    def test_string_representation_can_be_parsed_again(self):
        examples = (
            "!!p",
            "p -> q -> r",
            "!(p | q) & (r -> s)",
            "(a & !b) -> ((c | d) -> (a & !b))",
        )

        for text in examples:
            with self.subTest(formula=text):
                tree = parse_formula(text)

                self.assertEqual(
                    parse_formula(str(tree)),
                    tree,
                )


class AxiomTests(unittest.TestCase):

    def test_all_original_axioms(self):
        self.assertEqual(len(AXIOM_TEXTS), 11)

        for number, text in enumerate(AXIOM_TEXTS, start=1):
            with self.subTest(axiom=number):
                result = match_axiom(parse_formula(text))

                self.assertIsNotNone(result)
                self.assertEqual(result.number, number)

    def test_complex_instances_of_all_axioms(self):
        for number, text, substitutions in COMPLEX_AXIOMS:
            with self.subTest(axiom=number):
                result = match_axiom(parse_formula(text))

                self.assertIsNotNone(result)
                self.assertEqual(result.number, number)

                expected = {
                    name: parse_formula(value)
                    for name, value in substitutions.items()
                }

                self.assertEqual(
                    result.substitutions,
                    expected,
                )

    def test_inconsistent_substitutions_are_rejected(self):
        examples = (
            "a -> (b -> c)",
            "(a & !b) -> ((c | d) -> (a & b))",
            "((a | b) & c) -> (a | d)",
            "(a -> b) -> ((a -> !c) -> !a)",
        )

        for text in examples:
            with self.subTest(formula=text):
                self.assertIsNone(
                    match_axiom(parse_formula(text))
                )

    def test_other_formulas_are_not_axioms(self):
        examples = (
            "p",
            "a & b",
            "a | b",
            "p -> p",
        )

        for text in examples:
            with self.subTest(formula=text):
                self.assertIsNone(
                    match_axiom(parse_formula(text))
                )

    def test_substitutions_are_independent_between_checks(self):
        first = match_axiom(
            parse_formula("a -> (b -> a)")
        )
        second = match_axiom(
            parse_formula("c -> (d -> c)")
        )

        self.assertEqual(
            first.substitutions["p"],
            Variable("a"),
        )
        self.assertEqual(
            second.substitutions["p"],
            Variable("c"),
        )


class ProofTests(unittest.TestCase):

    def test_new_proof_is_empty(self):
        self.assertEqual(Proof().steps, [])

    def test_axiom_is_added_with_explanation(self):
        proof = Proof()
        formula = parse_formula("a -> (b -> a)")

        step = proof.verify_and_add(formula)

        self.assertIsNotNone(step)
        self.assertEqual(step.number, 1)
        self.assertEqual(step.formula, formula)
        self.assertEqual(step.axiom.number, 1)
        self.assertIsNone(step.mp)
        self.assertEqual(len(proof.steps), 1)

    def test_duplicate_is_not_added(self):
        proof = Proof()

        first = proof.verify_and_add(
            parse_formula("p -> (q -> p)")
        )
        second = proof.verify_and_add(
            parse_formula("(((p))) -> ((q -> p))")
        )

        self.assertIs(second, first)
        self.assertEqual(len(proof.steps), 1)

    def test_rejected_formula_is_not_added(self):
        proof = Proof()

        result = proof.verify_and_add(
            parse_formula("a -> b")
        )

        self.assertIsNone(result)
        self.assertEqual(proof.steps, [])

    def test_full_proof_p_implies_p(self):
        proof = make_proof()

        self.assertEqual(len(proof.steps), 5)
        self.assertEqual(
            [step.number for step in proof.steps],
            [1, 2, 3, 4, 5],
        )

        self.assertEqual(proof.steps[0].axiom.number, 1)
        self.assertEqual(proof.steps[1].axiom.number, 2)
        self.assertIsNotNone(proof.steps[2].mp)
        self.assertEqual(proof.steps[3].axiom.number, 1)
        self.assertIsNotNone(proof.steps[4].mp)

        self.assertEqual(
            proof.steps[-1].formula,
            parse_formula("p -> p"),
        )

    def test_mp_explanation_contains_both_premises(self):
        proof = make_proof(PROOF_P_TO_P[:3])
        mp = proof.steps[2].mp

        self.assertIsNotNone(mp)
        self.assertEqual(
            mp.implication,
            parse_formula(PROOF_P_TO_P[1]),
        )
        self.assertEqual(
            mp.antecedent,
            parse_formula(PROOF_P_TO_P[0]),
        )
        self.assertEqual(mp.implication_source, "шаг №2")
        self.assertEqual(mp.antecedent_source, "шаг №1")

    def test_mp_requires_both_premises(self):


        for previous in (
            (),
            (PROOF_P_TO_P[0],),
            (PROOF_P_TO_P[1],),
        ):
            with self.subTest(previous=previous):
                proof = make_proof(previous)
                previous_count = len(proof.steps)

                result = proof.verify_and_add(
                    parse_formula(PROOF_P_TO_P[2])
                )

                self.assertIsNone(result)
                self.assertEqual(
                    len(proof.steps),
                    previous_count,
                )

    def test_rejected_step_can_be_accepted_after_premises(self):
        proof = Proof()
        conclusion = parse_formula(PROOF_P_TO_P[2])

        self.assertIsNone(
            proof.verify_and_add(conclusion)
        )
        self.assertEqual(len(proof.steps), 0)

        proof.verify_and_add(
            parse_formula(PROOF_P_TO_P[0])
        )
        proof.verify_and_add(
            parse_formula(PROOF_P_TO_P[1])
        )

        result = proof.verify_and_add(conclusion)

        self.assertIsNotNone(result)
        self.assertEqual(result.number, 3)
        self.assertIsNotNone(result.mp)

    def test_builtin_axiom_can_be_used_as_mp_premise(self):
        proof = Proof()


        a = "p -> (q -> p)"


        implication = parse_formula(
            f"({a}) -> (z -> ({a}))"
        )
        conclusion = parse_formula(
            f"z -> ({a})"
        )

        self.assertIsNotNone(
            proof.verify_and_add(implication)
        )

        step = proof.verify_and_add(conclusion)

        self.assertIsNotNone(step)
        self.assertIsNotNone(step.mp)
        self.assertEqual(
            step.mp.antecedent_source,
            "аксиома №1",
        )

    def test_find_step_returns_existing_step_or_none(self):
        proof = make_proof(PROOF_P_TO_P[:1])

        self.assertIs(
            proof.find_step(
                parse_formula(PROOF_P_TO_P[0])
            ),
            proof.steps[0],
        )

        self.assertIsNone(
            proof.find_step(parse_formula("a"))
        )


class StorageTests(unittest.TestCase):

    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)

        self.path = (
            Path(temporary_directory.name)
            / "data"
            / "session.json"
        )
        self.path.parent.mkdir()

    def write_data(self, data):
        self.path.write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8",
        )

    def test_missing_file_returns_empty_proof(self):
        proof = load_session(self.path)

        self.assertEqual(proof.steps, [])

    def test_empty_proof_round_trip(self):
        save_session(Proof(), self.path)
        restored = load_session(self.path)

        self.assertEqual(restored.steps, [])

    def test_save_creates_parent_directories(self):
        nested_path = (
            self.path.parent
            / "first"
            / "second"
            / "session.json"
        )

        save_session(Proof(), nested_path)

        self.assertTrue(nested_path.is_file())

    def test_full_proof_round_trip(self):
        original = make_proof()

        save_session(original, self.path)
        restored = load_session(self.path)

        self.assertEqual(
            restored.steps,
            original.steps,
        )

    def test_can_continue_after_restart(self):
        original = make_proof(PROOF_P_TO_P[:3])
        save_session(original, self.path)

        restored = load_session(self.path)

        for text in PROOF_P_TO_P[3:]:
            step = restored.verify_and_add(
                parse_formula(text)
            )
            self.assertIsNotNone(step)

        self.assertEqual(len(restored.steps), 5)
        self.assertEqual(
            restored.steps[-1].formula,
            parse_formula("p -> p"),
        )

    def test_saved_json_contains_formulas_and_variant(self):
        proof = make_proof()
        save_session(proof, self.path)

        data = json.loads(
            self.path.read_text(encoding="utf-8")
        )

        self.assertEqual(
            data["format"],
            "logic-verifier-v1",
        )
        self.assertEqual(data["variant"], 4)
        self.assertEqual(
            data["formulas"],
            [str(step.formula) for step in proof.steps],
        )

    def test_invalid_json_is_rejected_without_overwriting(self):
        original_text = "{ broken JSON"

        self.path.write_text(
            original_text,
            encoding="utf-8",
        )

        with self.assertRaises(StorageError):
            load_session(self.path)

        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            original_text,
        )

    def test_invalid_encoding_is_rejected(self):
        self.path.write_bytes(b"\xff\xfe")

        with self.assertRaises(StorageError):
            load_session(self.path)

    def test_invalid_session_structure_is_rejected(self):
        examples = (
            [],
            {},
            {
                "format": "unknown",
                "variant": 4,
                "formulas": [],
            },
            {
                "format": "logic-verifier-v1",
                "variant": 1,
                "formulas": [],
            },
            {
                "format": "logic-verifier-v1",
                "variant": 4,
                "formulas": "p",
            },
            {
                "format": "logic-verifier-v1",
                "variant": 4,
                "formulas": [123],
            },
        )

        for data in examples:
            with self.subTest(data=data):
                self.write_data(data)

                with self.assertRaises(StorageError):
                    load_session(self.path)

    def test_invalid_saved_formula_is_rejected(self):
        self.write_data({
            "format": "logic-verifier-v1",
            "variant": 4,
            "formulas": ["p ->"],
        })

        with self.assertRaises(StorageError):
            load_session(self.path)

    def test_unjustified_saved_formula_is_rejected(self):
        self.write_data({
            "format": "logic-verifier-v1",
            "variant": 4,
            "formulas": ["a -> b"],
        })

        with self.assertRaises(StorageError):
            load_session(self.path)

    def test_duplicate_saved_formula_is_rejected(self):
        self.write_data({
            "format": "logic-verifier-v1",
            "variant": 4,
            "formulas": [
                PROOF_P_TO_P[0],
                PROOF_P_TO_P[0],
            ],
        })

        with self.assertRaises(StorageError):
            load_session(self.path)

    def test_saved_steps_must_be_in_proof_order(self):
        self.write_data({
            "format": "logic-verifier-v1",
            "variant": 4,
            "formulas": [
                PROOF_P_TO_P[2],
                PROOF_P_TO_P[0],
                PROOF_P_TO_P[1],
            ],
        })

        with self.assertRaises(StorageError):
            load_session(self.path)

    def test_failed_file_replacement_preserves_old_session(self):
        save_session(Proof(), self.path)
        original_text = self.path.read_text(encoding="utf-8")

        with patch.object(
            Path,
            "replace",
            side_effect=OSError("нет доступа"),
        ):
            with self.assertRaises(StorageError):
                save_session(make_proof(), self.path)

        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            original_text,
        )

    def test_read_error_becomes_storage_error(self):
        with patch.object(
            Path,
            "read_text",
            side_effect=OSError("нет доступа"),
        ):
            with self.assertRaises(StorageError):
                load_session(self.path)

    def test_backup_preserves_file_contents(self):
        save_session(make_proof(), self.path)
        original_text = self.path.read_text(encoding="utf-8")

        backup_path = backup_session(self.path)

        self.assertIsNotNone(backup_path)
        self.assertNotEqual(backup_path, self.path)
        self.assertEqual(
            backup_path.read_text(encoding="utf-8"),
            original_text,
        )
        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            original_text,
        )

    def test_backup_of_missing_file_returns_none(self):
        self.assertIsNone(
            backup_session(self.path)
        )

    def test_backup_error_becomes_storage_error(self):
        with patch(
            "engine.storage.copy2",
            side_effect=OSError("нет доступа"),
        ):
            with self.assertRaises(StorageError):
                backup_session(self.path)


class ConsoleTests(unittest.TestCase):

    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)

        self.path = (
            Path(temporary_directory.name)
            / "data"
            / "session.json"
        )

    def run_console(self, inputs):
        output = io.StringIO()

        with patch.object(app, "SESSION_PATH", self.path):
            with patch("builtins.input", side_effect=inputs):
                with redirect_stdout(output):
                    app.main()

        return output.getvalue()

    def test_help_axioms_and_empty_history(self):
        output = self.run_console([
            "help",
            "axioms",
            "list",
            "exit",
        ])

        self.assertIn("команды:", output)
        self.assertIn("11. p | !p", output)
        self.assertIn(
            "шагов пока нет",
            output,
        )

    def test_errors_do_not_stop_console(self):
        output = self.run_console([
            "unknown",
            "p ->",
            "a -> b",
            PROOF_P_TO_P[0],
            "exit",
        ])

        self.assertIn("неизвестная команда", output)
        self.assertIn("ошибка:", output)
        self.assertIn(
            "не обосновано:",
            output,
        )
        self.assertIn("1. (p -> ((p -> p) -> p))", output)

        restored = load_session(self.path)
        self.assertEqual(len(restored.steps), 1)

    def test_full_proof_output_and_persistence(self):
        output = self.run_console([
            *PROOF_P_TO_P,
            "list",
            "exit",
        ])

        self.assertIn(
            "аксиома №1",
            output,
        )
        self.assertIn("mp:", output)
        self.assertNotIn("сохранено", output)

        restored = load_session(self.path)
        self.assertEqual(len(restored.steps), 5)

    def test_duplicate_input_is_not_saved_twice(self):
        output = self.run_console([
            PROOF_P_TO_P[0],
            PROOF_P_TO_P[0],
            "exit",
        ])

        self.assertIn(
            "уже есть: шаг №1",
            output,
        )
        self.assertEqual(
            len(load_session(self.path).steps),
            1,
        )

    def test_auto_save_happens_before_exit(self):


        answers = iter([PROOF_P_TO_P[0]])

        def check_saved_file(_prompt):
            try:
                return next(answers)
            except StopIteration:
                pass

            self.assertTrue(self.path.is_file())
            self.assertEqual(
                len(load_session(self.path).steps),
                1,
            )
            raise EOFError

        with patch.object(app, "SESSION_PATH", self.path):
            with patch(
                "builtins.input",
                side_effect=check_saved_file,
            ):
                with redirect_stdout(io.StringIO()):
                    with patch(
                        "main.save_with_message",
                        wraps=app.save_with_message,
                    ) as mocked_save:
                        app.main()


        self.assertEqual(mocked_save.call_count, 2)
        self.assertEqual(
            len(load_session(self.path).steps),
            1,
        )

    def test_console_can_continue_saved_proof(self):
        save_session(
            make_proof(PROOF_P_TO_P[:3]),
            self.path,
        )

        output = self.run_console([
            *PROOF_P_TO_P[3:],
            "exit",
        ])

        self.assertIn(
            "загружено шагов: 3",
            output,
        )
        self.assertEqual(
            len(load_session(self.path).steps),
            5,
        )

    def test_new_session_creates_backup(self):
        save_session(make_proof(), self.path)

        self.run_console([
            "new",
            "list",
            "exit",
        ])

        self.assertEqual(
            load_session(self.path).steps,
            [],
        )

        backups = list(
            self.path.parent.glob("session.backup-*.json")
        )

        self.assertEqual(len(backups), 1)
        self.assertEqual(
            len(load_session(backups[0]).steps),
            5,
        )

    def test_failed_new_session_preserves_proof(self):
        save_session(make_proof(), self.path)

        with patch.object(
            app,
            "backup_session",
            side_effect=StorageError("нет доступа"),
        ):
            output = self.run_console(["new", "exit"])

        self.assertIn("ошибка новой сессии:", output)
        self.assertEqual(len(load_session(self.path).steps), 5)
        self.assertEqual(
            list(self.path.parent.glob("session.backup-*.json")),
            [],
        )

    def test_corrupted_session_is_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        original_text = "{ broken JSON"

        self.path.write_text(
            original_text,
            encoding="utf-8",
        )

        output = self.run_console([
            PROOF_P_TO_P[0],
            "save",
            "exit",
        ])

        self.assertIn("ошибка загрузки:", output)
        self.assertIn(
            "файл не изменён",
            output,
        )
        self.assertEqual(
            self.path.read_text(encoding="utf-8"),
            original_text,
        )

    def test_save_can_be_retried_after_failure(self):
        calls = 0

        def sometimes_failing_save(proof, path):
            nonlocal calls
            calls += 1

            if calls == 1:
                raise StorageError("временная ошибка")

            save_session(proof, path)

        with patch.object(
            app,
            "save_session",
            side_effect=sometimes_failing_save,
        ):
            output = self.run_console([
                PROOF_P_TO_P[0],
                "save",
                "exit",
            ])

        self.assertIn("ошибка сохранения:", output)
        self.assertIn(
            "сохранено",
            output,
        )
        self.assertEqual(
            len(load_session(self.path).steps),
            1,
        )

    def test_keyboard_interrupt_finishes_program(self):
        output = self.run_console([
            KeyboardInterrupt(),
        ])

        self.assertIn("выход", output)


if __name__ == "__main__":
    unittest.main()
