import math
import re
import shutil
import subprocess
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics import renderPDF
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)

if __package__:
    from .experiments import BASE, SCENARIOS, run_experiments
    from .model import membership, ranking
else:
    from experiments import BASE, SCENARIOS, run_experiments
    from model import membership, ranking


FIGURES = BASE / "results/figures"
PALETTE = ("#265D8C", "#A8562B", "#357451", "#704A84")


def register_fonts():
    options = [
        (Path("/System/Library/Fonts/Supplemental"), "Times New Roman.ttf", "Times New Roman Bold.ttf", "Andale Mono.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSansMono.ttf"),
        (Path("C:/Windows/Fonts"), "times.ttf", "timesbd.ttf", "cour.ttf"),
    ]
    for folder, regular, bold, mono in options:
        if all((folder / filename).exists() for filename in (regular, bold, mono)):
            for name, filename in (("Report", regular), ("ReportBold", bold), ("ReportMono", mono)):
                pdfmetrics.registerFont(TTFont(name, str(folder / filename)))
            pdfmetrics.registerFontFamily("Report", normal="Report", bold="ReportBold", italic="Report", boldItalic="ReportBold")
            return
    raise ValueError("Для PDF нужен шрифт Times New Roman или DejaVu с поддержкой кириллицы")


def plot_functions(filename, title, xmax, series):
    drawing = Drawing(510, 285)
    drawing.add(String(255, 267, title, fontName="ReportBold", fontSize=12, textAnchor="middle"))
    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 45, 58, 440, 188
    plot.data = []
    for label, spec, color, dashed in series:
        plot.data.append([(xmax * i / 300, membership(xmax * i / 300, spec)) for i in range(301)])
    plot.joinedLines = True
    plot.xValueAxis.valueMin, plot.xValueAxis.valueMax = 0, xmax
    plot.xValueAxis.valueSteps = [xmax * i / 5 for i in range(6)]
    plot.yValueAxis.valueMin, plot.yValueAxis.valueMax = 0, 1
    plot.yValueAxis.valueSteps = [0, 0.25, 0.5, 0.75, 1]
    for axis in (plot.xValueAxis, plot.yValueAxis):
        axis.labels.fontName = "Report"
        axis.labels.fontSize = 9
        axis.strokeColor = colors.HexColor("#555555")
    for index, (label, spec, color, dashed) in enumerate(series):
        plot.lines[index].strokeColor = colors.HexColor(color)
        plot.lines[index].strokeWidth = 1.7
        if dashed:
            plot.lines[index].strokeDashArray = [5, 3]
    drawing.add(plot)
    drawing.add(String(265, 35, "Impact, %" if xmax == 100 else "Urgency", fontName="Report", fontSize=10, textAnchor="middle"))
    drawing.add(String(5, 250, "m(x)", fontName="Report", fontSize=10))
    columns = 2 if len(series) == 4 else len(series)
    for index, (label, spec, color, dashed) in enumerate(series):
        x = 45 + (index % columns) * (450 / columns)
        y = 19 - (index // columns) * 13
        stroke = Line(x, y, x + 19, y, strokeColor=colors.HexColor(color), strokeWidth=1.7)
        if dashed:
            stroke.strokeDashArray = [5, 3]
        drawing.add(stroke)
        drawing.add(String(x + 24, y - 3, label, fontName="Report", fontSize=8.5))
    pdf = FIGURES / f"{filename}.pdf"
    renderPDF.drawToFile(drawing, str(pdf))
    renderer = shutil.which("pdftoppm")
    if renderer is None:
        raise ValueError("Для графиков нужен pdftoppm из Poppler")
    subprocess.run([renderer, "-singlefile", "-scale-to", "1600", "-png", str(pdf), str(FIGURES / filename)], check=True)


def make_figures(runs):
    FIGURES.mkdir(parents=True, exist_ok=True)
    base = runs["baseline"]["config"]["membership"]
    changed = runs["sensitivity"]["config"]["membership"]
    for variable, xmax in (("impact", 100), ("urgency", 10)):
        series = [(term.title(), base[variable][term], PALETTE[i], False)
                  for i, term in enumerate(("low", "medium", "high"))]
        plot_functions(f"baseline_{variable}", f"Базовые функции {variable.title()}", xmax, series)
    plot_functions("bell_comparison", "Impact.Medium: сравнение типов функций", 100, [
        ("Gaussian", base["impact"]["medium"], PALETTE[0], False),
        ("Generalized Bell", runs["bell"]["config"]["membership"]["impact"]["medium"], PALETTE[1], True),
    ])
    plot_functions("sensitivity_impact", "Impact: изменение параметров", 100, [
        ("Low: до", base["impact"]["low"], PALETTE[0], False),
        ("Low: после", changed["impact"]["low"], PALETTE[0], True),
        ("Medium: до", base["impact"]["medium"], PALETTE[1], False),
        ("Medium: после", changed["impact"]["medium"], PALETTE[1], True),
    ])
    plot_functions("sensitivity_urgency", "Urgency.High: изменение параметра c", 10, [
        ("До: c=7", base["urgency"]["high"], PALETTE[0], False),
        ("После: c=7.4", changed["urgency"]["high"], PALETTE[1], True),
    ])


def md_table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def comparison_table(runs, key):
    rows = []
    for old, new in zip(runs["baseline"]["results"], runs[key]["results"]):
        rows.append([old["incident"]["id"], f"{old['wa']:.3f}", f"{new['wa']:.3f}",
                     f"{new['wa'] - old['wa']:+.3f}", f"{old['rms']:.3f}", f"{new['rms']:.3f}",
                     f"{new['rms'] - old['rms']:+.3f}"])
    return md_table(["ID", "WA до", "WA после", "Δ WA", "RMS до", "RMS после", "Δ RMS"], rows)


def change_statistics(runs, key):
    lines = []
    for method in ("wa", "rms"):
        old = runs["baseline"]["results"]
        new = runs[key]["results"]
        deltas = [abs(b[method] - a[method]) for a, b in zip(old, new)]
        index = deltas.index(max(deltas))
        lines.append(f"Для {method.upper()} среднее абсолютное изменение равно {sum(deltas) / len(deltas):.3f}, "
                     f"максимальное - {max(deltas):.3f} ({old[index]['incident']['id']}).")
    return " ".join(lines)


def order_text(results, method):
    return " → ".join(item["incident"]["id"].replace("INC-", "") for item in ranking(results, method))


def make_markdown(runs):
    base = runs["baseline"]["results"]
    incidents = [result["incident"] for result in base]
    parts = [
        "# Лабораторная работа №3\n\nНечёткая оценка приоритетов IT-инцидентов методом Сугено.\n\n"
        "Выполнила: Прокопишина Александра, группа Б24-517.\n\nДата: 28.11.2026.",
        "## 1. Цель работы\n\nРазработать систему Сугено нулевого порядка, которая определяет приоритет "
        "инцидента по масштабу воздействия и срочности. Сравнить способы объединения условий, "
        "форму функций принадлежности и чувствительность результата к параметрам модели.",
        "## 2. Исходные данные\n\nРассматривается условная организация. Все количества пользователей и оценки срочности "
        "заданы для учебного примера, а не получены из реального мониторинга. Для каждого сервиса берётся собственное "
        "количество активных пользователей. Impact = N_affected / N_total * 100%; Urgency задаётся независимо от Impact "
        "с учётом последствий, сроков и обходного решения.",
    ]
    rows = [[item["id"], item["description"], item["n_total"], item["n_affected"],
             f"{item['impact']:.3f}", f"{item['urgency']:.3f}"] for item in incidents]
    parts.append(md_table(["ID", "Описание", "N_total", "N_affected", "Impact, %", "Urgency"], rows))
    parts.append("### Обоснование входных значений\n\n" + "\n\n".join(f"- **{item['id']}.** {item['reason']}" for item in incidents))
    parts.extend([
        "Большой охват не означает высокую срочность: INC-001 затрагивает 80% пользователей, но мешает только "
        "отображению портала. INC-007 затрагивает 25%, но останавливает отгрузку. Поэтому оценки срочности равны 1 и 9 соответственно.",
        "## 3. Нечёткая модель\n\nВходы: Impact в [0; 100] и Urgency в [0; 10]. Для каждого входа используются термы "
        "Low, Medium и High. Выход Priority находится в [0; 100]; большее значение означает более высокий приоритет.",
        "### Функции принадлежности\n\n"
        "Сигмоидальная: m(x) = 1 / (1 + exp(-a*(x-c))).\n\n"
        "Гауссова: m(x) = exp(-(x-c)^2 / (2*sigma^2)).\n\n"
        "Generalized Bell: m(x) = 1 / (1 + abs((x-c)/a)^(2*b)).\n\n"
        "Для сигмоиды a не равно 0; для гауссовой функции sigma > 0; для Bell a > 0 и b > 0. "
        "Аргумент, параметры и результат проверяются на конечность. Степень принадлежности должна находиться в [0; 1].",
        md_table(["Переменная и терм", "Тип", "Базовые параметры"], [
            ["Impact.Low", "Sigmoid", "a=-0.12; c=25"],
            ["Impact.Medium", "Gaussian", "c=50; sigma=18"],
            ["Impact.High", "Sigmoid", "a=0.12; c=75"],
            ["Urgency.Low", "Sigmoid", "a=-1.2; c=3"],
            ["Urgency.Medium", "Bell", "a=2; b=2; c=5"],
            ["Urgency.High", "Sigmoid", "a=1.2; c=7"],
        ]),
        "![Базовые функции принадлежности Impact](results/figures/baseline_impact.png)",
        "![Базовые функции принадлежности Urgency](results/figures/baseline_urgency.png)",
        "### Правила и итоговый расчёт",
        md_table(["Правило", "Условие", "z"], [
            ["R1", "Impact.Low И Urgency.Low", "0.000"],
            ["R2", "Impact.Low И Urgency.Medium", "25.000"],
            ["R3", "Impact.Medium И Urgency.Low", "30.000"],
            ["R4", "Impact.Medium И Urgency.Medium", "50.000"],
            ["R5", "(Impact.Low И Urgency.High) ИЛИ (Impact.High И Urgency.Low)", "57.000"],
            ["R6", "(Impact.Medium И Urgency.High) ИЛИ (Impact.High И Urgency.Medium)", "82.000"],
            ["R7", "Impact.High И Urgency.High", "100.000"],
        ]),
        "Пара minmax: И(a,b) = min(a,b), ИЛИ(a,b) = max(a,b). Пара probabilistic: И(a,b) = a*b, "
        "ИЛИ(a,b) = a+b-a*b. В R5 и R6 сначала вычисляются две конъюнкции, затем их результаты объединяются дизъюнкцией. "
        "Каждое составное правило получает одну степень активации и одно заключение; его ветви не считаются отдельными правилами.",
        "Пусть A = sum(alpha_i), B = sum(alpha_i*z_i), C = sum(alpha_i*z_i^2). Тогда Priority(WA) = B/A, "
        "Priority(RMS) = sqrt(C/A). Вклад правила в WA равен alpha_i*z_i/A, а вклад в квадрат RMS - alpha_i*z_i^2/A. "
        "Для RMS складываются именно вклады в квадрат результата, после чего извлекается один корень. "
        "Поскольку z_i неотрицательны, RMS не меньше WA, но порядок инцидентов по этим двум методам может различаться.",
        "## 4. Реализация и проверка\n\nПрограмма написана на Python без сторонних библиотек для вычислений. "
        "Настройки функций, выбор операций и заключения R1-R7 читаются из JSON. Входной файл содержит список инцидентов "
        "с обязательными полями id, impact и urgency. В учебном наборе также сохранены описание, количества пользователей и обоснование.",
        "Расчёт последовательно выполняет фаззификацию, находит активации элементарных условий, вычисляет дерево И/ИЛИ, "
        "связывает активации с заключениями и получает WA и RMS. В памяти сохраняются все шесть степеней принадлежности, "
        "промежуточные части условий, веса, произведения, нормированные вклады и суммы. Подробный вывод показывает эти значения "
        "для каждого инцидента. Таблицы очереди строятся отдельно для WA и RMS.",
        "Отсутствующие поля, строки вместо чисел, логические значения, NaN, бесконечности, значения вне диапазонов, "
        "повторные ID и неверные параметры функций отклоняются с сообщением. При наличии количеств пользователей проверяется "
        "согласованность с Impact. Если сумма активаций равна нулю, приоритет не вычисляется. Ошибка при загрузке через меню "
        "сохраняет ранее загруженные данные и позволяет продолжить работу.",
        "В вычислениях используются float без промежуточного округления. Округление до трёх знаков применяется только при выводе; "
        "JSON и CSV хранят полную точность float. Возможный машинный выход итогового среднего чуть выше 100 ограничивается верхней "
        "границей диапазона. Сортировка выполняется до округления; при равных вычисленных значениях сохраняется порядок входного файла. "
        "Маленькая положительная активация может отображаться как 0.000, оставаясь активной.",
        "Автоматическая проверка содержит 16 тестов: независимый пересчёт правил и обоих средних, формулы функций, "
        "обе пары операций, границы на сетке из 242 комбинаций, тождества вкладов, настройку заключений, ошибки ввода, "
        "нулевую активацию, сортировку, файлы экспериментов и запуск из другой рабочей директории. "
        "Команда: `python3 -m unittest discover -s lab3/tests -v`.",
        "## 5. Эксперимент 1. Влияние операций\n\nДля одного набора из десяти инцидентов сравниваются базовая пара "
        "минимум/максимум и произведение/вероятностная сумма. Функции принадлежности и заключения правил одинаковы. "
        "В таблице «до» означает minmax, «после» - probabilistic. Δ рассчитана по неокруглённым значениям.",
        comparison_table(runs, "probabilistic"),
        change_statistics(runs, "probabilistic"),
    ])
    old = base[4]
    new = runs["probabilistic"]["results"][4]
    parts.append("### Изменение активаций на примере INC-005")
    parts.append(md_table(["Правило", "alpha minmax", "alpha probabilistic"], [
        [a["id"], f"{a['alpha']:.3f}", f"{b['alpha']:.3f}"] for a, b in zip(old["rules"], new["rules"])]))
    parts.extend([
        "Произведение не превосходит минимума и сильнее ослабляет условие, когда хотя бы один аргумент мал. "
        "Вероятностная сумма не меньше максимума при одинаковых аргументах, но в составных правилах её аргументы "
        "тоже меняются из-за новой t-нормы. Поэтому итоговый приоритет может как увеличиваться, так и уменьшаться.",
        f"Для INC-005 вес R6 меняется с {old['rules'][5]['alpha']:.3f} на {new['rules'][5]['alpha']:.3f}, "
        f"а его нормированная доля alpha/A - с {old['rules'][5]['alpha']/old['alpha_sum']:.3f} "
        f"на {new['rules'][5]['alpha']/new['alpha_sum']:.3f}. Вес R2 с низким заключением также уменьшается. "
        f"В результате WA повышается с {old['wa']:.3f} до {new['wa']:.3f}, хотя абсолютный вес R6 стал меньше.",
        "В очереди WA INC-004 перемещается с 5-го на 7-е место, INC-007 - с 6-го на 5-е, INC-008 - с 7-го на 6-е; "
        "INC-001 и INC-003 меняются местами. Для RMS перестановка затрагивает INC-004, INC-007 и INC-008. "
        "После смены операций порядок WA и RMS различается для INC-001 и INC-003. Это показывает, что выбор способа "
        "получения числового приоритета также влияет на очередь.",
        "## 6. Эксперимент 2. Влияние формы функции\n\nТолько Impact.Medium заменена с Gaussian на Generalized Bell. "
        "Операции остаются minmax, остальные функции и заключения не изменяются. Для Gaussian c=50 и sigma=18. "
        "Для Bell c=50, b=2, a=18*sqrt(2*ln(2)) = 21.193. У обеих функций значение 0.5 достигается в точках "
        "50 ± 21.193, поэтому центры и полная ширина на половине высоты совпадают: 42.387. В JSON хранится неокруглённое a.",
        "![Gaussian и Generalized Bell с одинаковой шириной на половине высоты](results/figures/bell_comparison.png)",
        comparison_table(runs, "bell"),
        change_statistics(runs, "bell"),
        f"У INC-005 (Impact=35) принадлежность Impact.Medium повышается с {base[4]['degrees']['impact']['medium']:.3f} "
        f"до {runs['bell']['results'][4]['degrees']['impact']['medium']:.3f}. Вес R6 увеличивается "
        f"с {base[4]['rules'][5]['alpha']:.3f} до {runs['bell']['results'][4]['rules'][5]['alpha']:.3f}. "
        "Функции совпадают в центре и на уровне 0.5, но отличаются на склонах и в хвостах. "
        "Через R3, R4 и R6 это меняет распределение весов, причём действие min может ограничить эффект изменения одной функции.",
        "Порядок всех десяти инцидентов в этом эксперименте сохраняется для обоих методов. Значит, на выбранном наборе "
        "решения устойчивы к этой замене формы, хотя числовые приоритеты изменяются. Такой результат не гарантирует "
        "сохранения очереди для других входных данных.",
        "## 7. Эксперимент 3. Чувствительность к параметрам\n\nИзменены параметры трёх разных функций. "
        "Типы функций, пара minmax, заключения правил и исходные инциденты сохранены.",
        md_table(["Функция", "Параметр", "До", "После"], [
            ["Impact.Low", "c", "25.000", "28.000"],
            ["Impact.Medium", "sigma", "18.000", "20.000"],
            ["Urgency.High", "c", "7.000", "7.400"],
        ]),
        "Сдвиг Impact.Low составляет 3 процентных пункта, расширение sigma - около 11.1%, "
        "сдвиг Urgency.High - 0.4 балла. Все параметры остаются допустимыми. "
        "На графиках сплошная линия показывает исходную функцию, пунктир - изменённую.",
        "![Impact до и после изменения параметров](results/figures/sensitivity_impact.png)",
        "![Urgency.High до и после изменения параметров](results/figures/sensitivity_urgency.png)",
        comparison_table(runs, "sensitivity"),
        change_statistics(runs, "sensitivity"),
        "Рост c у убывающей Impact.Low повышает принадлежность к Low. Увеличение sigma расширяет Medium. "
        "Рост c у возрастающей Urgency.High уменьшает принадлежность к High при неизменном входе. "
        "Эти изменения действуют одновременно и перераспределяют веса нескольких правил.",
        "В обоих методах INC-007 поднимается с 6-го на 5-е место, а INC-004 опускается с 5-го на 6-е. "
        "Первые четыре и остальные места сохраняются. До изменения WA этих двух инцидентов различался всего на 0.286, "
        "поэтому умеренной настройки оказалось достаточно для перестановки. На этом наборе нет массового изменения очереди, "
        "но близкие оценки чувствительны. В реальном процессе такой сдвиг может поменять порядок обработки CRM и ERP, "
        "поэтому параметры следует проверять на типичных инцидентах до применения.",
        "## 8. Общие результаты",
    ])
    parts.append(md_table(["Конфигурация", "Очередь WA", "Очередь RMS"], [
        [key, order_text(run["results"], "wa"), order_text(run["results"], "rms")]
        for key, run in runs.items()]))
    parts.extend([
        "В таблице очередей показаны последние три цифры ID. INC-010 остаётся первым, INC-009 - вторым во всех "
        "конфигурациях. Выбор операций дал наибольшее среднее изменение числового приоритета и больше перестановок. "
        "Замена формы при согласованной ширине не изменила очередь. Одновременная настройка трёх функций поменяла "
        "местами два близких инцидента. Нечёткая модель устраняет жёсткое деление по порогам, но её решения всё равно зависят от настроек.",
        "Модель из задания не содержит обязательного нижнего приоритета для высокой срочности. Поэтому массовая "
        "недоступность кадрового портала INC-006 получает в базовой модели больший балл, чем локальная остановка ERP INC-007. "
        "Это следствие заданных функций и правил: большой Impact активирует R6. Такой учебный результат нельзя считать "
        "универсальной политикой реальной организации; при её настройке потребуется согласовать заключения и правила с бизнесом.",
        "### Воспроизводимость\n\nИсходные данные: `data/incidents.json`. Базовые настройки: `config.json`; "
        "изменённые настройки: `configs/probabilistic.json`, `configs/bell.json`, `configs/sensitivity.json`. "
        "Запуск экспериментов из корня проекта: `python3 lab3/main.py --experiments`. Полные результаты находятся "
        "в `results/baseline.txt`, `results/probabilistic.txt`, `results/bell.txt`, `results/sensitivity.txt`, "
        "а таблица с полной точностью - в `results/comparison.csv`. Все пути в этом разделе указаны относительно lab3.",
        "`build_report.py` создаёт этот Markdown, пять графиков и PDF. Для его повторного запуска нужны reportlab, "
        "Poppler и шрифт с кириллицей. Для запуска самой лабораторной эти зависимости не нужны.",
        "## 9. Вывод\n\nРеализована обработка набора инцидентов методом Сугено с подробным объяснением правил "
        "и двумя способами получения приоритета. Три эксперимента показали влияние операций и параметров на числовые "
        "оценки и порядок обработки. Результаты поддерживают необходимость проверять конфигурацию на примерах, "
        "особенно когда приоритеты нескольких инцидентов близки.",
        "## Приложение А. Полный вывод программы\n\nБазовый прогон используется во всех трёх экспериментах "
        "и приведён один раз. Далее даны все изменённые прогоны: эксперимент 1 - probabilistic, эксперимент 2 - bell, "
        "эксперимент 3 - sensitivity. Таким образом, для каждого сравнения доступны оба полных вывода без повторения "
        "одинакового базового расчёта. В каждом прогоне обработаны все десять инцидентов и выведены обе очереди.",
    ])
    for key, _ in SCENARIOS:
        text = (BASE / f"results/{key}.txt").read_text(encoding="utf-8")
        parts.append(f"### Полный прогон: {key}\n\n```text\n{text.rstrip()}\n```")
    return "\n\n".join(parts) + "\n"


def inline(text):
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r'<font name="ReportMono" size="8">\1</font>', text)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)


def render_markdown(markdown, path):
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BodyRu", fontName="Report", fontSize=10.5, leading=14, spaceAfter=7))
    styles.add(ParagraphStyle(name="TitleRu", fontName="ReportBold", fontSize=18, leading=23, alignment=TA_CENTER, spaceAfter=13))
    styles.add(ParagraphStyle(name="H2Ru", fontName="ReportBold", fontSize=14, leading=18, spaceBefore=13, spaceAfter=9, keepWithNext=True))
    styles.add(ParagraphStyle(name="H3Ru", fontName="ReportBold", fontSize=11.5, leading=15, spaceBefore=10, spaceAfter=7, keepWithNext=True))
    styles.add(ParagraphStyle(name="CellRu", fontName="Report", fontSize=8, leading=10))
    styles.add(ParagraphStyle(name="CodeRu", fontName="ReportMono", fontSize=7.8, leading=9.9, spaceAfter=8))
    story = []
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if line.startswith("```"):
            block = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                block.extend(textwrap.wrap(lines[index], width=110, replace_whitespace=False,
                                           drop_whitespace=False, subsequent_indent="  ") or [""])
                index += 1
            story.append(Preformatted("\n".join(block), styles["CodeRu"]))
            index += 1
            continue
        if line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                values = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", value) for value in values):
                    rows.append(values)
                index += 1
            if "Описание" in rows[0]:
                widths = [48, 191, 52, 58, 57, 49]
            elif "Условие" in rows[0]:
                widths = [51, 358, 46]
            elif "Очередь WA" in rows[0]:
                widths = [77, 189, 189]
            elif len(rows[0]) == 7:
                widths = [53, 67, 67, 67, 67, 67, 67]
            else:
                widths = [455 / len(rows[0])] * len(rows[0])
            data = [[Paragraph(inline(cell), styles["CellRu"]) for cell in row] for row in rows]
            table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAEFF3")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#A7ADB2")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.extend([table, Spacer(1, 9)])
            continue
        image_match = re.fullmatch(r"!\[([^]]*)\]\(([^)]+)\)", line)
        if image_match:
            story.append(Image(str(BASE / image_match[2]), width=480, height=480 * 285 / 510))
            story.append(Spacer(1, 7))
            index += 1
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            text = line[level:].strip()
            if text.startswith("Приложение") or (text.startswith("Полный прогон") and not text.endswith("baseline")):
                story.append(PageBreak())
            style = "TitleRu" if level == 1 else "H2Ru" if level == 2 else "H3Ru"
            story.append(Paragraph(inline(text), styles[style]))
            if text.startswith("Полный прогон"):
                story.append(Spacer(1, 1))
            index += 1
            continue
        paragraph = [line]
        index += 1
        while index < len(lines) and lines[index].strip() and not lines[index].startswith(("#", "|", "```", "![", "- ")):
            paragraph.append(lines[index])
            index += 1
        text = " ".join(paragraph)
        if text.startswith("- "):
            text = "• " + text[2:]
        story.append(Paragraph(inline(text), styles["BodyRu"]))

    def page_footer(canvas, doc):
        canvas.setFont("Report", 8)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(42, 24, "ЛР3 · Прокопишина Александра · Б24-517")
        canvas.drawRightString(A4[0] - 42, 24, str(doc.page))

    document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=42, rightMargin=42,
                                 topMargin=38, bottomMargin=40, title="Лабораторная работа №3. Метод Сугено",
                                 author="Прокопишина Александра, Б24-517")
    document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)


def main():
    register_fonts()
    runs = run_experiments()
    make_figures(runs)
    markdown = make_markdown(runs)
    (BASE / "report.md").write_text(markdown, encoding="utf-8")
    pdf = BASE / "output/pdf/report.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True)
    render_markdown(markdown, pdf)
    print(f"Markdown: {BASE / 'report.md'}")
    print(f"PDF: {pdf}")


if __name__ == "__main__":
    main()
