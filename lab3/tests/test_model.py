import copy
import csv
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lab3.experiments import BASE, run_experiments
from lab3.main import run_menu
from lab3.model import (
    calculate, load_config, load_incidents, logical_operation, membership,
    process, ranking, validate_config, validate_incidents,
)
from lab3.output import batch_text


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(BASE / "config.json")
        self.incidents = load_incidents(BASE / "data/incidents.json")

    def test_membership_formulas(self):
        for x in (-100, 0, 3, 5, 30, 50, 100):
            with self.subTest(x=x):
                sigmoid = membership(x, {"type": "sigmoid", "a": -0.12, "c": 25})
                self.assertAlmostEqual(sigmoid, 1 / (1 + math.exp(0.12 * (x - 25))))
                gaussian = membership(x, {"type": "gaussian", "c": 50, "sigma": 18})
                self.assertAlmostEqual(gaussian, math.exp(-(x - 50) ** 2 / (2 * 18 ** 2)))
                bell = membership(x, {"type": "bell", "a": 2, "b": 2, "c": 5})
                self.assertAlmostEqual(bell, 1 / (1 + abs((x - 5) / 2) ** 4))

    def test_extreme_valid_parameters(self):
        specs = [
            {"type": "sigmoid", "a": 1e300, "c": -1e300},
            {"type": "sigmoid", "a": -1e300, "c": -1e300},
            {"type": "gaussian", "sigma": 1e-300, "c": -1e300},
            {"type": "bell", "a": 1e-300, "b": 1e300, "c": -1e300},
        ]
        for spec in specs:
            with self.subTest(spec=spec):
                value = membership(100, spec)
                self.assertTrue(math.isfinite(value))
                self.assertTrue(0 <= value <= 1)

    def test_invalid_membership_parameters(self):
        specs = [
            None, {}, {"type": []}, {"type": "triangle"},
            {"type": "sigmoid", "a": 0, "c": 0},
            {"type": "sigmoid", "a": True, "c": 0},
            {"type": "sigmoid", "a": 1, "c": math.nan},
            {"type": "gaussian", "c": 0, "sigma": 0},
            {"type": "gaussian", "c": 0, "sigma": -1},
            {"type": "gaussian", "c": 0, "sigma": math.inf},
            {"type": "bell", "a": -1, "b": 2, "c": 0},
            {"type": "bell", "a": 1, "b": 0, "c": 0},
        ]
        for spec in specs:
            with self.subTest(spec=spec):
                with self.assertRaises(ValueError):
                    membership(1, spec)

    def test_logical_operations(self):
        self.assertAlmostEqual(logical_operation(0.3, 0.7, "and", "minmax"), 0.3)
        self.assertAlmostEqual(logical_operation(0.3, 0.7, "or", "minmax"), 0.7)
        self.assertAlmostEqual(logical_operation(0.3, 0.7, "and", "probabilistic"), 0.21)
        self.assertAlmostEqual(logical_operation(0.3, 0.7, "or", "probabilistic"), 0.79)

    def test_independent_inference_oracle(self):
        impact = [1 / (1 + math.exp(0.12 * 5)), math.exp(-400 / 648),
                  1 / (1 + math.exp(0.12 * 45))]
        urgency = [1 / (1 + math.exp(4.8)), 0.5, 0.5]
        z = [0, 25, 30, 50, 57, 82, 100]
        for operations in ("minmax", "probabilistic"):
            with self.subTest(operations=operations):
                config = copy.deepcopy(self.config)
                config["operations"] = operations
                if operations == "minmax":
                    conjunction = min
                    disjunction = max
                else:
                    conjunction = lambda a, b: a * b
                    disjunction = lambda a, b: a + b - a * b
                weights = [
                    conjunction(impact[0], urgency[0]),
                    conjunction(impact[0], urgency[1]),
                    conjunction(impact[1], urgency[0]),
                    conjunction(impact[1], urgency[1]),
                    disjunction(conjunction(impact[0], urgency[2]), conjunction(impact[2], urgency[0])),
                    disjunction(conjunction(impact[1], urgency[2]), conjunction(impact[2], urgency[1])),
                    conjunction(impact[2], urgency[2]),
                ]
                result = calculate({"id": "ORACLE", "impact": 30, "urgency": 7}, config)
                for rule, expected in zip(result["rules"], weights):
                    self.assertAlmostEqual(rule["alpha"], expected)
                expected_wa = sum(w * value for w, value in zip(weights, z)) / sum(weights)
                expected_rms = math.sqrt(sum(w * value ** 2 for w, value in zip(weights, z)) / sum(weights))
                self.assertAlmostEqual(result["wa"], expected_wa)
                self.assertAlmostEqual(result["rms"], expected_rms)
                self.assertEqual(len(result["rules"][4]["steps"]), 3)
                self.assertEqual(len(result["rules"][5]["steps"]), 3)

    def test_grid_bounds_and_contribution_identities(self):
        for operations in ("minmax", "probabilistic"):
            self.config["operations"] = operations
            for impact in range(0, 101, 10):
                for urgency in range(11):
                    result = calculate({"id": "GRID", "impact": impact, "urgency": urgency}, self.config)
                    self.assertTrue(0 <= result["wa"] <= result["rms"] + 1e-12 <= 100 + 1e-12)
                    self.assertAlmostEqual(sum(r["wa_contribution"] for r in result["rules"]), result["wa"])
                    self.assertAlmostEqual(sum(r["rms_square_contribution"] for r in result["rules"]), result["rms"] ** 2)

    def test_external_consequents_and_equal_priorities(self):
        for value in (0, 42, 100):
            with self.subTest(value=value):
                self.config["consequents"] = {f"R{i}": value for i in range(1, 8)}
                results = process(self.incidents, self.config)
                for result in results:
                    self.assertAlmostEqual(result["wa"], value)
                    self.assertAlmostEqual(result["rms"], value)
        tied = [{"incident": {"id": "B"}, "wa": 5, "rms": 5},
                {"incident": {"id": "A"}, "wa": 5, "rms": 5}]
        self.assertEqual([r["incident"]["id"] for r in ranking(tied, "wa")], ["B", "A"])

    def test_ranking_before_display_rounding(self):
        results = [{"incident": {"id": "LOW"}, "wa": 5.00001},
                   {"incident": {"id": "HIGH"}, "wa": 5.00002}]
        self.assertEqual(ranking(results, "wa")[0]["incident"]["id"], "HIGH")

    def test_zero_activation_is_error(self):
        for functions in self.config["membership"].values():
            for term in functions:
                functions[term] = {"type": "gaussian", "c": 1e6, "sigma": 1}
        with self.assertRaisesRegex(ValueError, "ни одно правило"):
            calculate(self.incidents[0], self.config)

    def test_input_validation(self):
        good = {"id": "TEST", "impact": 30, "urgency": 7}
        datasets = [None, {}, {"incidents": None}, {"incidents": []}, {"incidents": [None]}]
        for key in good:
            missing = dict(good)
            del missing[key]
            datasets.append({"incidents": [missing]})
        for key, bad_values in {
            "id": [None, 123, True, " "],
            "impact": ["30", True, None, -1, 101, math.nan, math.inf, 10 ** 400],
            "urgency": ["7", False, -1, 11, math.nan, -math.inf],
        }.items():
            for value in bad_values:
                datasets.append({"incidents": [dict(good, **{key: value})]})
        datasets.extend([
            {"incidents": [good, dict(good)]},
            {"incidents": [dict(good, n_total=0, n_affected=0)]},
            {"incidents": [dict(good, n_total=100, n_affected=31)]},
            {"incidents": [dict(good, n_total=100, n_affected=True)]},
            {"incidents": [dict(good, n_total=100)]},
        ])
        for data in datasets:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    validate_incidents(data)

    def test_config_validation(self):
        configs = [None, {}, dict(self.config, operations=[]), dict(self.config, operations="bad")]
        for value in (-1, 101, True, "57", math.nan):
            config = copy.deepcopy(self.config)
            config["consequents"]["R5"] = value
            configs.append(config)
        config = copy.deepcopy(self.config)
        del config["membership"]["impact"]["high"]
        configs.append(config)
        for config in configs:
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    validate_config(config)

    def test_matched_half_height_width(self):
        bell = load_config(BASE / "configs/bell.json")["membership"]["impact"]["medium"]
        gaussian = self.config["membership"]["impact"]["medium"]
        self.assertAlmostEqual(bell["c"], gaussian["c"])
        for sign in (-1, 1):
            x = 50 + sign * 18 * math.sqrt(2 * math.log(2))
            self.assertAlmostEqual(membership(x, bell), 0.5)
            self.assertAlmostEqual(membership(x, gaussian), 0.5)

    def test_json_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "bad.json"
            for text in ('{"incidents":', '{"incidents":[{"id":"X","impact":NaN,"urgency":7}]}'):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_incidents(path)
            with self.assertRaises(ValueError):
                load_incidents(Path(temporary) / "missing.json")

    def test_experiments_files_and_unrounded_csv(self):
        original = copy.deepcopy(self.incidents)
        with tempfile.TemporaryDirectory() as temporary:
            runs = run_experiments(self.incidents, temporary)
            self.assertEqual(set(runs), {"baseline", "probabilistic", "bell", "sensitivity"})
            self.assertEqual(len(list(Path(temporary).iterdir())), 9)
            for key, run in runs.items():
                saved = json.loads((Path(temporary) / f"{key}.json").read_text(encoding="utf-8"))
                self.assertEqual(len(saved["results"]), 10)
                self.assertEqual(saved["results"][0]["wa"], run["results"][0]["wa"])
                text = (Path(temporary) / f"{key}.txt").read_text(encoding="utf-8")
                self.assertEqual(text.count("Инцидент:"), 10)
                self.assertIn("t3 = OR", text)
                self.assertIn("Сумма alpha*z^2", text)
                self.assertIn("Очередь по RMS", text)
            with (Path(temporary) / "comparison.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 10)
            self.assertEqual(float(rows[0]["baseline_wa"]), runs["baseline"]["results"][0]["wa"])
        self.assertEqual(self.incidents, original)

    def test_menu_recovers_after_bad_data(self):
        answers = ["4", "data/invalid.json", "5", "data/invalid.json", "3", "nan", "5",
                   "2", "INC-005", "0"]
        output = io.StringIO()
        with patch("builtins.input", side_effect=answers), redirect_stdout(output):
            run_menu()
        text = output.getvalue()
        self.assertEqual(text.count("Ошибка:"), 3)
        self.assertIn("Priority (WA) = 65.880", text)

    def test_cli_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            completed = subprocess.run([sys.executable, str(BASE / "main.py")], input="2\nINC-005\n0\n",
                                       capture_output=True, text=True, cwd=temporary)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Priority (RMS) = 69.019", completed.stdout)
        self.assertNotIn("Traceback", completed.stderr)


if __name__ == "__main__":
    unittest.main()
