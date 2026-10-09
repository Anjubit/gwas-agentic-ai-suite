"""Deterministic, dependency-free SVG plots for GWAS summary-statistics reports.

Every function is a pure transformation of the values it is given into an SVG string (fixed number
formatting, no timestamps, no randomness), so identical inputs give byte-identical plots. Plot code
draws; it does not filter, impute or correct data. Callers record which artifact and which filtering
rule produced the values. All text is XML-escaped.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from html import escape

WIDTH, HEIGHT = 760, 340
MARGIN = {"left": 64, "right": 18, "top": 34, "bottom": 50}
STYLE = (
    "<style>"
    ".bg{fill:#ffffff}.axis{stroke:#5b6475;stroke-width:1}.grid{stroke:#e3e6ec;stroke-width:1}"
    ".lbl{font:12px -apple-system,Helvetica,Arial,sans-serif;fill:#1d2433}"
    ".ttl{font:600 14px -apple-system,Helvetica,Arial,sans-serif;fill:#1f4e79}"
    ".tick{font:11px -apple-system,Helvetica,Arial,sans-serif;fill:#5b6475}"
    ".c0{fill:#1f4e79}.c1{fill:#7a9cc6}.bar{fill:#1f4e79}.bar2{fill:#b7791f}"
    ".thr{stroke:#8a1c1c;stroke-width:1;stroke-dasharray:4 3}.thr2{stroke:#b7791f;stroke-width:1;stroke-dasharray:2 3}"
    ".diag{stroke:#8a1c1c;stroke-width:1}"
    "</style>"
)


def _f(value: float) -> str:
    return f"{value:.2f}"


def _x(text: object) -> str:
    return escape(str(text), quote=True)


def _frame(title: str, xlabel: str, ylabel: str, body: str, *, desc: str) -> str:
    plot_h = HEIGHT - MARGIN["top"] - MARGIN["bottom"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" role="img" '
        f'aria-label="{_x(title)}">{STYLE}<title>{_x(title)}</title><desc>{_x(desc)}</desc>'
        f'<rect class="bg" x="0" y="0" width="{WIDTH}" height="{HEIGHT}"/>'
        f'<text class="ttl" x="{MARGIN["left"]}" y="20">{_x(title)}</text>'
        f'<text class="lbl" x="{(MARGIN["left"] + WIDTH - MARGIN["right"]) / 2:.0f}" y="{HEIGHT - 10}" '
        f'text-anchor="middle">{_x(xlabel)}</text>'
        f'<text class="lbl" transform="translate(16,{MARGIN["top"] + plot_h / 2:.0f}) rotate(-90)" '
        f'text-anchor="middle">{_x(ylabel)}</text>'
        f"{body}</svg>"
    )


def _nice_ticks(low: float, high: float, count: int = 5) -> list[float]:
    if high <= low:
        high = low + 1.0
    raw = (high - low) / count
    magnitude = 10 ** math.floor(math.log10(raw))
    step = min((m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw), default=raw)
    start = math.ceil(low / step) * step
    ticks, value = [], start
    while value <= high + 1e-12:
        ticks.append(round(value, 10))
        value += step
    return ticks


class _Axes:
    def __init__(self, x_range: tuple[float, float], y_range: tuple[float, float]) -> None:
        self.x0, self.x1 = x_range
        self.y0, self.y1 = y_range
        self.left, self.right = MARGIN["left"], WIDTH - MARGIN["right"]
        self.top, self.bottom = MARGIN["top"], HEIGHT - MARGIN["bottom"]

    def sx(self, value: float) -> float:
        span = (self.x1 - self.x0) or 1.0
        return self.left + (value - self.x0) / span * (self.right - self.left)

    def sy(self, value: float) -> float:
        span = (self.y1 - self.y0) or 1.0
        return self.bottom - (value - self.y0) / span * (self.bottom - self.top)

    def axes(self, *, x_ticks: Sequence[tuple[float, str]] | None = None, y_ticks: bool = True) -> str:
        parts = [f'<line class="axis" x1="{self.left}" y1="{self.bottom}" x2="{self.right}" y2="{self.bottom}"/>',
                 f'<line class="axis" x1="{self.left}" y1="{self.top}" x2="{self.left}" y2="{self.bottom}"/>']
        if y_ticks:
            for tick in _nice_ticks(self.y0, self.y1):
                y = self.sy(tick)
                parts.append(f'<line class="grid" x1="{self.left}" y1="{_f(y)}" x2="{self.right}" y2="{_f(y)}"/>'
                             f'<text class="tick" x="{self.left - 6}" y="{_f(y + 4)}" text-anchor="end">{tick:g}</text>')
        ticks = x_ticks if x_ticks is not None else [(t, f"{t:g}") for t in _nice_ticks(self.x0, self.x1)]
        for value, label in ticks:
            x = self.sx(value)
            parts.append(f'<text class="tick" x="{_f(x)}" y="{self.bottom + 16}" text-anchor="middle">{_x(label)}</text>')
        return "".join(parts)


def neglog10(p: float) -> float:
    return -math.log10(p)


def manhattan(points: Sequence[tuple[int, int, float]], *, title: str, desc: str,
              thresholds: Sequence[float] = (5e-8, 1e-5)) -> str:
    """points: (chromosome 1-22, position, p) with 0 < p <= 1."""
    ordered = sorted(points)
    chromosomes = sorted({c for c, _, _ in ordered})
    span = {c: max(p for cc, p, _ in ordered if cc == c) for c in chromosomes}
    offset, cumulative = {}, 0
    for c in chromosomes:
        offset[c] = cumulative
        cumulative += span[c]
    y_max = max([neglog10(p) for _, _, p in ordered] + [neglog10(min(thresholds)) + 1])
    axes = _Axes((0, cumulative), (0, math.ceil(y_max)))
    ticks = [(offset[c] + span[c] / 2, str(c)) for c in chromosomes]
    body = [axes.axes(x_ticks=ticks)]
    for index, threshold in enumerate(sorted(thresholds)):
        y = axes.sy(neglog10(threshold))
        body.append(f'<line class="{"thr" if index == 0 else "thr2"}" x1="{axes.left}" y1="{_f(y)}" '
                    f'x2="{axes.right}" y2="{_f(y)}"/>')
    for c, pos, p in ordered:
        body.append(f'<circle class="c{c % 2}" cx="{_f(axes.sx(offset[c] + pos))}" cy="{_f(axes.sy(neglog10(p)))}" r="1.6"/>')
    return _frame(title, "Chromosome", "−log10(p)", "".join(body), desc=desc)


def regional_manhattan(points: Sequence[tuple[int, int, float]], *, title: str, desc: str,
                       thresholds: Sequence[float] = (5e-8, 1e-5)) -> str:
    """Single-chromosome Manhattan: x = position (Mb) from the first to the last plotted variant."""
    chromosomes = {c for c, _, _ in points}
    if len(chromosomes) != 1:
        raise ValueError("regional_manhattan requires exactly one chromosome")
    chromosome = next(iter(chromosomes))
    ordered = sorted(points)
    low, high = ordered[0][1] / 1e6, ordered[-1][1] / 1e6
    y_max = max([neglog10(p) for _, _, p in ordered] + [neglog10(min(thresholds)) + 1])
    axes = _Axes((low, high if high > low else low + 1e-3), (0, math.ceil(y_max)))
    body = [axes.axes()]
    for index, threshold in enumerate(sorted(thresholds)):
        y = axes.sy(neglog10(threshold))
        body.append(f'<line class="{"thr" if index == 0 else "thr2"}" x1="{axes.left}" y1="{_f(y)}" '
                    f'x2="{axes.right}" y2="{_f(y)}"/>')
    for _, pos, p in ordered:
        body.append(f'<circle class="c0" cx="{_f(axes.sx(pos / 1e6))}" cy="{_f(axes.sy(neglog10(p)))}" r="1.6"/>')
    return _frame(title, f"Chromosome {chromosome} position (Mb)", "−log10(p)", "".join(body), desc=desc)


def qq(pvalues: Sequence[float], *, title: str, desc: str) -> str:
    observed = sorted((neglog10(p) for p in pvalues), reverse=True)
    n = len(observed)
    expected = [neglog10((i + 0.5) / n) for i in range(n)]
    top = math.ceil(max(observed[0] if observed else 1, expected[0] if expected else 1))
    axes = _Axes((0, math.ceil(expected[0]) if expected else 1), (0, top))
    body = [axes.axes(),
            f'<line class="diag" x1="{_f(axes.sx(0))}" y1="{_f(axes.sy(0))}" '
            f'x2="{_f(axes.sx(min(axes.x1, top)))}" y2="{_f(axes.sy(min(axes.x1, top)))}"/>']
    for e_value, o_value in zip(expected, observed):
        body.append(f'<circle class="c0" cx="{_f(axes.sx(e_value))}" cy="{_f(axes.sy(o_value))}" r="1.6"/>')
    return _frame(title, "Expected −log10(p)", "Observed −log10(p)", "".join(body), desc=desc)


def histogram(values: Sequence[float], *, bins: int, value_range: tuple[float, float], title: str,
              xlabel: str, desc: str) -> str:
    low, high = value_range
    width = (high - low) / bins
    counts = [0] * bins
    for value in values:
        index = min(int((value - low) / width), bins - 1) if width > 0 else 0
        if 0 <= index < bins and low <= value <= high:
            counts[index] += 1
    axes = _Axes((low, high), (0, max(counts + [1]) * 1.05))
    body = [axes.axes()]
    for index, count in enumerate(counts):
        x0, x1 = axes.sx(low + index * width), axes.sx(low + (index + 1) * width)
        y = axes.sy(count)
        body.append(f'<rect class="bar" x="{_f(x0 + 0.5)}" y="{_f(y)}" width="{_f(max(x1 - x0 - 1, 0.5))}" '
                    f'height="{_f(axes.bottom - y)}"><title>{count}</title></rect>')
    return _frame(title, xlabel, "Variants", "".join(body), desc=desc)


def bar_chart(labels: Sequence[str], counts: Sequence[int], *, title: str, xlabel: str, desc: str,
              highlight: Sequence[str] = ()) -> str:
    axes = _Axes((0, len(labels)), (0, max(list(counts) + [1]) * 1.12))
    body = [axes.axes(x_ticks=[])]
    slot = (axes.right - axes.left) / max(len(labels), 1)
    for index, (label, count) in enumerate(zip(labels, counts)):
        x = axes.left + index * slot + slot * 0.15
        y = axes.sy(count)
        css = "bar2" if label in highlight else "bar"
        body.append(f'<rect class="{css}" x="{_f(x)}" y="{_f(y)}" width="{_f(slot * 0.7)}" height="{_f(axes.bottom - y)}"/>'
                    f'<text class="tick" x="{_f(x + slot * 0.35)}" y="{_f(y - 4)}" text-anchor="middle">{count}</text>'
                    f'<text class="tick" x="{_f(x + slot * 0.35)}" y="{axes.bottom + 14}" text-anchor="middle">{_x(label)}</text>')
    return _frame(title, xlabel, "Rows", "".join(body), desc=desc)


def horizontal_bars(labels: Sequence[str], values: Sequence[float], *, title: str, xlabel: str, desc: str,
                    label_width: int | None = None, scale_max: float | None = None) -> str:
    """label_width: left margin in px for the labels (default 150); scale_max: value at the right edge
    (default: the largest value), so value labels can be given room."""
    n = max(len(labels), 1)
    height = MARGIN["top"] + MARGIN["bottom"] + 22 * n
    left = 150 if label_width is None else label_width
    right = WIDTH - MARGIN["right"]
    top_value = scale_max if scale_max is not None else max(list(values) + [1e-12])
    body = []
    for index, (label, value) in enumerate(zip(labels, values)):
        y = MARGIN["top"] + index * 22
        w = (right - left) * (value / top_value)
        body.append(f'<text class="tick" x="{left - 6}" y="{y + 14}" text-anchor="end">{_x(label)}</text>'
                    f'<rect class="bar" x="{left}" y="{y + 3}" width="{_f(max(w, 0.5))}" height="15"/>'
                    f'<text class="tick" x="{_f(left + w + 4)}" y="{y + 14}">{value:g}</text>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="100%" role="img" '
        f'aria-label="{_x(title)}">{STYLE}<title>{_x(title)}</title><desc>{_x(desc)}</desc>'
        f'<rect class="bg" x="0" y="0" width="{WIDTH}" height="{height}"/>'
        f'<text class="ttl" x="{MARGIN["left"]}" y="20">{_x(title)}</text>'
        f'<text class="lbl" x="{(left + right) / 2:.0f}" y="{height - 10}" text-anchor="middle">{_x(xlabel)}</text>'
        + "".join(body) + "</svg>"
    )
