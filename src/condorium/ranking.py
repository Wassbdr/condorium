"""Rank several items by running the two-item comparison on every pair.

Only the single comparison has been benchmarked: the ranking built on top of it
has not been measured.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from itertools import combinations

import networkx as nx

from .compare import ROLES, Comparison, _problem_brief
from .comparison import Item, Rubric, compare, few_reviewers

NOT_MEASURED = ("This ranking is not measured: only the comparison of two proposals has been "
                "benchmarked.")
# three blind reviews, then at most two debate turns
CALLS_PER_DUEL = len(ROLES) + 2


@dataclass
class Duel:
    a: str
    b: str
    result: Comparison

    @property
    def winner(self) -> str | None:
        return {"a": self.a, "b": self.b}.get(self.result.winner or "tie")

    @property
    def unreviewed(self) -> bool:
        return self.result.winner is None

    def quotes(self) -> list[tuple[str, str]]:
        """Checked quotes of the reviewers who preferred the winner: (item, quote)."""
        side = self.result.winner
        names = {"a": self.a, "b": self.b}
        found: dict[tuple[str, str], None] = {}
        for review in self.result.initial + self.result.debate:
            if side in ("a", "b") and review.preferred == side:
                for evidence in review.evidence:
                    found[names[evidence.proposal], evidence.quote] = None
        return list(found)

    def violations(self) -> list[str]:
        """Checked hard-requirement violations reported against the loser."""
        side = self.result.winner
        names = {"a": self.a, "b": self.b}
        found: dict[str, None] = {}
        for review in self.result.initial + self.result.debate:
            for v in review.violations:
                if side in ("a", "b") and v.proposal != side:
                    found[f'{names[v.proposal]}: "{v.proposal_quote}" breaks '
                          f'"{v.requirement_quote}" ({v.reason})'] = None
        return list(found)


def max_calls_needed(items: list[Item], brief: str = "") -> int:
    """Most model calls a full ranking can make, retries of failed calls excluded."""
    pairs = list(combinations(items, 2))
    briefs = {_problem_brief(a, b, brief) for a, b in pairs} - {""}
    return CALLS_PER_DUEL * len(pairs) + len(briefs)


def run_duels(names: list[str], items: list[Item], rubric: Rubric, duels: list[Duel], *,
              model: str,
              brief: str = "", progress: Callable[[str], None] = lambda message: None) -> None:
    """Append each finished duel to `duels`, so an interruption keeps them."""
    pairs = list(combinations(zip(names, items), 2))
    for number, ((first, a), (second, b)) in enumerate(pairs, 1):
        progress(f"Duel {number}/{len(pairs)}: {first} against {second}")
        duels.append(Duel(first, second, compare(a, b, rubric, model=model, brief=brief)))


def standings(names: list[str], duels: list[Duel]) -> list[dict]:
    """A win is worth 1 point, a tie 0.5. Equal points share a rank."""
    points = dict.fromkeys(names, 0.0)
    played = dict.fromkeys(names, 0)
    for duel in duels:
        for name in (duel.a, duel.b):
            played[name] += 1
            points[name] += 0.5 if duel.winner is None else float(duel.winner == name)
    order = sorted(names, key=lambda name: -points[name])  # stable: input order among equals
    return [{"rank": 1 + sum(p > points[name] for p in points.values()), "name": name,
             "points": points[name], "duels": played[name],
             "tied": sum(p == points[name] for p in points.values()) > 1}
            for name in order]


def cycles(duels: list[Duel]) -> list[list[str]]:
    """One cycle of wins (A beat B beat C beat A) per group that contains any."""
    graph: nx.DiGraph = nx.DiGraph()
    for duel in duels:
        if duel.winner is not None:
            graph.add_edge(duel.winner, duel.b if duel.winner == duel.a else duel.a)
    found = []
    for group in nx.strongly_connected_components(graph):
        if len(group) > 1:
            edges = nx.find_cycle(graph.subgraph(sorted(group)))
            found.append([edge[0] for edge in edges])
    return sorted(found)


def report(names: list[str], duels: list[Duel], planned: int) -> dict:
    complete = len(duels) == planned and not any(d.unreviewed for d in duels)
    return {
        "note": NOT_MEASURED,
        "complete": complete,
        "planned_duels": planned,
        "finished_duels": len(duels),
        # points from an unfinished set of duels would not be comparable
        "ranking": standings(names, duels) if complete else None,
        "cycles": cycles(duels),
        "duels": [{"a": d.a, "b": d.b, "winner": d.winner, "quotes": d.quotes(),
                   "status": "no_usable_review" if d.unreviewed else "ok",
                   **{k: v for k, v in asdict(d.result).items() if k != "winner"}}
                  for d in duels],
    }


def format_ranking(names: list[str], duels: list[Duel], planned: int) -> str:
    lines = []
    unreviewed = sum(duel.unreviewed for duel in duels)
    if len(duels) == planned and not unreviewed:
        lines.append("Ranking (win 1 point, tie 0.5)")
        for row in standings(names, duels):
            tied = " (tied)" if row["tied"] else ""
            lines.append(f"  {row['rank']}. {row['name']}: {row['points']:g} of "
                         f"{row['duels']}{tied}")
    elif len(duels) < planned:
        lines.append(f"No ranking: only {len(duels)} of {planned} duels finished.")
    else:
        lines.append(f"No ranking: {unreviewed} of {planned} duels had no usable review.")
    for cycle in cycles(duels):
        chain = ", ".join(f"{winner} beat {loser}"
                          for winner, loser in zip(cycle, cycle[1:] + cycle[:1]))
        lines.append(f"Cycle: {chain}. No order can respect all of these results.")
    if duels:
        lines.extend(("", "Duels"))
    for duel in duels:
        outcome = f"{duel.winner} wins" if duel.winner else "tie"
        outcome = "no usable review" if duel.unreviewed else outcome + few_reviewers(duel.result)
        votes = ", ".join(f"{r.role}: {_name(duel, r.preferred)}" for r in duel.result.initial)
        lines.append(f"  {duel.a} against {duel.b}: {outcome}")
        lines.append(f"    blind votes: {votes}")
        if duel.result.debate:
            votes = ", ".join(f"{r.role}: {_name(duel, r.preferred)}" for r in duel.result.debate)
            lines.append(f"    debate votes: {votes}")
        lines.extend(f'    {item}: "{quote}"' for item, quote in duel.quotes())
        lines.extend(f"    violation, {text}" for text in duel.violations())
    lines.extend(("", NOT_MEASURED))
    return "\n".join(lines)


def _name(duel: Duel, preferred: str | None) -> str:
    if preferred is None:
        return "abstain"
    return {"a": duel.a, "b": duel.b}.get(preferred, "tie")
