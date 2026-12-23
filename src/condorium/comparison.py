"""Public helpers for comparing two items against a custom rubric."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

from .compare import (
    MODEL,
    NEUTRAL_TITLE,
    ROLES,
    TEMPERATURE,
    Comparison,
    Evidence,
    Review,
    Violation,
    Winner,
)
from .compare import compare as _compare
from .config import SETTINGS
from .llm import (
    CallBudgetExceeded,
    MissingAPIKey,
    OfflineCacheMiss,
    UnreadableReply,
    is_rate_limit,
)
from .rubric import Criterion, Item, Rubric, _line, _mapping, default_rubric_path

__all__ = ["Comparison", "Criterion", "Evidence", "Item", "Review", "Rubric", "Violation",
           "Winner", "compare", "default_rubric_path"]

# above this, a small model refuses the request and a paid one costs noticeably more
HUGE_WORDS = 20_000


def size_warning(*texts: str) -> str | None:
    """A line to print before sending texts this long, or None."""
    words = sum(len(text.split()) for text in texts)
    if words <= HUGE_WORDS:
        return None
    return (f"Warning: {words:,} words to send in each request. A model with a small context "
            "will refuse them, and a paid one bills them every time.")


class BinaryFile(ValueError):
    """A file that holds something other than text."""


def read_text_file(path: Path, label: str) -> str:
    try:
        data = path.read_bytes()
        # PDF and zip (DOCX, ODT) signatures: such a file can still decode as text
        if data.startswith((b"%PDF", b"PK\x03\x04")) or b"\0" in data:
            raise BinaryFile(f"{label} {path} is not a text file. Convert it to plain text first "
                             "(PDF and DOCX are not read).")
        return data.decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Cannot read {label} {path}. Supply a readable UTF-8 file.") from exc


def comparison_model(model: str | None = None) -> str:
    return model or os.environ.get("CONDORIUM_MODEL") or MODEL


def compare(
    a: Item | str,
    b: Item | str,
    rubric: Rubric,
    *,
    model: str | None = None,
    temperature: float = TEMPERATURE,
    seed: int = 0,
    variant_id: str = "",
    brief: str = "",
) -> Comparison:
    """Compare two items with checked evidence and return the verdict and reviews.

    An item can be plain text or a mapping with a title and text. Set
    CONDORIUM_CACHE and CONDORIUM_OFFLINE to replay recorded requests.
    The comparison includes the winner, blind reviews, debate reviews, and
    token usage. A review records a role's preference and checked evidence.
    The winner is None when no reviewer gave a usable vote.
    Pass a shared problem statement or hard constraints in `brief` when they
    are not already present in both items or the rubric. Two items with the
    same text raise ValueError before any model call.
    """
    first, second = item_from_value(a, "A"), item_from_value(b, "B")
    check_different(first, second)
    result = _compare(first, second, rubric.data(),
                      model=comparison_model(model), temperature=temperature, seed=seed,
                      variant_id=variant_id, brief=brief)
    return result if result.usable_reviewers else replace(result, winner=None)


def item_from_value(value: object, label: str) -> Item:
    if isinstance(value, str):
        value = {"title": NEUTRAL_TITLE, "text": value}
    field = f"Item {label}"
    entry = _mapping(value, {"title", "text"}, field)
    text = entry["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{field} is empty: give it some text.")
    return {"title": _line(entry["title"], f"{field}.title"), "text": text}


def check_different(a: Item, b: Item) -> None:
    if a["text"].split() == b["text"].split():
        raise ValueError("The two proposals have the same text: there is nothing to compare.")


def comparison_error(exc: Exception, model: str) -> str | None:
    if isinstance(exc, OfflineCacheMiss):
        return (f"Offline cache miss for {model}. Set CONDORIUM_CACHE to a directory with a "
                f"matching response, or unset CONDORIUM_OFFLINE and set {_provider_key(model)}.")
    if isinstance(exc, CallBudgetExceeded):
        return (f"{exc}. Set a higher limit to continue; with CONDORIUM_CACHE set, finished "
                "calls are not sent again.")
    if isinstance(exc, UnreadableReply):
        return (f"{model} gave a reply that is not the JSON asked for, twice. Run again, "
                "or use a larger model.")
    if isinstance(exc, (ValueError, MissingAPIKey)):
        return str(exc)
    kind = type(exc).__name__
    status = getattr(exc, "status_code", None)
    provider_error = kind in {"OpenAIError", "BadRequestError", "APIError"} or (
        type(exc).__module__.startswith(("litellm.", "openai.", "anthropic."))
    )
    detail = str(exc).lower() if provider_error else ""
    if (status in (401, 403) or kind in {"AuthenticationError", "PermissionDeniedError"}
            or "api key" in detail or "api_key" in detail):
        return f"Authentication failed for {model}. Set or check {_provider_key(model)}, then retry."
    if is_rate_limit(exc):
        return f"{model} is rate limited. Wait and retry with the same CONDORIUM_CACHE."
    if kind in {"Timeout", "APITimeoutError"}:
        return (f"{model} did not reply in time. Set CONDORIUM_LLM_TIMEOUT to more than "
                f"{SETTINGS.llm_timeout} seconds, then retry.")
    if kind == "ContextWindowExceededError" or any(
            words in detail for words in ("context length", "context window", "context size")):
        return (f"The text is too long for {model}. Shorten it, or use a model with a larger "
                "context.")
    if "connection refused" in detail or "connection error" in detail:
        return (f"Cannot reach {model}: no server answered. Start the local server or check "
                "its address and your network.")
    if provider_error:
        code = f" (HTTP {status})" if isinstance(status, int) else ""
        return f"Request to {model} failed{code}. Check the model ID and provider configuration."
    return None


def _provider_key(model: str) -> str:
    provider = model.split("/", 1)[0].lower() if "/" in model else "openai"
    keys = {
        "nvidia_nim": "NVIDIA_NIM_API_KEY or NIM_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
        "gemini": "GEMINI_API_KEY",
    }
    return keys.get(provider, "the provider's API key environment variable")


NO_REVIEW = (f"no usable review: none of the {len(ROLES)} reviewers gave a vote backed by a "
             "quote from the texts. Try again, or use a larger model.")


def few_reviewers(result: Comparison) -> str:
    """A note to put next to a verdict that rests on a single reviewer."""
    if result.usable_reviewers != 1:
        return ""
    return f" (only 1 of {len(ROLES)} reviewers gave a usable vote)"


def _score_lines(reviews: list[Review]) -> list[str]:
    """One line per criterion: what each reviewer gave to A and to B, "-" when it gave none."""
    names = dict.fromkeys(name for review in reviews for scores in review.scores.values()
                          for name in scores)
    if not names:
        return []
    roles = ", ".join(review.role for review in reviews)
    lines = ["", f"Scores out of 5, Proposal A/Proposal B, by {roles}"]
    for name in names:
        cells = []
        for review in reviews:
            a, b = (review.scores.get("a", {}).get(name), review.scores.get("b", {}).get(name))
            cells.append("-" if a is None and b is None else
                         f"{'-' if a is None else a}/{'-' if b is None else b}")
        lines.append(f"  {name}: {', '.join(cells)}")
    return lines


def format_comparison(result: Comparison) -> str:
    if result.winner is None:
        return f"Error: {NO_REVIEW}"
    winner = {"a": "Proposal A", "b": "Proposal B", "tie": "Tie"}[result.winner]
    lines = [f"Winner: {winner}{few_reviewers(result)}", f"Debate: {'yes' if result.debate else 'no'}"]
    for label, reviews in (("Blind votes", result.initial), ("Debate votes", result.debate)):
        if reviews:
            lines.extend(("", label))
            for review in reviews:
                lines.append(f"  {review.role}: {review.preferred or 'abstain'}")
                for evidence in review.evidence:
                    lines.append(f'    Proposal {evidence.proposal.upper()}: "{evidence.quote}"')
                for violation in review.violations:
                    lines.append(f'    Proposal {violation.proposal.upper()} violation: '
                                 f'"{violation.requirement_quote}" vs "{violation.proposal_quote}" '
                                 f'({violation.reason})')
    lines.extend(_score_lines(result.initial))
    usage = result.usage
    estimated = " (estimated)" if usage.get("estimated") else ""
    lines.extend(("", f"Model calls: {usage.get('calls', 0)}, tokens: "
                      f"{usage.get('total_tokens', 0):,}{estimated}"))
    return "\n".join(lines)
