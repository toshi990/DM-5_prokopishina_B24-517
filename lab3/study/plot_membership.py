import math
import subprocess
import sys
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Circle, Drawing, Line, String
from reportlab.lib import colors

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE.parent))

from lab3.build_report import register_fonts
from lab3.model import load_config, membership


OUTPUT = Path(__file__).resolve().parent / "plots"
BLUE = colors.HexColor("#225F99")
ORANGE = colors.HexColor("#A85320")
PURPLE = colors.HexColor("#754499")
GREY = colors.HexColor("#9AA1A8")


def label(drawing, x, y, text, size=17, anchor="start", color=colors.black):
    drawing.add(String(x, y, text, fontName="Report", fontSize=size,
                       textAnchor=anchor, fillColor=color))


def chart(title, subtitle, xmax, xlabel, series):
    drawing = Drawing(1000, 500)
    label(drawing, 500, 469, title, 25, "middle")
    label(drawing, 500, 441, subtitle, 18, "middle")
    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 85, 95, 825, 300
    plot.data = [[(xmax * i / 500, membership(xmax * i / 500, spec)) for i in range(501)]
                 for name, spec, color in series]
    plot.joinedLines = True
    plot.xValueAxis.valueMin, plot.xValueAxis.valueMax = 0, xmax
    plot.xValueAxis.valueSteps = [xmax * i / 10 for i in range(11)]
    plot.yValueAxis.valueMin, plot.yValueAxis.valueMax = 0, 1
    plot.yValueAxis.valueSteps = [0, 0.25, 0.5, 0.75, 1]
    for axis in (plot.xValueAxis, plot.yValueAxis):
        axis.labels.fontName = "Report"
        axis.labels.fontSize = 17
    for value in (0.25, 0.5, 0.75, 1):
        drawing.add(Line(85, 95 + 300 * value, 910, 95 + 300 * value,
                         strokeColor=colors.HexColor("#DFE3E7"), strokeWidth=0.7))
    for index, (name, spec, color) in enumerate(series):
        plot.lines[index].strokeColor = color
        plot.lines[index].strokeWidth = 3
        if len(series) > 1 and index == 1:
            plot.lines[index].strokeDashArray = [8, 4]
    drawing.add(plot)
    label(drawing, 26, 405, "μ(x)", 20)
    label(drawing, 500, 53, xlabel, 20, "middle")
    if len(series) > 1:
        for index, (name, spec, color) in enumerate(series):
            x = 150 + 420 * index
            drawing.add(Line(x, 20, x + 35, 20, strokeColor=color, strokeWidth=3,
                             strokeDashArray=None if index == 0 else [8, 4]))
            label(drawing, x + 45, 14, name, 17)
    return drawing


def point(drawing, xmax, x, y, text, dx, dy, color=BLUE, anchor="start", guides=True):
    px, py = 85 + 825 * x / xmax, 95 + 300 * y
    if guides:
        drawing.add(Line(px, 95, px, py, strokeColor=GREY, strokeWidth=1, strokeDashArray=[3, 4]))
    drawing.add(Circle(px, py, 5.5, fillColor=color, strokeColor=colors.white, strokeWidth=1))
    for index, line in enumerate(text.split("\n")):
        label(drawing, px + dx, py + dy - index * 22, line, 18, anchor)


def save(drawing, name):
    path = OUTPUT / name
    renderPDF.drawToFile(drawing, str(path.with_suffix(".pdf")))
    subprocess.run(["pdftoppm", "-singlefile", "-scale-to", "2000", "-png",
                    str(path.with_suffix(".pdf")), str(path)], check=True)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    register_fonts()
    config = load_config(BASE / "config.json")["membership"]
    high, low = config["urgency"]["high"], config["urgency"]["low"]
    drawing = chart("Сигмоида: крайние термы Low и High", "Срочность Urgency: реальные параметры ЛР", 10,
                    "x — срочность, от 0 до 10", [("High: a=1.2, c=7", high, BLUE), ("Low: a=-1.2, c=3", low, ORANGE)])
    point(drawing, 10, 3, 0.5, "Low: c=3\nμ(3)=0.500", -35, -45, ORANGE, "end")
    point(drawing, 10, 7, 0.5, "High: c=7\nμ(7)=0.500", 25, -40)
    point(drawing, 10, 8, membership(8, high), "x=8\nHigh: μ(8)=0.769", -15, 44, BLUE, "end")
    label(drawing, 110, 290, "Low убывает", 18)
    label(drawing, 890, 285, "High возрастает", 18, "end")
    save(drawing, "sigmoid")

    gaussian = config["impact"]["medium"]
    drawing = chart("Gaussian: средний масштаб Impact.Medium", "Центр c=50; ширина σ=18", 100,
                    "x — масштаб воздействия Impact, %", [("Medium", gaussian, BLUE)])
    point(drawing, 100, 50, 1, "Центр: (50; 1)", 25, 0)
    point(drawing, 100, 32, math.exp(-0.5), "c−σ = 32\nμ(32)=0.607", -35, 70, BLUE, "end")
    point(drawing, 100, 68, math.exp(-0.5), "c+σ = 68\nμ(68)=0.607", 35, 55)
    point(drawing, 100, 35, membership(35, gaussian), "x=35 → μ(35)=0.707", 30, -90, PURPLE)
    label(drawing, 500, 16, "Слева и справа от центра принадлежность уменьшается", 18, "middle")
    save(drawing, "gaussian")

    bell = config["urgency"]["medium"]
    drawing = chart("Generalized Bell: средняя срочность Urgency.Medium", "Центр c=5; полуширина a=2; крутизна b=2", 10,
                    "x — срочность, от 0 до 10", [("Medium", bell, BLUE)])
    point(drawing, 10, 5, 1, "Центр: (5; 1)", 25, 0)
    point(drawing, 10, 3, 0.5, "c−a = 3\nμ(3)=0.500", -20, 48, BLUE, "end")
    point(drawing, 10, 7, 0.5, "c+a = 7\nμ(7)=0.500", 20, 48)
    point(drawing, 10, 8, membership(8, bell), "x=8 → μ(8)=0.165", 20, -39, PURPLE, "end")
    drawing.add(Line(332.5, 200, 662.5, 200, strokeColor=GREY, strokeWidth=1.5))
    label(drawing, 497.5, 213, "Ширина на высоте 0.5: 2a=4", 17, "middle")
    label(drawing, 500, 16, "Параметр b меняет форму склонов, но не точки половинной высоты", 18, "middle")
    save(drawing, "bell")


if __name__ == "__main__":
    main()
