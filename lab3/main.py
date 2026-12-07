import sys
from pathlib import Path

if __package__:
    from .experiments import comparison_text, run_experiments
    from .model import calculate, load_config, load_incidents, process
    from .output import batch_text, detail_text
else:
    from experiments import comparison_text, run_experiments
    from model import calculate, load_config, load_incidents, process
    from output import batch_text, detail_text


BASE = Path(__file__).resolve().parent
MENU = """ЛР3. Приоритет инцидентов, метод Сугено
1 - обработать все инциденты и сохранить полный расчёт
2 - показать расчёт одного инцидента по ID
3 - рассчитать свои Impact и Urgency
4 - загрузить конфигурацию JSON
5 - загрузить инциденты JSON
6 - провести три эксперимента на загруженном наборе
0 - выход"""


def input_path(prompt, default):
    text = input(prompt).strip()
    if not text:
        return default
    path = Path(text).expanduser()
    return path if path.is_absolute() else BASE / path


def run_menu():
    config = load_config(BASE / "config.json")
    incidents = load_incidents(BASE / "data/incidents.json")
    while True:
        print(MENU)
        try:
            command = input("\nПункт: ").strip()
            if command == "0":
                return
            if command == "1":
                text = batch_text(process(incidents, config), config)
                directory = BASE / "results"
                directory.mkdir(exist_ok=True)
                path = directory / "run.txt"
                path.write_text(text, encoding="utf-8")
                print(text)
                print(f"Полный расчёт: {path}")
            elif command == "2":
                identifier = input("ID: ").strip()
                incident = next((item for item in incidents if item["id"] == identifier), None)
                if incident is None:
                    raise ValueError("Инцидент с таким ID не найден")
                print(detail_text(calculate(incident, config)))
            elif command == "3":
                impact = float(input("Impact [0..100]: ").replace(",", "."))
                urgency = float(input("Urgency [0..10]: ").replace(",", "."))
                print(detail_text(calculate({"id": "CUSTOM", "impact": impact, "urgency": urgency}, config)))
            elif command == "4":
                print("config.json; configs/probabilistic.json; configs/bell.json; configs/sensitivity.json")
                path = input_path("Путь [config.json]: ", BASE / "config.json")
                config = load_config(path)
                print(f"Загружена конфигурация: {path.name}")
            elif command == "5":
                path = input_path("Путь [data/incidents.json]: ", BASE / "data/incidents.json")
                incidents = load_incidents(path)
                print(f"Загружено инцидентов: {len(incidents)}")
            elif command == "6":
                print(comparison_text(run_experiments(incidents)))
                print(f"Полный вывод и сравнение: {BASE / 'results'}")
            else:
                print("Введите номер от 0 до 6")
        except (ValueError, OSError) as error:
            print(f"Ошибка: {error}")
        except (EOFError, KeyboardInterrupt):
            print()
            return


def main():
    try:
        if len(sys.argv) == 1:
            run_menu()
        elif sys.argv[1:] == ["--experiments"]:
            print(comparison_text(run_experiments()))
            print(f"Полный вывод и сравнение: {BASE / 'results'}")
        else:
            print("Запуск: python3 lab3/main.py [--experiments]")
            return 1
    except (ValueError, OSError) as error:
        print(f"Ошибка: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
