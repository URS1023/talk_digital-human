"""Select visual evidence from materials supplied for this presentation."""

from __future__ import annotations

import re
from collections.abc import Iterable

from ppt_backend.models import Chart, OutlinePage

NUMBER = re.compile(r"^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(%|％|件|人|次|天|分|万元|元)?$")


def charts_from_document(filename: str, tables: list[list[list[str]]]) -> list[Chart]:
    """Turn numeric two-column Word tables into source-backed chart candidates."""
    charts = []
    for header, *rows in tables:
        names = [label for label, _ in rows]
        points = [NUMBER.fullmatch(value) for _, value in rows]
        if (not header[1] or len(set(names)) != len(names) or any(not name or len(name) > 24 for name in names)
                or not all(points)):
            continue
        units = {(match[2] or "").replace("％", "%") for match in points}
        if len(units) != 1:
            continue
        values = [float(match[1].replace(",", "")) for match in points]
        if max(abs(value) for value in values) > 1e12:
            continue
        charts.append(Chart(title=header[1][:80], categories=names, values=values,
                            unit=units.pop(), source=filename[:180]))
    return charts


def chart_matches(outline: list[OutlinePage], charts: Iterable[Chart]) -> dict[str, Chart]:
    """Place one exhibit on the page that discusses its metric and data categories."""
    matches = {}
    for chart in charts:
        def score(page):
            points = " ".join(page.bullets)
            return (6 if chart.title in page.title else 0) + (3 if chart.title in points else 0) + sum(
                1 for label in chart.categories if label in page.title or label in points
            )

        candidates = [page for page in outline if page.layout in {"content", "section"} and page.id not in matches]
        if candidates and (page := max(candidates, key=score)) and score(page) >= 2:
            matches[page.id] = chart
        if len(matches) == 2:
            break
    return matches
