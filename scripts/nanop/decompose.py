"""Decomposition: one paragraph -> several assertions, each falsifiable on its own.

The topic's first requirement is 拆得细 ("split it fine"): a paragraph must not be
dropped into one `claim` field.  This module does the mechanical half -- split at
clause boundaries, find subject / relation / object, keep the conditions, collect
the numbers -- and reports where it is *not* confident.  The agent corrects; the
checker refuses the result if the split is still coarse or the evidence is missing.

Two rules learned the hard way (see references/method.md §6):

  * parenthesised spans are never split points -- a citation list contains ";"
    and "," and would otherwise shatter one sentence into four fragments;
  * a clause with no verb phrase produces no assertion.  Emitting it as
    "reports_value" with an empty object is how a candidate list becomes 85 %
    noise.  Fragments are counted, not exported.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import protect as P

# --------------------------------------------------------------------------- #
# controlled relation vocabulary
# --------------------------------------------------------------------------- #

RELATIONS: dict[str, str] = {
    "increases": "value increases / rises / reaches a higher value",
    "decreases": "value decreases / falls / drops",
    "correlates_with": "statistical association, no direction claimed",
    "causes": "causal claim",
    "enables": "makes something possible",
    "inhibits": "blocks or suppresses",
    "measures": "the study measured / quantified",
    "reports_value": "reports a number as a result",
    "outperforms": "better than a named comparator",
    "requires": "a precondition stated by the authors",
    "limited_to": "scope/range restriction stated by the authors",
    "contains": "composition / membership",
    "composed_of": "made of parts",
    "contradicts": "conflicts with a named prior result",
    "proposes": "introduces a method, model or dataset",
    "does_not_apply_to": "the authors state it does not hold / capture",
    "has_property": "a state or property is asserted (copular claim)",
}

# ordered: the more specific relations are tested first, because "improves ... by
# reducing ..." is a decrease inside an increase claim
VERB_MAP: list[tuple[str, str]] = [
    (r"\b(only (?:when|if)|limited to|restricted to)\b", "limited_to"),
    (r"\b(requir|depend|necessitat|need)\w*\b", "requires"),
    (r"\b(contradict|conflict|disagree|inconsistent with|unlike)\b", "contradicts"),
    (r"\b(outperform|better than|superior to|state-of-the-art)\b", "outperforms"),
    (r"\b(inhibit|block|prevent|imped|disrupt|suppress)\w*\b", "inhibits"),
    (r"\b(caus|lead to|led to|result in|give rise to|attribut)\w*\b", "causes"),
    (r"\b(decreas|reduc|fell|fall|drop|declin|lower|attenuat)\w*\b", "decreases"),
    (r"\b(increas|rose|rises|rise|rais|grew|grow|improv|boost)\w*\b", "increases"),
    (r"\b(correlat|associat|track)s?\b", "correlates_with"),
    (r"\b(enabl|allow|permit|facilitat)\w*\b", "enables"),
    (r"\b(measur|quantif|record|monitor|estimat|evaluat)\w*\b", "measures"),
    (r"\b(introduc|propos|present|design|develop|construct|build)s?\b", "proposes"),
    (r"\b(contain|compris|includ|consist)\w*\b", "contains"),
    (r"\b(composed of|made of|built from)\b", "composed_of"),
    (r"\b(found|find|show|showed|report|observ|demonstrat|reveal|indicat|"
     r"achiev|obtain|reach|yield)\w*\b", "reports_value"),
    # copular / state claims last, so "is designed to reduce" is still a decrease
    (r"\b(is|are|was|were|remains?|becomes?|stays?|tends?)\b", "has_property"),
]

# any of these means the clause carries a finite verb and can be an assertion
ANY_VERB = re.compile(
    r"\b(?:is|are|was|were|be|been|has|have|had|can|could|may|might|will|would|"
    r"should|must|does|do|did|remains?|becomes?|yield|reach|achiev\w*|"
    r"[a-z]+(?:s|ed))\b", re.I)

CONDITION_RX = [
    r"\bonly (?:when|if)\b", r"\bunder (?:the )?(?:assumption|condition)s?\b",
    r"\bprovided that\b", r"\bassuming\b", r"\bdepends? on\b",
    r"\bholding\b.{0,30}\bconstant\b", r"\bcontrolled for\b",
    r"\bin the (?:absence|presence) of\b", r"\bwithin\b.{0,25}\b(?:range|regime)\b",
    r"\bat (?:low|high|room|elevated|constant)\b", r"\bfor\b\s*\d+\s*[\w%]+",
    r"\bafter\b\s*\d+\s*[\w%]+", r"\bbetween\b.{0,30}\band\b",
    r"\bfrom\b.{0,20}\bto\b", r"\bwhen\b", r"\bif\b", r"\bwhere\b",
]

COORD_RX = re.compile(r",?\s+(?:and|but|while|whereas|although|yet)\s+", re.I)
PAREN_RX = re.compile(r"\([^()]*\)")
MAX_ASSERTION_CHARS = 320
MIN_ASSERTION_CHARS = 20
MIN_WORDS = 4


@dataclass
class Assertion:
    text: str
    subject: str
    relation: str
    obj: str
    unit_id: str
    page: int
    block_id: str
    section: str
    quote: str
    qualifiers: list[str] = field(default_factory=list)
    numbers: list[str] = field(default_factory=list)
    confidence_basis: str = ""
    status: str = "candidate"
    flags: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "text": self.text, "subject": self.subject, "relation": self.relation,
            "object": self.obj, "qualifiers": self.qualifiers, "numbers": self.numbers,
            "evidence": {"quote": self.quote, "unit_id": self.unit_id,
                         "page": self.page, "block_id": self.block_id,
                         "section": self.section},
            "confidence_basis": self.confidence_basis, "status": self.status,
            "flags": self.flags,
        }


# --------------------------------------------------------------------------- #
# splitting
# --------------------------------------------------------------------------- #

def _mask_parens(text: str) -> tuple[str, list[str]]:
    spans: list[str] = []

    def repl(m: re.Match) -> str:
        spans.append(m.group(0))
        return f"\x00{len(spans) - 1}\x00"

    return PAREN_RX.sub(repl, text), spans


def _unmask(text: str, spans: list[str]) -> str:
    for i, s in enumerate(spans):
        text = text.replace(f"\x00{i}\x00", s)
    return text


def _split_clauses(sentence: str) -> list[str]:
    masked, spans = _mask_parens(sentence)
    raw: list[str] = []
    for part in re.split(r";\s+", masked):
        pieces = COORD_RX.split(part)
        if len(pieces) == 1:
            raw.append(part)
            continue
        buf = pieces[0]
        for nxt in pieces[1:]:
            nxt_clean = nxt.strip()
            if len(nxt_clean.split()) >= MIN_WORDS and ANY_VERB.search(nxt_clean):
                raw.append(buf)
                buf = nxt_clean
            else:
                buf = f"{buf} and {nxt_clean}"
        raw.append(buf)
    out = []
    for r in raw:
        u = _unmask(r, spans).strip(" ,;:\x00")
        if len(u) >= MIN_ASSERTION_CHARS and not re.fullmatch(r"[\x00\d\s]*", u):
            out.append(u)
    return out


def _find_relation(text: str) -> tuple[str, str | None]:
    low = text.lower()
    for rx, rel in VERB_MAP:
        m = re.search(rx, low)
        if m:
            return rel, m.group(0)
    return "", None


def _split_subject_object(text: str, verb: str | None) -> tuple[str, str]:
    if not verb:
        return "", ""
    low = text.lower()
    idx = low.find(verb.lower())
    if idx <= 0:
        return "", ""
    subj = text[:idx].strip(" ,:;")
    obj = text[idx + len(verb):].strip(" ,:;")
    # "by 3 %" / "from 280 to 340 K" belong to the object, not to a new claim
    return subj, obj


def _qualifiers(text: str) -> list[str]:
    out: list[str] = []
    for rx in CONDITION_RX:
        for m in re.finditer(rx, text, re.I):
            frag = re.sub(r"\s+", " ", text[max(0, m.start() - 12): m.end() + 40]).strip()
            if frag and frag not in out:
                out.append(frag)
    return out[:4]


def _numbers(text: str) -> list[str]:
    return [P.norm_number(m.group(0)) for m in P.NUM.finditer(text or "")]


def decompose_unit(unit: dict, skipped: list[str] | None = None) -> list[Assertion]:
    """All assertions this unit can support; fragments are counted, not emitted."""
    out: list[Assertion] = []
    if (unit.get("role") or "") in ("heading", "title", "authors", "contact"):
        return out
    sentences = unit.get("sentences") or [unit.get("text") or ""]
    for sent in sentences:
        sent = (sent or "").strip()
        if len(sent) < MIN_ASSERTION_CHARS:
            continue
        for clause in _split_clauses(sent):
            rel, verb = _find_relation(clause)
            if not verb:
                if skipped is not None:
                    skipped.append(f"no_verb: {clause[:70]}")
                continue
            subj, obj = _split_subject_object(clause, verb)
            if not subj or not obj:
                if skipped is not None:
                    skipped.append(f"no_{'subject' if not subj else 'object'}: {clause[:70]}")
                continue
            flags: list[str] = []
            if len(clause) > MAX_ASSERTION_CHARS:
                flags.append("too_long")
            parts = COORD_RX.split(clause)
            if len(parts) > 1 and all(len(p.split()) >= MIN_WORDS and ANY_VERB.search(p)
                                      for p in parts[1:]):
                flags.append("possibly_compound")
            basis = ("direct: the sentence states it"
                     if rel in ("reports_value", "measures")
                     else f"direct: the sentence states a {rel.replace('_', ' ')} relation")
            out.append(Assertion(
                text=clause, subject=subj, relation=rel, obj=obj,
                unit_id=unit["unit_id"], page=unit["page"], block_id=unit["block_id"],
                section=unit.get("section") or "", quote=sent,
                qualifiers=_qualifiers(clause), numbers=_numbers(clause),
                confidence_basis=basis, flags=flags))
    return out


def decompose(units_doc: dict, sections: list[str] | None = None) -> dict[str, Any]:
    """Every candidate assertion in the document (or in the named sections)."""
    want = {s.lower() for s in (sections or [])}
    out: list[dict] = []
    skipped: list[str] = []
    for u in units_doc["units"]:
        if want and (u.get("section") or "").lower() not in want:
            continue
        for a in decompose_unit(u, skipped):
            out.append(a.as_dict())
    return {"assertions": out, "skipped": skipped}


def stats(assertions: list[dict], skipped: list[str] | None = None) -> dict[str, Any]:
    rels: dict[str, int] = {}
    for a in assertions:
        rels[a["relation"]] = rels.get(a["relation"], 0) + 1
    return {
        "assertions": len(assertions),
        "skipped_fragments": len(skipped or []),
        "with_qualifier": sum(1 for a in assertions if a["qualifiers"]),
        "with_number": sum(1 for a in assertions if a["numbers"]),
        "with_object": sum(1 for a in assertions if a.get("object")),
        "flagged": sum(1 for a in assertions if a["flags"]),
        "relations": dict(sorted(rels.items(), key=lambda kv: -kv[1])),
        "units": len({a["evidence"]["unit_id"] for a in assertions}),
    }
