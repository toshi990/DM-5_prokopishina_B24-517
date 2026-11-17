import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lab1.engine.ast import BinaryOperation, Negation, Variable
from lab1.engine.errors import FormulaError
from lab2.engine.inspection import collect_variables, format_tree, inspect_formula
from lab2.main import main


class InspectionTests(unittest.TestCase):
    def test_uses_lab1_tree_classes(self):
        info = inspect_formula("p -> !q")
        self.assertEqual(
            info.formula,
            BinaryOperation("->", Variable("p"), Negation(Variable("q"))),
        )
        self.assertEqual(info.tokens, ("p", "->", "!", "q"))

    def test_variables_are_unique_and_sorted(self):
        info = inspect_formula("(r & p) -> (p | !q)")
        self.assertEqual(info.variables, ("p", "q", "r"))
        self.assertEqual(collect_variables(info.formula), {"p", "q", "r"})

    def test_tree_preserves_sides_and_negation(self):
        self.assertEqual(
            format_tree(inspect_formula("p -> !q").formula),
            "импликация (->)\n"
            "  слева: переменная p\n"
            "  справа: отрицание (!)\n"
            "    аргумент: переменная q",
        )

    def test_priority_and_right_associativity(self):
        self.assertEqual(str(inspect_formula("p | q & !r").formula), "(p | (q & !(r)))")
        self.assertEqual(str(inspect_formula("p -> q -> r").formula), "(p -> (q -> r))")

    def test_unicode_operators(self):
        info = inspect_formula("¬(p ∧ q) ⊃ (r ∨ p)")
        self.assertEqual(info.formula, inspect_formula("!(p & q) -> (r | p)").formula)
        self.assertEqual(info.variables, ("p", "q", "r"))

    def test_invalid_formula_keeps_original_error(self):
        with self.assertRaisesRegex(FormulaError, "позиции 5"):
            inspect_formula("p ->")
        with self.assertRaisesRegex(FormulaError, "не должна быть пустой"):
            inspect_formula("   ")


class ConsoleTests(unittest.TestCase):
    def test_one_formula_mode(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(["--formula", "p -> p"])
        self.assertEqual(result, 0)
        self.assertIn("Формула: (p -> p)", output.getvalue())
        self.assertIn("Переменные (1): p", output.getvalue())

    def test_invalid_formula_returns_nonzero(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(["--formula", "p @ q"])
        self.assertEqual(result, 2)
        self.assertIn("Ошибка:", output.getvalue())
        self.assertIn("позиции 3", output.getvalue())

    def test_demo_includes_valid_and_invalid_examples(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = main(["--demo"])
        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue().count("Пример "), 8)
        self.assertEqual(output.getvalue().count("Ошибка:"), 2)

    def test_interactive_session_continues_after_error(self):
        output = io.StringIO()
        with patch("builtins.input", side_effect=["p ->", "p -> p", "exit"]):
            with redirect_stdout(output):
                self.assertEqual(main([]), 0)
        text = output.getvalue()
        self.assertIn("Ошибка:", text)
        self.assertIn("Формула: (p -> p)", text)

    def test_exit_on_eof(self):
        with patch("builtins.input", side_effect=EOFError):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([]), 0)

    def test_direct_launch_from_another_directory(self):
        script = Path(__file__).resolve().parents[1] / "main.py"
        result = subprocess.run(
            [sys.executable, "-B", str(script), "--formula", "p -> p"],
            cwd=script.parent,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Формула: (p -> p)", result.stdout)


if __name__ == "__main__":
    unittest.main()
