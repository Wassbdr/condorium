"""The README benchmark table must match benchmarks/results.md (offline)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README_METHODS = {
    "Condorium committee (v4)": "committee",
    "ChatEval": "chateval",
    "Single judge (same budget)": "judge",
    "Multi-LLM jury": "jury",
    "Single judge (1 call)": "judge_1call",
}


def _rows(table: str) -> list[dict]:
    lines = [ln for ln in table.splitlines() if ln.startswith("|")]
    cells = [[c.strip().strip("*") for c in ln.strip("|").split("|")] for ln in lines]
    return [dict(zip(cells[0], row)) for row in cells[2:]]


def _readme_tables() -> list[list[dict]]:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Held-out benchmark", 1)[1].split("\n## ", 1)[0]
    return [_rows(block) for block in re.findall(r"(?:^\|.*\n)+", section, flags=re.M)]


def _pooled() -> dict:
    report = (ROOT / "benchmarks/results.md").read_text(encoding="utf-8")
    test = report.split("## Test", 1)[1].split("## Dev", 1)[0]
    quality, cost = re.findall(r"(?:^\|.*\n)+", test, flags=re.M)
    merged: dict = {}
    for row in _rows(quality) + _rows(cost):
        if row["Seed"] == "pooled":
            merged.setdefault(row["Method"], {}).update(row)
    return merged


def _point(cell: str) -> str:
    return cell.split(" [")[0]


def test_readme_table_matches_the_published_report():
    table, _ = _readme_tables()
    pooled = _pooled()
    assert sorted(README_METHODS[r["Method"]] for r in table) == sorted(pooled)
    for row in table:
        source = pooled[README_METHODS[row["Method"]]]
        tokens = float(_point(source["Tokens / decision"]).replace(",", ""))
        assert row["Accuracy [95% CI]"] == source["Accuracy"], row["Method"]
        assert row["ICLR"] == _point(source["ICLR"]), row["Method"]
        assert row["Position flip"] == _point(source["Position flip"]), row["Method"]
        assert row["Tone flip"] == _point(source["Tone verdict change"]), row["Method"]
        assert row["Tokens / decision"] == f"{tokens:,.0f}", row["Method"]


def test_readme_split_table_matches_the_published_report():
    _, table = _readme_tables()
    pooled = _pooled()
    assert sorted(README_METHODS[r["Method"]] for r in table) == sorted(pooled)
    for row in table:
        source = pooled[README_METHODS[row["Method"]]]
        assert row["Synthetic (30 pairs) [95% CI]"] == source["Synthetic"], row["Method"]
        assert row["ICLR (14 pairs) [95% CI]"] == source["ICLR"], row["Method"]
