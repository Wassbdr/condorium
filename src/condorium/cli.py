"""`panel`: the condorium CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional, cast

import typer
from rich.panel import Panel
from rich.prompt import Confirm, IntPrompt, Prompt

from . import __version__
from .analytics import traces
from .compare_cli import compare_command, rank_command
from .comparison import comparison_error, read_text_file, size_warning
from .config import SETTINGS
from .display import console, show_evaluation, show_prefilter, show_ranking
from .llm import UnreadableReply

GENERATORS = ("hackathon", "scientist", "historian")

app = typer.Typer(help="Choose between written proposals with your own criteria, and check every "
                       "reason in the text.",
                  no_args_is_help=True, pretty_exceptions_show_locals=False)
bench_app = typer.Typer(invoke_without_command=True)
app.add_typer(bench_app, name="bench")
app.command("compare")(compare_command)
app.command("rank")(rank_command)


def _print_version(value: bool):
    if value:
        print(f"condorium {__version__}")
        raise typer.Exit


@app.callback()
def _root(
    version: bool = typer.Option(False, "--version", callback=_print_version, is_eager=True,
                                 help="Show the version and exit."),
):
    pass


def _fail(message: object) -> typer.Exit:
    typer.echo(f"Error: {message}", err=True)
    return typer.Exit(1)


def _missing_extra(name: str) -> typer.Exit:
    return _fail(f'this needs the {name} extra: uv tool install --force "condorium[{name}] @ '
                 'git+https://github.com/Wassbdr/condorium"')


def _check_lang(lang: str) -> None:
    if lang != "en" and not (SETTINGS.agents_dir / lang / "committee").is_dir():
        raise _fail(f"there are no prompts in {lang!r}. The languages are en, fr.")


def _check_sources(sources: list[str]) -> None:
    unknown = [source for source in sources if source not in GENERATORS]
    if unknown or not sources:
        raise _fail(f"no idea source named {', '.join(unknown) or 'at all'}. "
                    f"The sources are {', '.join(GENERATORS)}.")


def _check_mode(mode: str) -> None:
    """Refuse a mode that convenes nobody: it would still print a verdict."""
    from .prompts import committee_prompts

    if not committee_prompts(mode):
        raise _fail(f"no reviewer takes part in mode {mode!r}. The modes are general, hackathon.")


def _read_input(path: Path) -> str:
    try:
        return read_text_file(path, "file")
    except ValueError as exc:
        raise _fail(exc) from None


def _saved(eval_id: str) -> dict:
    try:
        return traces.load_eval(eval_id)
    except traces.TraceError as exc:
        raise _fail(exc) from None


def _viz():
    """The charts need plotly, which only the `report` extra installs."""
    try:
        from .analytics import viz
    except ModuleNotFoundError as exc:
        if (exc.name or "").split(".")[0] != "plotly":
            raise
        raise _missing_extra("report") from None
    return viz


def _run_script(name: str, target: str) -> typer.Exit:
    """Run a maintenance script, which only a clone of the repository has."""
    import subprocess
    import sys

    script = SETTINGS.root / "scripts" / name
    if not script.is_file():
        return _fail(f"this command needs a clone of the repository: no {script}.")
    if not target.startswith(("http://", "https://")) and not Path(target).is_file():
        return _fail(f"no file named {target}.")
    return typer.Exit(subprocess.call([sys.executable, str(script), target]))


def _answer_interrupt(payload: dict):
    kind = payload.get("type")
    if kind == "interview_question":
        return Prompt.ask(f"[bold cyan]Interviewer[/bold cyan] {payload.get('question')}")
    if kind == "tech_tradeoff":
        wow, mastered = payload.get("wow_option") or {}, payload.get("mastered_option") or {}
        console.print(Panel(
            f"[bold]1. demo-wow[/bold]: {wow.get('tech')} (wow {wow.get('wow')}/10, "
            f"risk {wow.get('risk')}/10)\n"
            f"[bold]2. mastered[/bold]: {mastered.get('tech')} (wow {mastered.get('wow')}/10, "
            f"risk {mastered.get('risk')}/10)",
            title="Tech trade-off: you decide"))
        choice = Prompt.ask("Which one?", choices=["1", "2"], default="2")
        return "demo-wow tech" if choice == "1" else "mastered tech"
    if kind == "intake_validation":
        intake = payload.get("intake") or {}
        console.print(Panel(json.dumps(intake, indent=2, ensure_ascii=False), title="Intake: validate"))
        if Confirm.ask("Accept this intake?", default=True):
            return {"intake": intake}
        intake["restatement"] = Prompt.ask("Your restatement", default=intake.get("restatement", ""))
        return {"intake": intake}
    if kind == "prefilter_threshold":
        show_prefilter(payload)
        return IntPrompt.ask("How many ideas go to the committee?",
                             default=payload.get("default", 3))
    return None


def _run_graph(initial: dict, thread_id: str) -> dict:
    from langgraph.types import Command

    from .graph.build import compile_main_graph
    from .graph.checkpoint import get_checkpointer

    graph = compile_main_graph(initial.get("lang"), checkpointer=get_checkpointer())
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 120}
    try:
        result = graph.invoke(initial, config)
        while result.get("__interrupt__"):
            answer = _answer_interrupt(result["__interrupt__"][0].value or {})
            result = graph.invoke(Command(resume=answer), config)
    except Exception as exc:
        # model, provider and key problems get one line; anything else keeps its traceback
        ours = isinstance(exc, ValueError) and not isinstance(exc, UnreadableReply)
        message = None if ours else comparison_error(exc, SETTINGS.model)
        if message is None:
            raise
        typer.echo(f"Error: {message}", err=True)
        raise typer.Exit(1) from None
    return result


def _show_results(result: dict) -> None:
    for record in result.get("evaluations", []):
        try:
            show_evaluation(traces.load_eval(record["eval_id"]))
        except FileNotFoundError:
            show_evaluation(record)
    if result.get("ranking"):
        from .graph.build import provenances

        evaluations = result.get("evaluations", [])
        show_ranking({**result, "provenances": provenances(evaluations)}, evaluations)
    if result.get("run_id"):
        console.print(f"[dim]run saved: evaluations/{result['run_id']}/run.json[/dim]")


@app.command()
def eval(
    idea: Optional[str] = typer.Argument(None, help="The idea, inline"),
    file: Optional[Path] = typer.Option(None, "--file", help="Read the idea from a file"),
    mode: str = typer.Option("general", help="general | hackathon"),
    constraints: str = typer.Option("", help='e.g. "24h, team of 3"'),
    criteria: str = typer.Option("", help="Official criteria (hackathon)"),
    custom_criteria: str = typer.Option("", help="Extra Judge criteria for this session"),
    interview: bool = typer.Option(True, help="Refine through the Interviewer first"),
    lang: str = typer.Option("en", help="Prompt language (en, fr)"),
):
    """Evaluate one idea with the full committee (2 rounds + synthesis)."""
    _check_mode(mode)
    _check_lang(lang)
    raw = _read_input(file) if file else (idea or "")
    if not raw.strip():
        raise typer.BadParameter("give an idea inline or via --file")
    if warning := size_warning(raw):
        typer.echo(warning, err=True)
    run_id = traces.new_id("run", "eval")
    result = _run_graph({
        "command": "eval", "mode": mode, "raw_input": raw,
        "constraints": constraints, "official_criteria": criteria,
        "custom_criteria": custom_criteria, "interactive": interview,
        "lang": lang, "run_id": run_id,
    }, run_id)
    _show_results(result)


@app.command()
def generate(
    source: str = typer.Option("hackathon", help="hackathon | scientist | historian"),
    theme: str = typer.Option("", help="Theme / track"),
    duration: str = typer.Option("", help='e.g. "24h"'),
    context: str = typer.Option("", help="Context or problem statement"),
    criteria: str = typer.Option("", help="Official criteria"),
    constraints: str = typer.Option("", help="Team constraints"),
    n: int = typer.Option(5, help="Ideas to generate"),
    top: Optional[int] = typer.Option(None, help="Pre-filter threshold (skips the question)"),
    mode: str = typer.Option("hackathon"),
    lang: str = typer.Option("en"),
):
    """Generate ideas from ONE source, pre-filter, evaluate the survivors."""
    _check_mode(mode)
    _check_lang(lang)
    _check_sources([source])
    run_id = traces.new_id("run", f"gen-{source}")
    result = _run_graph({
        "command": "generate", "sources": [source], "mode": mode, "theme": theme,
        "duration": duration, "context": context, "official_criteria": criteria,
        "constraints": constraints, "n_ideas": n, "top": top, "lang": lang,
        "run_id": run_id,
    }, run_id)
    _show_results(result)


@app.command()
def tournament(
    sources: str = typer.Option("hackathon,scientist,historian", help="Comma-separated generators"),
    context: Optional[Path] = typer.Option(None, help="Context file (theme, rules...)"),
    theme: str = typer.Option(""),
    duration: str = typer.Option(""),
    criteria: str = typer.Option(""),
    constraints: str = typer.Option(""),
    top: Optional[int] = typer.Option(None, help="Ideas passing the pre-filter"),
    n: int = typer.Option(5, help="Ideas per generator"),
    mode: str = typer.Option("hackathon"),
    lang: str = typer.Option("en"),
):
    """Multiple generators -> pre-filter -> committee (provenance masked) -> Clerk ranking."""
    _check_mode(mode)
    _check_lang(lang)
    chosen = [s.strip() for s in sources.split(",") if s.strip()]
    _check_sources(chosen)
    ctx = _read_input(context) if context else ""
    if not os.environ.get("CONDORIUM_CACHE"):
        console.print("[dim]tip: set CONDORIUM_CACHE to a directory so that re-running "
                      "this command does not bill identical requests twice[/dim]")
    run_id = traces.new_id("run", "tournament")
    result = _run_graph({
        "command": "tournament", "sources": chosen,
        "mode": mode, "theme": theme, "duration": duration, "context": ctx,
        "official_criteria": criteria, "constraints": constraints,
        "n_ideas": n, "top": top, "lang": lang, "run_id": run_id,
    }, run_id)
    _show_results(result)


@app.command()
def demo(
    traces_: Optional[list[Path]] = typer.Argument(None, metavar="[TRACE.json]...",
                                                    help="Trace files (default: two recorded runs)"),
    illustrative: bool = typer.Option(False, "--illustrative",
                                      help="Show the two hand-written examples instead"),
    pause: float = typer.Option(0.0, help="Seconds between deliberation steps"),
):
    """Step through recorded runs, examples or saved traces (offline, no API key needed)."""
    from .display import show_deliberation

    if traces_ and illustrative:
        raise typer.BadParameter("give trace files or --illustrative, not both")
    folder = SETTINGS.illustrative_dir if illustrative else SETTINGS.demo_dir
    fixtures = traces_ or sorted(folder.glob("*.json"))
    if not fixtures:
        console.print(f"[red]no traces found in {folder}[/red]")
        raise typer.Exit(1)
    for f in fixtures:
        try:
            record = traces.read_trace(f)
        except traces.TraceError as exc:
            raise _fail(exc) from None
        show_deliberation(record, pause=pause, source=f.name)
    console.print(f"\n[bold]Showed {len(fixtures)} trace(s)[/bold]: no model was "
                  "called now. Set an API key (any LiteLLM provider) for live evaluations.")
    if not traces_ and not illustrative:
        console.print("[dim]Hand-written examples of the format: panel demo --illustrative[/dim]")


@app.command()
def history():
    """List saved evaluations."""
    from rich.table import Table

    table = Table(title="Evaluations")
    table.add_column("eval id", no_wrap=True)  # whole, to paste into `panel show`
    for col in ("idea", "mode", "verdict"):
        table.add_column(col)
    for rec in traces.list_evals():
        table.add_row(rec.get("eval_id", "?"), rec.get("idea", {}).get("title", "?"),
                      rec.get("mode", "?"), (rec.get("synthesis") or {}).get("verdict", "?"))
    console.print(table)


@app.command()
def show(eval_id: str):
    """Display one saved evaluation."""
    show_evaluation(_saved(eval_id))


@app.command()
def graph():
    """Print the LangGraph pipeline as a Mermaid diagram."""
    from .graph.build import mermaid_diagram

    print(mermaid_diagram())


@app.command()
def ingest(target: str):
    """Ingest a hackathon winner (URL or file) into the knowledge base + graph."""
    raise _run_script("ingest_winners.py", target)


@app.command()
def bootstrap(dataset: Path = typer.Option(..., "--dataset", help="Devpost-style dataset path")):
    """Populate the winners base + knowledge graph from a public dataset."""
    raise _run_script("bootstrap_from_dataset.py", str(dataset))


@app.command()
def report(eval_id: str):
    """Self-contained HTML report (plotly) for one evaluation."""
    _saved(eval_id)
    eval_report = _viz().eval_report
    console.print(f"report: {eval_report(eval_id)}")


@app.command()
def dashboard():
    """Aggregated HTML dashboard over the whole history."""
    console.print(f"dashboard: {_viz().dashboard()}")


@app.command()
def ui(port: int = typer.Option(7860, help="Port"),
       host: str = typer.Option("127.0.0.1", "--host", envvar="CONDORIUM_UI_HOST",
                                help="Address to listen on; 0.0.0.0 exposes it to your network"),
       share: bool = typer.Option(False, help="Public Gradio link")):
    """Web UI: live deliberation, comparison, or recorded and example traces (no key)."""
    try:
        from .ui import build_app

        app_ = build_app()
    except ImportError:
        raise _missing_extra("ui") from None
    app_.queue().launch(server_name=host, server_port=port, share=share)


@app.command()
def stats():
    """Influence matrix, round deltas, agreement, severity: full history."""
    from .analytics.stats import full_stats

    console.print_json(json.dumps(full_stats(), ensure_ascii=False))


@bench_app.callback()
def bench(
    ctx: typer.Context,
    dataset: Optional[Path] = typer.Option(None, help="Devpost-style dataset path"),
    n: int = typer.Option(50),
    seed: int = typer.Option(42),
    sycophancy: bool = typer.Option(False, "--sycophancy", help="Formulation-bias test"),
    versus: bool = typer.Option(False, "--versus",
                                help="Committee vs single judge at equal token budget"),
    seeds: str = typer.Option("0,1,2", help="--versus: comma-separated seeds"),
    tone: int = typer.Option(3, help="--versus: tone-sensitivity cases per seed"),
    mode: str = typer.Option("hackathon", help="--versus: general | hackathon"),
    out: Optional[Path] = typer.Option(None, help="--versus: results JSON path"),
    workers: int = typer.Option(1, help="--versus: seeds run in parallel processes"),
    resume: bool = typer.Option(False, help="--versus: keep seeds already in --out"),
):
    """Benchmark the committee: winner identification, formulation bias, or
    committee vs single judge (`--versus`)."""
    if ctx.invoked_subcommand is not None:
        return
    if dataset and not dataset.is_file():
        raise _fail(f"no file named {dataset}.")
    if versus:
        _check_mode(mode)
        from .bench.versus import readme_table as versus_table
        from .bench.versus import run_versus

        dataset = dataset or SETTINGS.root / "fixtures" / "bench" / "synthetic_pairs.json"
        result = run_versus(dataset, n_pairs=n, n_tone=tone,
                            seeds=tuple(int(s) for s in seeds.split(",") if s.strip()),
                            mode=mode, out=out, workers=workers, resume=resume,
                            log=lambda m: console.print(f"[dim]{m}[/dim]"))
        console.print(versus_table(result))
        console.print(f"[dim]model {result['model']}: "
                      f"{result['summary']['llm_calls_total']} LLM calls[/dim]")
        return
    if sycophancy:
        from .bench.sycophancy import readme_table, run_sycophancy

        result = run_sycophancy(dataset, n=n, seed=seed)
    else:
        if not dataset:
            raise typer.BadParameter("--dataset is required (unless --sycophancy)")
        from .bench.run import readme_table, run_bench

        result = run_bench(dataset, n=n, seed=seed)
    console.print(readme_table(result))
    console.print("[dim]full results in evaluations/*.json: paste the table in the README[/dim]")


@bench_app.command("pairwise")
def bench_pairwise(
    split: str = typer.Option("test", help="dev or test"),
    seeds: str = typer.Option("0,1,2", help="Comma-separated run seeds"),
    methods: str = typer.Option("judge,jury,chateval,committee", help="Comma-separated methods"),
    max_calls: Optional[int] = typer.Option(None, min=0, help="Maximum live provider attempts"),
    limit: Optional[int] = typer.Option(None, min=1, help="Use the first N pairs in the split"),
    pairs_count: Optional[int] = typer.Option(
        None, "--pairs", min=1, help="Stratified subset; retain original variants for selected pairs.",
    ),
    position_only: bool = typer.Option(False, help="Run both orders without verbosity or tone"),
    results_dir: Optional[Path] = typer.Option(None, help="Directory for per-split JSON results"),
):
    """Compare all four methods on the seeded proposal pairs."""
    from .bench.pairset import DEFAULT_RUBRIC, PAPER_RUBRIC, Split, load_rubric
    from .bench.pairwise import load_pairs, run_pairwise
    from .bench.pairwise_metrics import write_results
    from .llm import MissingAPIKey, OfflineCacheMiss

    if split not in ("dev", "test"):
        raise typer.BadParameter("Choose dev or test.", param_hint="--split")
    checked_split = cast(Split, split)
    try:
        seed_values = tuple(int(seed.strip()) for seed in seeds.split(","))
    except ValueError as exc:
        raise typer.BadParameter("Use comma-separated integers, such as 0,1,2.",
                                 param_hint="--seeds") from exc
    root = SETTINGS.root / "benchmarks"
    os.environ.setdefault("CONDORIUM_CACHE", str(root / "cache"))
    os.environ.setdefault("CONDORIUM_RPM", "30")
    output = results_dir or root / "results"
    try:
        if limit is not None and pairs_count is not None:
            raise ValueError("Use --pairs or --limit, not both")
        live_remaining = None
        if ceiling := os.getenv("CONDORIUM_PAIRWISE_CACHE_ROW_CEILING"):
            rows = 0
            for cache_path in Path(os.environ["CONDORIUM_CACHE"]).resolve().glob("*.jsonl"):
                with cache_path.open("rb") as cache:
                    rows += sum(bool(line.strip()) for line in cache)
            live_remaining = max(0, int(ceiling) - rows)
        previous = output / f"{checked_split}.json"
        previous_report = json.loads(previous.read_text(encoding="utf-8")) if previous.is_file() else None
        pairs = load_pairs(root / "data", split=checked_split, limit=limit)
        rubric_ids = {pair["rubric"] for pair in pairs if pair["split"] == checked_split}
        rubrics = {name: load_rubric(root / f"rubrics/{name}.yaml")
                   for name in (DEFAULT_RUBRIC, PAPER_RUBRIC) if name in rubric_ids}
        report = run_pairwise(
            pairs, rubrics,
            split=checked_split, seeds=seed_values, methods=tuple(m.strip() for m in methods.split(",")),
            limit=limit, position_only=position_only, max_calls=max_calls,
            pair_count=pairs_count, max_live_calls=live_remaining,
            previous_report=previous_report,
        )
        write_results(report, output, iterations_path=root / "iterations.yaml")
    except (OSError, ValueError, OfflineCacheMiss, MissingAPIKey) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Wrote {len(report['decisions'])} decisions to {output / f'{split}.json'}. "
               f"Live calls: {report['live_calls']}; cache hits: {report['cache_hits']}.")
    if report["rate_limited"]:
        typer.echo("NIM returned HTTP 429 after retries. Saved partial results; try again "
                   "later with the same cache.", err=True)
        raise typer.Exit(75)
    elif report["limited_methods"]:
        if live_remaining is not None:
            message = "Call limit reached. Saved partial results without exceeding the live budget."
        else:
            message = ("Replayed cached decisions; remaining requests are not cached."
                       if max_calls == 0 else
                       "Call limit reached. Rerun with the same cache to finish.")
        typer.echo(message, err=True)


@app.command()
def pitch(eval_id: str):
    """Assemble the pitch pack from the stored evaluation (no new LLM calls)."""
    from .pitch import build_pitch

    _saved(eval_id)
    console.print(f"pitch pack: {build_pitch(eval_id)}")


@app.command()
def coach(dry_run: bool = typer.Option(False, "--dry-run",
                                       help="Show the proposals and diffs, apply nothing")):
    """Propose rubric diffs from measured errors. Human validates each one."""
    from . import coach as coach_mod

    proposals = coach_mod.propose()
    if not proposals:
        console.print("Not enough concordant error cases (minimum 3 per proposal). "
                      "Run `panel bench`, `panel bench --sycophancy` and `panel record` first.")
        return
    accepted = 0
    for p in proposals:
        console.print(Panel(
            f"[bold]{p['agent_file']}[/bold]\nMetric: {p.get('metric')}\n"
            f"Cases: {', '.join(p.get('case_ids', []))}\n{p.get('rationale', '')}",
            title="Coach proposal"))
        console.print(p["diff"])
        if dry_run:
            continue
        if Confirm.ask("Apply this diff?", default=False):
            if coach_mod.apply_proposal(p):
                accepted += 1
                console.print("[green]applied + journaled in agents/CHANGELOG.md[/green]")
            else:
                console.print("[yellow]not applied: the rule it quotes is no longer in the "
                              "file[/yellow]")
        else:
            console.print("[yellow]skipped[/yellow]")
    if dry_run:
        console.print(f"[dim]dry run: {len(proposals)} proposal(s) shown, none applied[/dim]")
    else:
        console.print(f"{accepted}/{len(proposals)} diffs applied.")


@app.command()
def record(eval_id: str, result: str = typer.Option(..., "--result", help='e.g. "2nd place"')):
    """Record the real-world outcome vs the committee's prediction."""
    from .record import record_result

    _saved(eval_id)
    outcome = record_result(eval_id, result)
    console.print(f"recorded: {outcome['verdict']} predicted, real result: {result}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
