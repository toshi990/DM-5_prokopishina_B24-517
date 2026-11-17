import csv
import io
import tempfile
import unittest
from pathlib import Path

from lab2.engine.semantics import TRUE
from lab2.report import save_results
from lab2.variant import run_variant


class VariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = run_variant()

    def test_all_five_formulas_have_expected_properties(self):
        expected = {
            "F1": ((True, True, False, False), (False, True, False, False), (True, True, False, False)),
            "F2": ((True, True, False, False), (False, True, False, False), (False, True, False, False)),
            "F3": ((False, True, False, False),) * 3,
            "F4": ((True, True, False, False), (False, True, False, False), (False, True, False, False)),
            "F5": ((False, False, True, True), (False, False, True, False), (False, False, True, False)),
        }
        self.assertEqual(set(self.results.formulas), set(expected))
        for name, analyses in self.results.formulas.items():
            with self.subTest(formula=name):
                self.assertEqual(tuple(a.properties for a in analyses), expected[name])

    def test_all_four_relations_have_expected_results(self):
        expected = {"R1": (True, True, True), "R2": (True, True, False),
                    "R3": (True, False, False), "R4": (False, False, False)}
        model_counts = {"R1": (5, 9, 11), "R2": (20, 63, 143), "R3": (5, 11, 11), "R4": (9, 17, 29)}
        self.assertEqual(set(self.results.relations), set(expected))
        for name, analyses in self.results.relations.items():
            with self.subTest(relation=name):
                self.assertEqual(tuple(a.holds for a in analyses), expected[name])
                self.assertEqual(tuple(a.model_count for a in analyses), model_counts[name])
                self.assertTrue(all(a.premises_satisfiable for a in analyses))

    def test_counterexamples_have_true_premises(self):
        for name, analyses in self.results.relations.items():
            for a in analyses:
                with self.subTest(relation=name, logic=a.system.key):
                    row = a.counterexample
                    if not a.holds:
                        self.assertTrue(all(value == TRUE for value in row.premise_values))
                        self.assertNotEqual(row.conclusion_value, TRUE)

    def test_export_contains_report_and_complete_tables(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            paths = save_results(self.results, directory)
            self.assertEqual(len(paths), 30)
            self.assertTrue(all(path.is_file() for path in paths))
            report = (directory / "report.md").read_text(encoding="utf-8")
            self.assertIn("## Заключение", report)
            self.assertIn("R4", report)
            for name, analyses in self.results.formulas.items():
                for a in analyses:
                    text = (directory / f"{name}_{a.system.key}.csv").read_text(encoding="utf-8")
                    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
                    self.assertEqual(len(rows), len(a.rows) + 1)
                    self.assertEqual(len(rows[0]), len(a.variables) + 1)
            for name, analyses in self.results.relations.items():
                for a in analyses:
                    text = (directory / f"{name}_{a.system.key}.csv").read_text(encoding="utf-8")
                    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
                    self.assertEqual(len(rows), len(a.rows))
                    self.assertEqual(sum(row["Контрпример"] == "да" for row in rows), a.counterexample_count)
            summary = list(csv.DictReader(io.StringIO((directory / "formulas.csv").read_text(encoding="utf-8")), delimiter=";"))
            self.assertEqual(len(summary), 15)


if __name__ == "__main__":
    unittest.main()
