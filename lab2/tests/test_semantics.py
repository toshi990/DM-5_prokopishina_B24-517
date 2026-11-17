import io
import unittest
import tempfile
from contextlib import redirect_stdout
from fractions import Fraction
from itertools import product
from pathlib import Path
from unittest.mock import patch

from lab1.engine.parser import parse_formula
from lab2.engine.analysis import analyze_consequence, analyze_formula, compare_formula
from lab2.engine.evaluator import evaluate
from lab2.engine.semantics import CLASSICAL, FALSE, K3, L3, SYSTEMS, TRUE, UNKNOWN, parse_assignments, parse_value
from lab2.main import main
from lab2.output import consequence_text


class OperationTests(unittest.TestCase):
    def test_every_operation_against_truth_tables(self):
        domain = (FALSE, UNKNOWN, TRUE)
        expected = {
            "&": ((0, 0, 0), (0, UNKNOWN, UNKNOWN), (0, UNKNOWN, 1)),
            "|": ((0, UNKNOWN, 1), (UNKNOWN, UNKNOWN, 1), (1, 1, 1)),
            "k3": ((1, 1, 1), (UNKNOWN, UNKNOWN, 1), (0, UNKNOWN, 1)),
            "l3": ((1, 1, 1), (UNKNOWN, 1, 1), (0, UNKNOWN, 1)),
        }
        for system in SYSTEMS:
            for left, right in product(system.values, repeat=2):
                i, j = domain.index(left), domain.index(right)
                for operator in ("&", "|", "->"):
                    key = ("l3" if system == L3 else "k3") if operator == "->" else operator
                    with self.subTest(logic=system.key, operator=operator, left=left, right=right):
                        self.assertEqual(evaluate(parse_formula(f"p {operator} q"), {"p": left, "q": right}, system),
                                         expected[key][i][j])
            for value in system.values:
                with self.subTest(logic=system.key, negation=value):
                    self.assertEqual(evaluate(parse_formula("!p"), {"p": value}, system),
                                     (TRUE, UNKNOWN, FALSE)[domain.index(value)])

    def test_nested_formula(self):
        formula = parse_formula("!(p & q) | (r -> p)")
        for system in (K3, L3):
            self.assertEqual(evaluate(formula, {"p": FALSE, "q": TRUE, "r": UNKNOWN}, system), TRUE)

    def test_input_values_are_exact(self):
        for text in ("1/2", "0.5", "0,5", "½"):
            self.assertEqual(parse_value(text), Fraction(1, 2))
        self.assertEqual(parse_assignments(["p=1/2", "q=0"]), {"p": UNKNOWN, "q": FALSE})
        for text in ("0.2", "NaN", "inf", "2", "1/0", ""):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_value(text)

    def test_assignments_reject_errors(self):
        formula = parse_formula("p -> q")
        cases = ({"p": TRUE}, {"p": TRUE, "q": FALSE, "r": TRUE},
                 {"p": UNKNOWN, "q": TRUE}, {"p": True, "q": FALSE}, {"p": 0.5, "q": 1})
        for assignment in cases:
            with self.subTest(assignment=assignment):
                with self.assertRaises(ValueError):
                    evaluate(formula, assignment, CLASSICAL)
        for items in (["p=0", "p=1"], ["pp=1"], ["p"], ["p=1=0"]):
            with self.subTest(items=items):
                with self.assertRaises(ValueError):
                    parse_assignments(items)


class AnalysisTests(unittest.TestCase):
    def test_number_and_uniqueness_of_interpretations(self):
        for system in SYSTEMS:
            result = analyze_formula(parse_formula("p & (q | p)"), system)
            self.assertEqual(len(result.rows), len(system.values) ** 2)
            self.assertEqual(result.variables, ("p", "q"))
            self.assertEqual(len({tuple(row.assignment.values()) for row in result.rows}), len(result.rows))

    def test_unsatisfiable_does_not_mean_identically_false(self):
        for system in SYSTEMS:
            result = analyze_formula(parse_formula("p & !p"), system)
            self.assertTrue(result.unsatisfiable)
            self.assertFalse(result.valid)
            self.assertEqual(result.identically_false, system == CLASSICAL)
            self.assertIsNone(result.model)
            self.assertIsNotNone(result.counterexample)

    def test_valid_formula_and_witness(self):
        result = analyze_formula(parse_formula("p -> p"), L3)
        self.assertTrue(result.valid)
        self.assertTrue(result.satisfiable)
        self.assertIsNone(result.counterexample)
        self.assertEqual(result.model.value, TRUE)

    def test_comparison_respects_domains(self):
        result = compare_formula(parse_formula("p -> p"), SYSTEMS)
        self.assertEqual([row.values for row in result.rows], [(TRUE, TRUE, TRUE), (None, UNKNOWN, TRUE), (TRUE, TRUE, TRUE)])
        self.assertEqual([(pair.common_count, pair.difference_count) for pair in result.pairs], [(2, 0), (2, 0), (3, 1)])
        self.assertFalse(result.same_properties)
        self.assertEqual(result.pairs[-1].counterexample.assignment, {"p": UNKNOWN})

    def test_equal_properties_can_have_different_values(self):
        result = compare_formula(parse_formula("p -> q"), (K3, L3))
        self.assertTrue(result.same_properties)
        self.assertEqual(result.pairs[0].difference_count, 1)

    def test_excessive_table_is_rejected_before_generation(self):
        formula = parse_formula(" & ".join("abcdefghijkl"))
        with self.assertRaisesRegex(ValueError, "предел полного перебора"):
            analyze_formula(formula, K3)


class ConsequenceTests(unittest.TestCase):
    def test_modus_ponens_in_every_logic(self):
        premises = tuple(parse_formula(text) for text in ("p", "p -> q"))
        for system in SYSTEMS:
            result = analyze_consequence(premises, parse_formula("q"), system)
            self.assertTrue(result.holds)
            self.assertEqual(result.model_count, 1)

    def test_variables_of_premises_and_conclusion_are_all_used(self):
        result = analyze_consequence((parse_formula("p"),), parse_formula("q"), K3)
        self.assertEqual(result.variables, ("p", "q"))
        self.assertEqual(len(result.rows), 9)
        self.assertEqual(result.counterexample_count, 2)
        self.assertEqual(result.counterexample.assignment, {"p": TRUE, "q": FALSE})

    def test_half_is_counterexample_to_conclusion(self):
        result = analyze_consequence((parse_formula("p -> q"),), parse_formula("!p | q"), L3)
        self.assertFalse(result.holds)
        self.assertEqual(result.counterexample.assignment, {"p": UNKNOWN, "q": UNKNOWN})
        self.assertEqual(result.counterexample.premise_values, (TRUE,))
        self.assertEqual(result.counterexample.conclusion_value, UNKNOWN)

    def test_incompatible_premises_are_reported(self):
        for system in SYSTEMS:
            result = analyze_consequence((parse_formula("p"), parse_formula("!p")), parse_formula("q"), system)
            self.assertTrue(result.holds)
            self.assertFalse(result.premises_satisfiable)
            self.assertEqual(result.model_count, 0)
            self.assertIn("Посылки несовместны", consequence_text(result))

    def test_empty_premises_mean_validity(self):
        for system in SYSTEMS:
            result = analyze_consequence((), parse_formula("p -> p"), system)
            self.assertEqual(result.holds, system != K3)
            self.assertEqual(result.model_count, len(system.values))

    def test_entailment_is_not_replaced_by_material_implication(self):
        result = analyze_consequence((parse_formula("p"),), parse_formula("p"), K3)
        self.assertTrue(result.holds)
        self.assertFalse(analyze_formula(parse_formula("p -> p"), K3).valid)


class SemanticConsoleTests(unittest.TestCase):
    def run_command(self, args):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(args)
        return code, output.getvalue()

    def test_evaluate_k3_and_l3(self):
        for logic, expected in (("k3", "K3: 1/2"), ("l3", "L3: 1")):
            code, output = self.run_command(["--eval", "p -> q", "--logic", logic, "--values", "p=1/2", "q=1/2"])
            self.assertEqual(code, 0)
            self.assertIn(expected, output)

    def test_compare_assignment_marks_classical_as_unavailable(self):
        code, output = self.run_command(["--compare", "p -> p", "--values", "p=1/2"])
        self.assertEqual(code, 0)
        self.assertIn("вне множества", output)
        self.assertIn("K3: 1/2", output)
        self.assertIn("L3: 1", output)

    def test_missing_assignment_is_a_clear_error(self):
        code, output = self.run_command(["--eval", "p -> q", "--values", "p=0"])
        self.assertEqual(code, 2)
        self.assertIn("Не заданы значения: q", output)

    def test_invalid_classical_value_is_an_error(self):
        code, output = self.run_command(["--eval", "p", "--logic", "classical", "--values", "p=1/2"])
        self.assertEqual(code, 2)
        self.assertIn("вне множества", output)

    def test_tables_and_following_from_cli(self):
        code, output = self.run_command(["--table", "p & !p", "--logic", "k3"])
        self.assertEqual(code, 0)
        self.assertIn("Невыполнима: да", output)
        self.assertIn("Тождественно ложна: нет", output)
        code, output = self.run_command(["--entails", "q", "--premise", "p", "--logic", "all"])
        self.assertEqual(code, 0)
        self.assertEqual(output.count("Следование выполняется: нет"), 3)

    def test_menu_covers_all_workflows_and_saving(self):
        with tempfile.TemporaryDirectory() as temp:
            answers = [
                "1", "p -> !q",
                "2", "p -> q", "4", "1/2", "1/2",
                "3", "p & !p", "2",
                "4", "p -> p",
                "5", "4", "2", "p", "p -> q", "q",
                "6", "7", temp, "8", "0",
            ]
            output = io.StringIO()
            with patch("builtins.input", side_effect=answers):
                with redirect_stdout(output):
                    self.assertEqual(main([]), 0)
            text = output.getvalue()
            self.assertIn("Дерево:", text)
            self.assertIn("K3: 1/2", text)
            self.assertIn("L3: 1", text)
            self.assertIn("Невыполнима: да", text)
            self.assertIn("K3 / L3", text)
            self.assertIn("Следование выполняется: да", text)
            self.assertIn("Сохранено файлов: 30", text)
            self.assertTrue((Path(temp) / "report.md").is_file())

    def test_menu_recovers_after_invalid_values(self):
        output = io.StringIO()
        with patch("builtins.input", side_effect=["2", "p", "2", "0.2", "1", "p", "0"]):
            with redirect_stdout(output):
                self.assertEqual(main([]), 0)
        self.assertIn("Недопустимое значение", output.getvalue())
        self.assertIn("Формула: p", output.getvalue())


if __name__ == "__main__":
    unittest.main()
