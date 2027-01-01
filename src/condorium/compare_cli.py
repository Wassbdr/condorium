"""Command-line inputs and output for pairwise comparison."""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from typing import Annotated

import typer

from . import ranking
from .comparison import (
    NO_REVIEW,
    BinaryFile,
    Item,
    Rubric,
    check_different,
    compare,
    comparison_error,
    comparison_model,
    format_comparison,
    item_from_value,
    read_text_file,
    size_warning,
)
from .config import SETTINGS
from .estimate import estimate
from .llm import call_budget, usage_meter

# ".pdf" or ".docx", not the decimal part of "3.5"
_EXTENSION = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,7}$")


def _argument(value: str, label: str, *, literal: bool) -> tuple[str | None, Item]:
    """Read one argument: (file name, or None for inline text; item)."""
    if not literal and "\n" not in value:
        path = Path(value).expanduser()
        path_like = (path.suffix.lower() in {".md", ".markdown", ".txt", ".rst"}
                     or value.startswith(("./", "../", "/", "~/")))
        try:
            exists = path.exists()
        except OSError:
            exists = False
        if not exists and not any(c.isspace() for c in value) and (
                path_like or _EXTENSION.search(value) or "/" in value or "\\" in value):
            raise ValueError(f"item {label}: no file named {value}. Use --text to pass "
                             "literal text.")
        if path_like or exists:
            try:
                text = read_text_file(path, f"item {label}")
            except BinaryFile:
                raise
            except ValueError as exc:
                raise ValueError(f"{exc} Use --text to pass literal text.") from exc
            return path.stem, item_from_value({"title": path.stem, "text": text}, label)
    return None, item_from_value(value, label)


def _batch_pairs(path: Path) -> list[tuple[str | None, Item, Item]]:
    pairs = []
    for number, line in enumerate(read_text_file(path, "batch file").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or "a" not in row or "b" not in row:
                raise ValueError('Provide an object with "a" and "b" items.')
            pair_id = row.get("id")
            if pair_id is not None and not isinstance(pair_id, str):
                raise ValueError('"id" must be a string.')
            first, second = item_from_value(row["a"], "A"), item_from_value(row["b"], "B")
            check_different(first, second)
            pairs.append((pair_id, first, second))
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
    if not pairs:
        raise ValueError(f"{path}: add at least one JSON pair with \"a\" and \"b\" items.")
    return pairs


MaxCalls = Annotated[int | None, typer.Option(
    "--max-calls", min=1, help="Stop before sending more model calls than this (retries count).")]
EstimateOnly = Annotated[bool, typer.Option(
    "--estimate", help="Print the number of calls and tokens, and send nothing.")]


def compare_command(
    a: Annotated[str | None, typer.Argument(help="Proposal A: a file path or inline text.")] = None,
    b: Annotated[str | None, typer.Argument(help="Proposal B: a file path or inline text.")] = None,
    others: Annotated[list[str] | None, typer.Argument(hidden=True)] = None,
    rubric: Annotated[Path | None, typer.Option(help="YAML or JSON rubric; defaults to proposal.")] = None,
    model: Annotated[str | None, typer.Option(help="LiteLLM model ID.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON (JSON Lines in batch).")] = False,
    batch: Annotated[Path | None, typer.Option(help="JSON Lines file with a and b items per line.")] = None,
    text: Annotated[bool, typer.Option("--text", help="Treat both arguments as literal text.")] = False,
    brief: Annotated[str, typer.Option(help="Shared problem or constraints as text.")] = "",
    max_calls: MaxCalls = None,
    estimate_only: EstimateOnly = False,
) -> None:
    """Compare two proposals against a rubric, or evaluate a batch of pairs."""
    selected_model = comparison_model(model)
    unreviewed = False
    try:
        if others:
            given = " ".join(shlex.quote(value) for value in (a, b, *others) if value is not None)
            raise ValueError(f"compare takes two proposals. To rank more, run: panel rank {given}")
        if batch is not None:
            if a is not None or b is not None or text:
                raise ValueError("Use --batch without item arguments or --text.")
            pairs = _batch_pairs(batch)
        else:
            if a is None or b is None:
                raise ValueError("Supply two item arguments or use --batch PAIRS.jsonl.")
            pairs = [(None, _argument(a, "A", literal=text)[1], _argument(b, "B", literal=text)[1])]
        criteria = Rubric.default() if rubric is None else Rubric.load(rubric)
        if estimate_only:
            typer.echo(estimate([(first, second) for _, first, second in pairs], criteria, brief))
            return
        with call_budget(max_calls):
            for index, (pair_id, first, second) in enumerate(pairs, 1):
                if warning := size_warning(first["text"], second["text"], brief):
                    typer.echo(warning, err=True)
                result = compare(first, second, criteria, model=selected_model, brief=brief)
                name = pair_id if pair_id is not None else str(index)
                missing = result.winner is None
                if json_output:
                    data = asdict(result)
                    data["debated"] = bool(result.debate)
                    data["status"] = "no_usable_review" if missing else "ok"
                    if batch is not None:
                        data["id"] = name
                    typer.echo(json.dumps(data, ensure_ascii=False))
                elif not missing:
                    if batch is not None:
                        typer.echo(f"\nPair {name}")
                    typer.echo(format_comparison(result))
                if missing:
                    unreviewed = True
                    where = f"pair {name}: " if batch is not None else ""
                    typer.echo(f"Error: {where}{NO_REVIEW}", err=True)
    except Exception as exc:
        error = comparison_error(exc, selected_model)
        if error is None:
            raise
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(1) from None
    if unreviewed:
        raise typer.Exit(1)


def _ranked_items(values: list[str], *, literal: bool) -> tuple[list[str], list[Item]]:
    """The names shown in the ranking, and the items sent to the model."""
    if len(values) < 2:
        raise ValueError("Supply at least two proposals to rank.")
    read = [_argument(value, str(number), literal=literal)
            for number, value in enumerate(values, 1)]
    items = [item for _, item in read]
    files = [name for name, _ in read]
    names = []
    for number, (value, name) in enumerate(zip(values, files), 1):
        if name is None:
            names.append(f"Proposal {number}")
        elif files.count(name) > 1:  # same file name in two folders
            names.append(str(Path(value).with_suffix("")))
        else:
            names.append(name)
    for number, item in enumerate(items):
        for other, earlier in enumerate(items[:number]):
            if item["text"].split() == earlier["text"].split():
                raise ValueError(f"{names[other]} and {names[number]} have the same text. "
                                 "Remove one.")
            if names[number] == names[other]:
                raise ValueError(f"Two proposals are named {names[number]}. Give each file once.")
    return names, items


def rank_command(
    proposals: Annotated[list[str], typer.Argument(help="Three or more file paths or texts.")],
    rubric: Annotated[Path | None, typer.Option(help="YAML or JSON rubric; defaults to proposal.")] = None,
    model: Annotated[str | None, typer.Option(help="LiteLLM model ID.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit one JSON object.")] = False,
    text: Annotated[bool, typer.Option("--text", help="Treat the arguments as literal text.")] = False,
    brief: Annotated[str, typer.Option(help="Shared problem or constraints as text.")] = "",
    max_calls: MaxCalls = None,
    estimate_only: EstimateOnly = False,
) -> None:
    """Rank proposals: compare every pair; a win is 1 point, a tie 0.5. Not measured."""
    selected_model = comparison_model(model)
    duels: list[ranking.Duel] = []
    try:
        names, items = _ranked_items(proposals, literal=text)
        criteria = Rubric.default() if rubric is None else Rubric.load(rubric)
    except ValueError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from None
    if estimate_only:
        typer.echo(estimate(combinations(items, 2), criteria, brief))
        return
    longest = sorted((item["text"] for item in items), key=lambda t: len(t.split()))[-2:]
    if warning := size_warning(*longest, brief):
        typer.echo(warning, err=True)
    planned = len(items) * (len(items) - 1) // 2
    needed = ranking.max_calls_needed(items, brief)
    cap = f" This run stops at {max_calls} calls." if max_calls is not None else ""
    typer.echo(f"{planned} duels, at most {needed} model calls. A call that fails for a "
               f"passing reason is tried up to {SETTINGS.llm_retries} more times, on top.{cap}",
               err=True)
    error = None
    with call_budget(max_calls) as budget, usage_meter(scoped=True) as usage:
        try:
            ranking.run_duels(names, items, criteria, duels, model=selected_model, brief=brief,
                              progress=lambda message: typer.echo(message, err=True))
        except KeyboardInterrupt:
            error = "Interrupted."
        except Exception as exc:
            error = comparison_error(exc, selected_model)
            if error is None:
                raise
    totals = {"calls_sent": budget.attempts, "cache_hits": usage.cache_hits,
              "tokens": usage.total_tokens, "tokens_estimated": usage.estimated}
    if duels or error is None:
        if json_output:
            data = ranking.report(names, duels, planned)
            typer.echo(json.dumps({**data, "usage": totals}, ensure_ascii=False))
        else:
            estimated = " (partly estimated)" if usage.estimated else ""
            typer.echo(ranking.format_ranking(names, duels, planned))
            typer.echo(f"Calls sent: {budget.attempts}, replayed from cache: {usage.cache_hits}, "
                       f"tokens: {usage.total_tokens:,}{estimated}")
    if error is None and any(duel.result.winner is None for duel in duels):
        error = f"{NO_REVIEW.split(':')[0]} for some duels, so there is no ranking."
    if error is not None:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(1)
