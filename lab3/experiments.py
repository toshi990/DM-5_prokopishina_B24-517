import csv
import json
from pathlib import Path

if __package__:
    from .model import load_config, load_incidents, process, ranking
    from .output import batch_text
else:
    from model import load_config, load_incidents, process, ranking
    from output import batch_text


BASE = Path(__file__).resolve().parent
SCENARIOS = (
    ("baseline", "config.json"),
    ("probabilistic", "configs/probabilistic.json"),
    ("bell", "configs/bell.json"),
    ("sensitivity", "configs/sensitivity.json"),
)


def run_experiments(incidents=None, directory=None):
    if incidents is None:
        incidents = load_incidents(BASE / "data/incidents.json")
    directory = Path(directory) if directory is not None else BASE / "results"
    runs = {}
    for key, filename in SCENARIOS:
        config = load_config(BASE / filename)
        runs[key] = {"config": config, "results": process(incidents, config)}
    directory.mkdir(parents=True, exist_ok=True)
    for key, run in runs.items():
        (directory / f"{key}.txt").write_text(
            batch_text(run["results"], run["config"]), encoding="utf-8")
        (directory / f"{key}.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (directory / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        columns = ["id", "impact", "urgency"]
        for key, _ in SCENARIOS:
            columns.extend([f"{key}_wa", f"{key}_rms"])
        writer.writerow(columns)
        for index, incident in enumerate(incidents):
            row = [incident["id"], incident["impact"], incident["urgency"]]
            for key, _ in SCENARIOS:
                result = runs[key]["results"][index]
                row.extend([result["wa"], result["rms"]])
            writer.writerow(row)
    return runs


def comparison_text(runs):
    lines = ["Три эксперимента: операции, форма функции, параметры функций.",
             "Для всех четырёх конфигураций используется один набор инцидентов."]
    for key, _ in SCENARIOS:
        run = runs[key]
        lines.append(f"\n{run['config']['name']}")
        for method in ("wa", "rms"):
            order = ", ".join(result["incident"]["id"] for result in ranking(run["results"], method))
            lines.append(f"{method.upper()}: {order}")
    return "\n".join(lines)


if __name__ == "__main__":
    try:
        print(comparison_text(run_experiments()))
        print(f"\nПолный вывод и сравнение: {BASE / 'results'}")
    except (ValueError, OSError) as error:
        print(f"Ошибка: {error}")
        raise SystemExit(1)
