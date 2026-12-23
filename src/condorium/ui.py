"""Small web UI: watch the committee deliberate, live or from a trace file.

`panel ui` (needs the `ui` extra). Live mode streams LangGraph node updates
as they land; the examples tab steps through a trace file (a recorded run or a
hand-written example) and needs no API key.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path

from .comparison import (
    Rubric,
    compare,
    comparison_error,
    comparison_model,
    default_rubric_path,
    format_comparison,
    size_warning,
)
from .config import SETTINGS
from .display import (
    believer_cap,
    debate_result,
    disagreement_note,
    format_score,
    trace_label,
)

LIVE_NOTE = "> **Live run**: every opinion below is being generated now by `{model}`."
ORDER = ("judge", "believer", "scientist_eval", "skeptic", "investor", "strategist", "jury")


def render(record: dict, note: str, status: str = "") -> str:
    """Markdown view of a (possibly partial) evaluation record."""
    idea = record.get("idea") or {}
    r1, r2 = record.get("round1") or {}, record.get("round2") or {}
    out = [note, "", f"## {idea.get('title') or 'Idea'}", "", idea.get("text", "")]
    if status:
        out += ["", f"*{status}*"]
    names = [n for n in ORDER if n in r1 or n in r2] + sorted(set(r1) | set(r2) - set(ORDER))
    if names:
        out += ["", "| agent | round 1 (blind) | round 2 (after deliberation) | view |",
                "|---|---|---|---|"]
        for n in names:
            o1, o2 = r1.get(n) or {}, r2.get(n) or {}
            s1 = format_score(o1.get("score")) if o1 else "…"
            s2 = format_score(o2.get("score")) if o2 else "…"
            if o2.get("capped"):
                s2 = f"**{o2['score']}** (capped from {o2.get('uncapped_score')})"
            view = (o2.get("verdict") or o1.get("verdict") or "").replace("|", "/")[:140]
            out.append(f"| {n} | {s1} | {s2} | {view} |")
    limit = believer_cap(record) if "believer" in r2 else None
    if limit is not None:
        b = r2["believer"]
        state = (f"asked {b.get('uncapped_score')} → **capped to {b['score']}**"
                 if b.get("capped") else f"{b.get('score')} is within the cap")
        out += ["", f"**Anti-sycophancy cap (code):** believer ≤ median(others' blind "
                    f"scores) + 3 = **{limit:g}**: {state}"]
    syn = record.get("synthesis") or {}
    if syn:
        out += ["", f"### Verdict: {syn.get('verdict', '?')}", "", syn.get("consensus", ""),
                "", "*No average is computed: disagreements are shown instead.*"]
        for d in syn.get("disagreements") or []:
            crit = ": **critical**" if d.get("critical") else ""
            out.append(f"- **{d.get('topic', '')}** ({', '.join(d.get('agents', []))}: "
                       f"{disagreement_note(record, d)}){crit}: {d.get('positions', '')}")
        if debate := debate_result(record):
            out.append(f"\n**Targeted debate:** {debate}")
        out += ["", f"**Next action:** {syn.get('action', '')}"]
    return "\n".join(out)


def trace_note(record: dict) -> str:
    label, detail = trace_label(record)
    return f"> **{label.capitalize()}**: {detail}."


def demo_traces() -> dict[str, Path]:
    """Recorded runs first, then the hand-written examples, told apart by name."""
    recorded = {p.stem: p for p in sorted(SETTINGS.demo_dir.glob("*.json"))}
    examples = {f"{p.stem} (illustrative)": p
                for p in sorted(SETTINGS.illustrative_dir.glob("*.json"))}
    return {**recorded, **examples}


def replay(trace: Path, pause: float = 0.6) -> Iterator[str]:
    """Show a trace in the order the graph produces its parts."""
    full = json.loads(Path(trace).read_text(encoding="utf-8"))
    rec: dict = {"idea": full.get("idea", {}), "round1": {}, "round2": {}}
    note = trace_note(full)
    yield render(rec, note, "intake…")
    for stage in ("round1", "round2"):
        for name in [n for n in ORDER if n in full.get(stage, {})]:
            time.sleep(pause)
            rec[stage][name] = full[stage][name]
            yield render(rec, note, f"{stage.replace('round', 'round ')}: {name}")
    time.sleep(pause)
    rec["synthesis"] = full.get("synthesis") or {}
    rec["debate"] = full.get("debate") or {}
    yield render(rec, note, "end of trace")


def live(title: str, text: str, mode: str = "general") -> Iterator[str]:
    """Run the evaluation subgraph and yield a view after every node."""
    from .graph.evaluation import compile_evaluation_graph

    rec: dict = {"idea": {"title": title, "text": text}, "round1": {}, "round2": {}}
    note = LIVE_NOTE.format(model=SETTINGS.model)
    yield render(rec, note, "intake…")
    app = compile_evaluation_graph(mode)
    initial = {"idea": {"id": "ui", "title": title, "text": text, "provenance": "user"},
               "mode": mode, "interactive": False, "no_persist": True}
    for update in app.stream(initial, stream_mode="updates"):
        for node, delta in update.items():
            for key, value in (delta or {}).items():
                if key in ("round1", "round2"):
                    rec[key].update(value)
                elif key in ("synthesis", "debate", "intake"):
                    rec[key] = value
            yield render(rec, note, f"{node} done")
    yield render(rec, note, "evaluation finished")


def run_comparison(a: str, b: str, rubric_text: str, brief: str = "") -> str:
    model = comparison_model()
    try:
        criteria = Rubric.from_yaml(rubric_text)
        output = format_comparison(compare(a, b, criteria, model=model, brief=brief))
        warning = size_warning(a, b, brief)
        return f"{warning}\n\n{output}" if warning else output
    except Exception as exc:
        error = comparison_error(exc, model)
        if error is None:
            raise
        return f"Error: {error}"


def build_app():
    import gradio as gr  # type: ignore[import-not-found]

    traces = demo_traces()
    with gr.Blocks(title="Condorium: choose between written proposals") as app:
        gr.Markdown("# Condorium\nChoose between written proposals with your own criteria, and "
                    "check every reason in the text (Compare tab). The other tabs show the "
                    "second mode, which criticises one idea in two rounds.")
        with gr.Tab("Examples (no key)"):
            choice = gr.Dropdown(list(traces), value=next(iter(traces), None),
                                 label="Trace")
            play = gr.Button("Play deliberation", variant="primary")
            replay_out = gr.Markdown("Pick a trace and press play. No model is called.")
            play.click(lambda name: (yield from replay(traces[name])), choice, replay_out)
        with gr.Tab("Live"):
            gr.Markdown(f"Model: `{SETTINGS.model}` (set `CONDORIUM_MODEL` and the provider "
                        "key, e.g. `ANTHROPIC_API_KEY` or `NVIDIA_NIM_API_KEY`).")
            title = gr.Textbox(label="Title", value="Compost Courier")
            text = gr.Textbox(label="Idea", lines=4, value=(
                "Restaurants hand food scraps to community gardens; a driver app batches "
                "pickups by street and gardens confirm each delivery with a photo."))
            mode = gr.Radio(["general", "hackathon"], value="general", label="Mode")
            go = gr.Button("Evaluate live", variant="primary")
            live_out = gr.Markdown()

            def run_live(t, x, m):
                try:
                    yield from live(t, x, m)
                except Exception as exc:  # surface provider/key errors in the page
                    message = comparison_error(exc, SETTINGS.model) or type(exc).__name__
                    yield f"**Live run failed:** {message}"

            go.click(run_live, [title, text, mode], live_out)
        with gr.Tab("Compare"):
            first = gr.Textbox(label="Proposal A", lines=5)
            second = gr.Textbox(label="Proposal B", lines=5)
            brief = gr.Textbox(label="Shared problem or constraints (optional)", lines=2)
            rubric = gr.Code(label="Rubric", language="yaml", interactive=True,
                             value=default_rubric_path().read_text(encoding="utf-8"))
            compare_button = gr.Button("Compare proposals", variant="primary")
            result = gr.Textbox(label="Comparison result", lines=12, interactive=False)
            compare_button.click(run_comparison, [first, second, rubric, brief], result)
    return app
