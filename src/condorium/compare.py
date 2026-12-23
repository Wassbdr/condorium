"""Pairwise proposal comparison with checked evidence and vote aggregation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import asdict, dataclass, field, replace
from threading import Lock
from typing import Literal, cast

from .config import DEFAULT_MODEL
from .llm import complete_text, parse_json, usage_meter
from .prompts import load_prompt, render
from .rubric import Item, RubricData, Side, opposite

MODEL = DEFAULT_MODEL
TEMPERATURE = 0.7
MAX_TOKENS = 384
ROLES = ("judge", "skeptic", "scientist")
# the title of a text that has none: it must not tell the order the texts were given in
NEUTRAL_TITLE = "Untitled"
PROTOCOL = "v4"
_FOLDER = "committee/pairwise"
_MAX_REQUIREMENTS = 5
Winner = Literal["a", "b", "tie"]


@dataclass(frozen=True)
class Evidence:
    """A quote verified against the proposal it cites."""

    proposal: Side
    quote: str


@dataclass(frozen=True)
class Violation:
    """A reported violation with both quotes checked against their sources."""

    proposal: Side
    requirement_quote: str
    proposal_quote: str
    reason: str


@dataclass
class Review:
    """One role's scores, preference, and checked evidence."""

    role: str
    preferred: Winner | None
    confidence: int | None
    scores: dict[Side, dict[str, int]]
    evidence: list[Evidence] = field(default_factory=list)
    dropped: int = 0
    parse_failure: str | None = None
    violations: list[Violation] = field(default_factory=list)
    violations_dropped: int = 0


@dataclass
class Comparison:
    """The winning side, blind reviews, debate reviews, and token usage."""

    winner: Winner | None
    initial: list[Review]
    debate: list[Review]
    usage: dict
    requirements: tuple[str, ...] = ()
    extraction_failure: str | None = None
    extraction_tokens: int = 0
    # reviewers whose vote or checked violation can carry the verdict
    usable_reviewers: int = len(ROLES)

    @property
    def dropped(self) -> int:
        return sum(review.dropped for review in self.initial + self.debate)

    @property
    def abstains(self) -> int:
        return sum(review.preferred is None for review in self.initial + self.debate)

    @property
    def violations_kept(self) -> int:
        return sum(len(review.violations) for review in self.initial + self.debate)

    @property
    def violations_dropped(self) -> int:
        return sum(review.violations_dropped for review in self.initial + self.debate)


def sample_seed(seed: int, method: str, variant_id: str, call_index: int) -> int:
    raw = json.dumps([seed, method, variant_id, call_index], separators=(",", ":"))
    return int.from_bytes(hashlib.sha256(raw.encode()).digest()[:4], "big") & 0x7FFFFFFF


def proposal_input(a: Item, b: Item, rubric: RubricData) -> str:
    return render(load_prompt("system/pairwise_input.md").body, rubric_name=rubric["name"],
                  criteria=json.dumps(rubric["criteria"], ensure_ascii=False),
                  a_title=a["title"], a_text=a["text"], b_title=b["title"], b_text=b["text"])


def _committee_input(a: Item, b: Item, rubric: RubricData, brief: str) -> str:
    a_parts, b_parts = (item["text"].split("\n\n") for item in (a, b))
    shared = 0
    for first, second in zip(a_parts, b_parts, strict=False):
        if first != second:
            break
        shared += 1
    input_a: Item = {"title": a["title"], "text": "\n\n".join(a_parts[shared:])}
    input_b: Item = {"title": b["title"], "text": "\n\n".join(b_parts[shared:])}
    context = "\n\n".join(dict.fromkeys(part for part in (brief.strip(), *a_parts[:shared])
                                      if part))
    proposals = proposal_input(input_a, input_b, rubric)
    if context:
        header = render(load_prompt("committee/pairwise/brief.md").body, brief=context)
        return f"{header}\n\n{proposals}"
    return proposals


def _problem_brief(a: Item, b: Item, brief: str) -> str:
    if brief.strip():
        return brief.strip()
    first_a, first_b = (_quote(item["text"].split("\n\n", 1)[0]) for item in (a, b))
    if first_a == first_b and a["text"] != b["text"]:
        return first_a
    return ""


def _criteria(rubric: RubricData) -> str:
    return "\n".join(f"{c['name']}: {c['description']}" for c in rubric["criteria"])


@dataclass(frozen=True)
class Requirement:
    quote: str
    kind: Literal["max", "min", "rule"]
    limit: int | float | None
    unit: str


@dataclass(frozen=True)
class Requirements:
    items: tuple[Requirement, ...] = ()
    parse_failure: str | None = None


_NUMBER = re.compile(r"(?<![\w.])[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?!\w|[.,]\d)")


def _states(quote: str, number: int | float) -> bool:
    """Whether this number is written in the quote."""
    tokens = (match[0].replace(",", "") for match in _NUMBER.finditer(quote))
    return any(number == (float(token) if "." in token else int(token)) for token in tokens)


def _number(value: object) -> int | float | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return None


def _digit_int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value):
        return int(value)
    return None


def _requirement(row: object, brief: str) -> Requirement | None:
    if not isinstance(row, dict) or not (quote := _quote(row.get("quote"))) or quote not in brief:
        return None
    kind, limit, unit = row.get("kind"), row.get("limit"), row.get("unit")
    if not isinstance(unit, str) or "limit" not in row:
        return None
    if kind == "rule" and limit is None:
        return Requirement(quote, kind, None, unit)
    if kind not in ("max", "min") or (number := _number(limit)) is None:
        return None
    return Requirement(quote, kind, number, unit) if _states(quote, number) else None


def _extract(brief: str, criteria: str, model: str) -> Requirements:
    if not brief:
        return Requirements()
    user = render(load_prompt(f"{_FOLDER}/requirements_input.md").body, brief=brief,
                  criteria=criteria)
    raw = complete_text(load_prompt(f"{_FOLDER}/requirements.md").body, user, model=model,
                        seed=0, temperature=0, max_tokens=240, max_retries=0, num_retries=0)
    try:
        values = parse_json(raw)
    except ValueError:
        return Requirements(parse_failure=raw)
    if not isinstance(values, list):
        return Requirements(parse_failure=raw)
    items: dict[str, Requirement] = {}
    for value in values:
        if requirement := _requirement(value, _quote(brief)):
            items.setdefault(requirement.quote, requirement)
    return Requirements(tuple(items.values())[:_MAX_REQUIREMENTS])


class RequirementCache:
    """Share identical extractions across simultaneous comparisons in one run."""

    def __init__(self) -> None:
        self._pending: dict[tuple[str, str, str], Future[Requirements]] = {}
        self._lock = Lock()

    def get(self, brief: str, criteria: str, model: str) -> Requirements:
        key = brief, criteria, model
        with self._lock:
            future = self._pending.get(key)
            if future is None:
                future = Future()
                self._pending[key] = future
                owner = True
            else:
                owner = False
        if owner:
            try:
                future.set_result(_extract(*key))
            except BaseException as exc:
                future.set_exception(exc)
        return future.result()


def majority(votes: Iterable[Winner | None], *, include_abstentions: bool = False) -> Winner | None:
    counts = Counter(votes)
    abstentions = counts.pop(None, 0)
    total = counts.total() + (abstentions if include_abstentions else 0)
    for vote, count in counts.items():
        if count * 2 > total:
            return vote
    return None


def _preference(value: object) -> Winner | None:
    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("a", "b", "tie"):
            return cast(Winner, value)
    return None


def _rating(value: object) -> int | None:
    return value if type(value) is int and 1 <= value <= 5 else None


_ESCAPE = re.compile(r'\\(?:\\|u[0-9a-fA-F]{4}|[A-Za-z]+|.)')


def _escape_latex(text: str) -> str:
    def escape(match: re.Match[str]) -> str:
        token = match[0]
        if len(token) == 6 and token.startswith("\\u"):
            return token
        return token if token in {"\\\\", '\\"', "\\/", "\\b", "\\f", "\\n", "\\r", "\\t"} else (
            "\\" + token
        )

    return _ESCAPE.sub(escape, text)


def _flatten_review(data: dict) -> dict:
    if "scores" in data and data.keys() <= {"scores", "checks"}:
        fields = data["scores"]
        required = {"a", "b", "preferred", "confidence", "evidence"}
        if isinstance(fields, dict) and required <= fields.keys() <= required | {
            "checks", "requirements", "violations",
        } and not ("checks" in data and "checks" in fields):
            return {**data, "scores": {"a": fields["a"], "b": fields["b"]},
                    **{key: value for key, value in fields.items() if key not in ("a", "b")}}
    return data


def _recover_review(text: str, *, edits: int = 2) -> dict | None:
    decoder = json.JSONDecoder()
    try:
        data, _ = decoder.raw_decode(text)
    except json.JSONDecodeError as exc:
        if exc.msg == "Invalid \\escape":
            text = _escape_latex(text)
            try:
                data, _ = decoder.raw_decode(text)
            except json.JSONDecodeError as repaired_error:
                exc = repaired_error
            else:
                return data if isinstance(data, dict) else None
        if exc.msg != "Expecting ',' delimiter" or text[exc.pos:exc.pos + 1] != "}":
            return None
        prefix, suffix = text[:exc.pos], text[exc.pos + 1:]
        if edits and '"checks"' in prefix:
            if suffix.lstrip().startswith((",", "]")):
                fixed = prefix + "]" + suffix
            else:
                fixed = prefix + "]}" + suffix
            if (recovered := _recover_review(fixed, edits=edits - 1)) is not None:
                return recovered
        if not suffix.lstrip().startswith(","):
            for closer in ("]}", "]]}", "]}}", "]]}}"):
                try:
                    data = decoder.decode(prefix + closer)
                except json.JSONDecodeError:
                    continue
                if isinstance(data, dict) and next(
                    reversed(_flatten_review(data)), None,
                ) in {"checks", "evidence"}:
                    return data
        return None
    return data if isinstance(data, dict) else None


def _recover_score_boundary(text: str) -> dict | None:
    start = re.match(r'\{\s*"scores"\s*:\s*\{\s*', text)
    if start is None:
        return None
    decoder = json.JSONDecoder()
    pos = start.end()
    sides = set()
    for index in range(2):
        field = re.match(r'"([ab])"\s*:\s*', text[pos:])
        if field is None:
            return None
        sides.add(field[1])
        try:
            values, pos = decoder.raw_decode(text, pos + field.end())
        except json.JSONDecodeError:
            return None
        if not isinstance(values, list):
            return None
        if index == 0:
            comma = re.match(r'\s*,\s*', text[pos:])
            if comma is None:
                return None
            pos += comma.end()
    if sides == {"a", "b"} and re.match(r'\s*,\s*"preferred"\s*:', text[pos:]):
        return _recover_review(text[:pos] + "}" + text[pos:])
    return None


def _recover_checks_boundary(text: str) -> dict | None:
    start = re.match(r'\{\s*"checks"\s*:\s*\[\s*', text)
    if start is None:
        return None
    decoder = json.JSONDecoder()
    checks = []
    pos = start.end()
    while True:
        try:
            entry, end = decoder.raw_decode(text, pos)
        except json.JSONDecodeError:
            return None
        if not isinstance(entry, list):
            return None
        checks.append(entry)
        tail = text[end:].lstrip()
        lead = re.match(r'(?:[\]}]\s*)?,\s*(\{\s*)?(?="scores"\s*:)', tail)
        if lead:
            ballot = ("{" if lead[1] is None else lead[1]) + tail[lead.end():]
            recovered = _recover_review(ballot) or _recover_score_boundary(ballot)
            if recovered is not None and "checks" not in recovered:
                return {"checks": checks, **recovered}
            return None
        if not tail.startswith(","):
            return None
        pos = end + len(text[end:]) - len(tail[1:].lstrip())


def _review_json(raw: str) -> dict:
    try:
        data = parse_json(raw)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return _flatten_review(data)

    text = raw.strip()
    leading = text
    if leading.startswith("```"):
        leading = leading[3:].removeprefix("json").lstrip()
    original = _recover_review(leading)
    if original is not None and "preferred" in _flatten_review(original):
        return _flatten_review(original)
    for repair in (_recover_checks_boundary, _recover_score_boundary):
        if (data := repair(leading)) is not None:
            return _flatten_review(data)
    if original is not None:
        return _flatten_review(original)

    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        prefix, suffix = text[:exc.pos].rstrip(), text[exc.pos:].lstrip()
        if not prefix.startswith(suffix) and not (
            suffix[:1].isalpha() and "\n\n" in text[:exc.pos][-4:]
        ):
            return {}
        try:
            envelope = json.loads(prefix + "}")
        except json.JSONDecodeError:
            return {}
        if isinstance(envelope, dict) and (result := _flatten_review(envelope)) is not envelope:
            return result
    return {}


def _quote(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _is_reason(quote: str) -> bool:
    """A letter or a short word such as "the" is found in any text: it supports nothing."""
    return len(quote) > 3 or any(c.isdigit() for c in quote)


def _violation_sides(review: Review) -> frozenset[Side]:
    return frozenset(v.proposal for v in review.violations)


def _order_key(item: Item) -> tuple[bytes, str, str]:
    return hashlib.sha256(_quote(item["text"]).encode()).digest(), item["text"], item["title"]


def _swap_winner(winner: Winner | None) -> Winner | None:
    if winner == "a" or winner == "b":
        return opposite(winner)
    return winner


def _swap_review(review: Review) -> Review:
    return replace(
        review,
        preferred=_swap_winner(review.preferred),
        scores={opposite(side): values for side, values in review.scores.items()},
        evidence=[replace(e, proposal=opposite(e.proposal)) for e in review.evidence],
        violations=[replace(v, proposal=opposite(v.proposal)) for v in review.violations],
    )


def _normalize(role: str, raw: str, a: Item, b: Item, rubric: RubricData,
               requirements: tuple[Requirement, ...] = (), initial: Review | None = None) -> Review:
    data = _review_json(raw)
    preference = _preference(data.get("preferred"))
    texts = {side: tuple(" ".join(part.split()) for part in (item["title"], item["text"])
                         if part != NEUTRAL_TITLE)
             for side, item in (("a", a), ("b", b))}
    evidence = []
    dropped = 0
    raw_quotes = data.get("evidence")
    if isinstance(raw_quotes, list):
        for entry in raw_quotes:
            cited_side = _preference(entry.get("proposal")) if isinstance(entry, dict) else None
            quote = _quote(entry.get("quote")) if isinstance(entry, dict) else ""
            if (cited_side in ("a", "b") and _is_reason(quote)
                    and any(quote in text for text in texts[cited_side])):
                evidence.append(Evidence(cast(Side, cited_side), quote))
            else:
                dropped += 1

    violations: list[Violation] = []
    violations_dropped = 0
    checks = data.get("checks")
    seen = set()
    if initial is None and isinstance(checks, list):
        for entry in checks:
            if isinstance(entry, list) and len(entry) == 5:
                raw_index, side, result, quote, reason = entry
                index = _digit_int(raw_index)
                requirement = (requirements[index]
                               if index is not None and 0 <= index < len(requirements) else None)
                proposed = _quote(quote)
                status = None
                if requirement is not None:
                    if requirement.kind == "rule":
                        status = _digit_int(result)
                    elif (value := _number(result)) is not None and requirement.limit is not None:
                        status = int(value <= requirement.limit if requirement.kind == "max"
                                     else value >= requirement.limit)
                if (requirement is not None and side in ("a", "b") and status in (0, 1)
                        and (index, side) not in seen and _is_reason(proposed)
                        and any(proposed in text for text in texts[side])):
                    seen.add((index, side))
                    if status == 0:
                        explanation = _quote(reason)
                        if requirement.limit is not None:
                            op = ">" if requirement.kind == "max" else "<"
                            explanation = f"{result} {op} {requirement.limit} {requirement.unit}".strip()
                            if not _states(proposed, result):
                                explanation += "; the reviewer computed this number, not checked"
                        violations.append(Violation(side, requirement.quote, proposed, explanation))
                    continue
                if status == 1:
                    continue
            violations_dropped += 1
    if isinstance(unlisted := data.get("violations"), list):
        violations_dropped += len(unlisted)

    scores: dict[Side, dict[str, int]] = {}
    raw_scores = data.get("scores")
    sides: tuple[Side, Side] = ("a", "b")
    if initial is not None:
        scores = initial.scores
    else:
        names = [criterion["name"] for criterion in rubric["criteria"]]
        for side in sides:
            values = raw_scores.get(side) if isinstance(raw_scores, dict) else None
            if isinstance(values, list):
                values = dict(zip(names, values, strict=False))
            scores[side] = {
                name: value for name in names if isinstance(values, dict)
                if (value := _rating(values.get(name))) is not None
            }
    confidence = _rating(data.get("confidence"))
    failed = (preference is None or confidence is None or not isinstance(raw_quotes, list)
              or any(len(values) != len(rubric["criteria"]) for values in scores.values()))
    enforced = violations if initial is None else initial.violations
    if (preference == "a" or preference == "b") and {v.proposal for v in enforced} == {preference}:
        preference = opposite(preference)
    return Review(role, preference if evidence else None, confidence, scores, evidence,
                  dropped, raw if failed else None, violations, violations_dropped)


def compare(
    a: Item,
    b: Item,
    rubric: RubricData,
    *,
    model: str = MODEL,
    temperature: float = TEMPERATURE,
    seed: int = 0,
    variant_id: str = "",
    brief: str = "",
    requirement_cache: RequirementCache | None = None,
) -> Comparison:
    """Compare in content order, then translate each result into the caller's slots."""
    folder = _FOLDER
    caller_swapped = _order_key(b) < _order_key(a)
    if caller_swapped:
        a, b = b, a
    orders = ((a, b), (b, a))
    proposals = [_committee_input(first, second, rubric, brief) for first, second in orders]
    contract = load_prompt(f"{folder}/_contract.md").body
    criteria = _criteria(rubric)

    def assess(role: str, index: int, system: str, user: str, max_tokens: int,
               reversed_order: bool, initial: Review | None = None) -> Review:
        review_seed = sample_seed(seed, "committee", variant_id, index)
        raw = complete_text(system, user, model=model, temperature=temperature,
                            seed=review_seed, max_tokens=max_tokens, max_retries=0, num_retries=0)
        first, second = orders[reversed_order]
        review = _normalize(role, raw, first, second, rubric, requirements.items, initial)
        if review.parse_failure is not None:
            review = replace(review, preferred=None)
        return _swap_review(review) if reversed_order else review

    def quote_data(review: Review) -> str:
        return json.dumps({"evidence": [asdict(e) for e in review.evidence],
                           "violations": [asdict(v) for v in review.violations]}, separators=(",", ":"))

    with usage_meter(scoped=True) as usage, ThreadPoolExecutor(max_workers=len(ROLES)) as pool:
        with usage_meter(scoped=True) as extraction:
            requirements = (requirement_cache or RequirementCache()).get(
                _problem_brief(a, b, brief), criteria, model,
            )
        max_tokens = 172
        if requirements.items:
            contract += "\n" + load_prompt(f"{folder}/checks.md").body
            checks = render(load_prompt(f"{folder}/checks_input.md").body,
                            requirements=json.dumps([asdict(r) for r in requirements.items],
                                                    ensure_ascii=False, separators=(",", ":")))
            proposals = [f"{proposals_text}\n\n{checks}" for proposals_text in proposals]
            max_tokens = min(480, 200 + 60 * len(requirements.items))
        initial = [pool.submit(copy_context().run, assess, role, index,
                               load_prompt(f"{folder}/{role}.md").body + "\n" + contract,
                               proposals[role == "scientist"], max_tokens, role == "scientist")
                   for index, role in enumerate(ROLES)]
        reviews = [future.result() for future in initial]
        winner = majority(review.preferred for review in reviews)
        debate: list[Review] = []
        flagged = [_violation_sides(review) for review in reviews]
        sides = set().union(*flagged)
        veto = len(sides) == 1 and sum(bool(s) for s in flagged) >= 2
        first = next((r for r in reviews if r.preferred == "a"), None)
        second = next((r for r in reviews if r.preferred == "b"), None)
        if veto:
            winner = opposite(next(iter(sides)))
        elif winner is None and first is not None and second is not None:
            system = load_prompt(f"{folder}/debate.md").body
            template = load_prompt(f"{folder}/debate_input.md").body
            turns = []
            for index, (own, other) in enumerate(((first, second), (second, first)), len(ROLES)):
                reversed_order = index != len(ROLES)
                first_item, second_item = orders[reversed_order]
                if reversed_order:
                    own, other = _swap_review(own), _swap_review(other)
                user = render(template, criteria=criteria, a_title=first_item["title"],
                              b_title=second_item["title"], own_preference=own.preferred,
                              other_preference=other.preferred, own_quotes=quote_data(own),
                              other_quotes=quote_data(other))
                turns.append(pool.submit(copy_context().run, assess, own.role, index, system,
                                         user, 144, reversed_order, own))
            debate = [future.result() for future in turns]
            final = {review.role: review.preferred for review in reviews + debate}
            winner = majority(final.values())
        usable = {r.role: r.preferred for r in reviews + debate}
        usable_count = sum(vote is not None or (veto and bool(flags))
                           for vote, flags in zip(usable.values(), flagged, strict=True))
        if caller_swapped:
            winner = _swap_winner(winner)
            reviews = [_swap_review(review) for review in reviews]
            debate = [_swap_review(review) for review in debate]
        return Comparison((winner or "tie") if a != b else "tie",
                          reviews, debate, usage.as_dict(), tuple(r.quote for r in requirements.items),
                          requirements.parse_failure, extraction.total_tokens, usable_count)
