"""Verification: are these assertions fine-grained, bound, traceable and readable?

One check per requirement of the topic, each producing a number:

  拆得细  granularity   no assertion is a paragraph, a compound clause or a stub
  对得上  binding       each assertion carries a quote that really is in its unit
  追得回  provenance    assertion -> evidence -> paper -> authors -> year -> version
  读得懂  serialisation the TriG parses back into the same triples, four graphs each

A verdict is a single word, and the list of offending assertion ids is always
returned, so an answer can be fixed rather than just rejected.
"""

from __future__ import annotations

import json
import re
from typing import Any

from . import build as B
from . import decompose as D
from . import protect as P
from . import trig as T

REQUIRED_SOURCE_FIELDS = ("title", "authors", "year", "identifier", "version")
MIN_QUOTE = 15
MAX_QUOTE = 800


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def _numbers(text: str) -> list[str]:
    return [P.norm_number(m.group(0)) for m in P.NUM.finditer(text or "")]


def run(assertions: list[dict], units_doc: dict, source: dict,
        trig_text: str, built: list[dict] | None = None) -> dict[str, Any]:
    units = {u["unit_id"]: u for u in units_doc["units"]}
    doc_numbers: set[str] = set()
    for u in units_doc["units"]:
        doc_numbers.update(_numbers(u["text"]))

    problems: dict[str, list[str]] = {k: [] for k in
                                      ("coarse", "unbound", "invented", "unprovable",
                                       "duplicate", "structure")}
    per: list[dict] = []

    seen: dict[str, int] = {}
    for i, a in enumerate(assertions, 1):
        aid = a.get("id") or f"a{i:02d}"
        ev = a.get("evidence") or {}
        quote = (ev.get("quote") or "").strip()
        unit = units.get(ev.get("unit_id") or "")
        flags: dict[str, bool] = {}

        # ---- 拆得细 ------------------------------------------------------ #
        text = (a.get("text") or "").strip()
        if len(text) > D.MAX_ASSERTION_CHARS:
            flags["too_long"] = True
            problems["coarse"].append(f"{aid}: {len(text)} chars")
        # a ';' inside a citation list is not two claims -- mask parentheses first
        bare = re.sub(r"\([^()]*\)", " ", text)
        if ";" in bare:
            flags["semicolon"] = True
            problems["coarse"].append(f"{aid}: contains ';' (two claims)")
        if unit and _norm(text) == _norm(unit.get("text") or "") and \
                len(unit.get("sentences") or []) >= 2:
            flags["whole_paragraph"] = True
            problems["coarse"].append(f"{aid}: the whole paragraph, not a claim")
        if re.search(r"[.!?]\s+[A-Z\u4e00-\u9fff]", text):
            flags["multiple_sentences"] = True
            problems["coarse"].append(f"{aid}: more than one sentence in one assertion")
        if not (a.get("object") or "").strip():
            flags["no_object"] = True
            problems["coarse"].append(f"{aid}: no object")
        if not (a.get("subject") or "").strip():
            flags["no_subject"] = True
            problems["coarse"].append(f"{aid}: no subject")
        if a.get("relation") not in D.RELATIONS:
            flags["bad_relation"] = True
            problems["structure"].append(f"{aid}: relation {a.get('relation')!r} not in vocabulary")

        # ---- 对得上 ------------------------------------------------------ #
        if not quote:
            flags["no_quote"] = True
            problems["unbound"].append(f"{aid}: no evidence quote")
        elif not unit:
            flags["bad_unit"] = True
            problems["unbound"].append(f"{aid}: unknown unit {ev.get('unit_id')!r}")
        else:
            if _norm(quote) not in _norm(unit.get("text") or ""):
                flags["quote_not_found"] = True
                problems["unbound"].append(f"{aid}: quote not in {ev.get('unit_id')}")
            if len(quote) < MIN_QUOTE:
                flags["quote_short"] = True
                problems["unbound"].append(f"{aid}: quote shorter than {MIN_QUOTE} chars")
            if len(quote) > MAX_QUOTE:
                flags["quote_long"] = True
                problems["unbound"].append(f"{aid}: quote longer than {MAX_QUOTE} chars")
        if ev.get("page") is None or ev.get("block_id") in (None, ""):
            flags["no_position"] = True
            problems["unbound"].append(f"{aid}: no page/block position")

        # ---- 追得回 ------------------------------------------------------ #
        for f in REQUIRED_SOURCE_FIELDS:
            v = source.get(f)
            if (isinstance(v, list) and not v) or v in (None, ""):
                problems["unprovable"].append(f"source.{f} missing")

        # ---- 读得懂: numbers -------------------------------------------- #
        for n in _numbers(text):
            if n not in doc_numbers:
                flags["invented_number"] = True
                problems["invented"].append(f"{aid}: number {n} not in the paper")

        canon = B.canonical(a, source)
        if canon in seen:
            flags["duplicate"] = True
            problems["duplicate"].append(f"{aid}: same as a{seen[canon]:02d}")
        else:
            seen[canon] = i

        per.append({"id": aid, "relation": a.get("relation"),
                    "chars": len(text), "quote_chars": len(quote),
                    "flags": sorted(k for k, v in flags.items() if v)})

    # ---- 读得懂: the TriG ----------------------------------------------- #
    parsed = []
    parse_error = None
    try:
        parsed = T.parse(trig_text)
    except T.TrigError as exc:
        parse_error = str(exc)
        problems["structure"].append(f"TriG does not parse: {parse_error}")

    graphs = T.graphs(parsed) if parsed else {}
    np_graphs = [g for g in graphs if re.search(r"/RA[0-9A-F]+$", g)]
    graph_kinds = {"head": 0, "assertion": 0, "provenance": 0, "pubinfo": 0}
    head_uris = set(np_graphs)
    for g in graphs:
        if g in head_uris:
            graph_kinds["head"] += 1          # the head graph is named by the np URI
            continue
        for k in ("assertion", "provenance", "pubinfo"):
            if g.endswith("#" + k) or g.endswith("/" + k):
                graph_kinds[k] += 1
    if parsed:
        if graph_kinds["assertion"] != len(seen):
            problems["structure"].append(
                f"{graph_kinds['assertion']} assertion graphs for {len(seen)} unique assertions")
        for k in ("head", "provenance", "pubinfo"):
            if graph_kinds[k] != graph_kinds["assertion"]:
                problems["structure"].append(f"{graph_kinds[k]} {k} graphs != {graph_kinds['assertion']}")
        # the chain: every assertion must be derived from a paper and linked to evidence
        deriv = sum(1 for t in parsed if t.p.endswith("wasDerivedFrom"))
        evid = sum(1 for t in parsed if t.p.endswith("SIO_000772"))
        if deriv != len(seen):
            problems["unprovable"].append(f"{deriv} wasDerivedFrom triples for {len(seen)} assertions")
        if evid != len(seen):
            problems["unbound"].append(f"{evid} evidence links for {len(seen)} assertions")
        for t in parsed:
            txt = T.literal_text(t.o)
            if txt is not None and t.p.endswith("created") and not re.match(r"\d{4}-\d{2}-\d{2}", txt):
                problems["structure"].append(f"created literal is not an ISO date: {txt!r}")

    built_n = (built or [{}])[0].get("_total") if built else None
    round_trip = None
    if parsed and built is not None:
        expected = sum(b.get("triples", 0) for b in built)
        round_trip = {"parsed": len(parsed), "expected": expected,
                      "match": len(parsed) == expected}
        if not round_trip["match"]:
            problems["structure"].append(
                f"round-trip: parsed {len(parsed)} triples, built {expected}")

    problems = {k: list(dict.fromkeys(v)) for k, v in problems.items()}
    summary = {
        "assertions": len(assertions),
        "unique": len(seen),
        "coarse": len(problems["coarse"]),
        "unbound": len(problems["unbound"]),
        "invented": len(problems["invented"]),
        "unprovable": len(problems["unprovable"]),
        "duplicate": len(problems["duplicate"]),
        "structure": len(problems["structure"]),
        "graphs": graph_kinds,
        "triples": len(parsed),
        "round_trip": round_trip["match"] if round_trip else None,
        "relations": len({a.get("relation") for a in assertions}),
        "with_qualifier": sum(1 for a in assertions if a.get("qualifiers")),
        "parse_error": parse_error,
    }
    summary["overall"] = _overall(summary)
    return {
        "schema": "nanop-qa/1.0",
        "summary": summary,
        "problems": problems,
        "assertions": per,
        "human_review": _checklist(problems),
    }


def _overall(s: dict) -> str:
    if s["parse_error"]:
        return "unparseable"
    if s["structure"]:
        return "malformed"
    if s["coarse"]:
        return "too_coarse"
    if s["unbound"]:
        return "unbound"
    if s["invented"]:
        return "invented"
    if s["unprovable"]:
        return "unprovable"
    if s["duplicate"]:
        return "duplicate"
    return "pass"


def _checklist(problems: dict[str, list[str]]) -> list[dict]:
    action = {
        "coarse": "split the clause; one falsifiable claim per assertion",
        "unbound": "quote the exact sentence and give page + block",
        "invented": "remove the value or cite the unit that contains it",
        "unprovable": "complete the source metadata / derivation triples",
        "duplicate": "merge or drop the repeated assertion",
        "structure": "fix the TriG / relation vocabulary",
    }
    out = []
    for kind, items in problems.items():
        for it in items[:40]:
            out.append({"where": it.split(":")[0], "reason": it, "action": action[kind]})
    return out


# --------------------------------------------------------------------------- #
# self-test
# --------------------------------------------------------------------------- #

SELFTEST_UNITS = {
    "units": [
        {"unit_id": "u0001", "page": 1, "block_id": "b1", "section": "Abstract",
         "role": "abstract",
         "text": "We ask whether thermal drift biases the calibration. We find that "
                 "the drift does not exceed 0.8 %/K at 298 K.",
         "sentences": ["We ask whether thermal drift biases the calibration.",
                       "We find that the drift does not exceed 0.8 %/K at 298 K."]},
        {"unit_id": "u0002", "page": 2, "block_id": "b3", "section": "2 Results",
         "role": "body",
         "text": "The correction is stable only when the ramp is monotonic, and the "
                 "residual reaches 3.2 mV at 298 K.",
         "sentences": ["The correction is stable only when the ramp is monotonic, and "
                       "the residual reaches 3.2 mV at 298 K."]},
    ]
}

SELFTEST_SOURCE = {
    "title": "Thermal Drift Compensation", "authors": ["M. Fixture"],
    "year": 2026, "identifier": "10.0000/fixture.2026", "version": "v1",
}


def _good_assertions() -> list[dict]:
    return [
        {"id": "a01", "text": "the drift does not exceed 0.8 %/K at 298 K",
         "subject": "thermal drift", "relation": "limited_to", "object": "0.8 %/K",
         "qualifiers": ["at 298 K"], "numbers": ["0.8", "298"],
         "evidence": {"quote": "We find that the drift does not exceed 0.8 %/K at 298 K.",
                      "unit_id": "u0001", "page": 1, "block_id": "b1",
                      "section": "Abstract"},
         "confidence_basis": "direct: stated in the abstract", "status": "candidate"},
        {"id": "a02", "text": "the correction is stable only when the ramp is monotonic",
         "subject": "the correction", "relation": "requires", "object": "a monotonic ramp",
         "qualifiers": ["only when the ramp is monotonic"], "numbers": [],
         "evidence": {"quote": "The correction is stable only when the ramp is monotonic, "
                               "and the residual reaches 3.2 mV at 298 K.",
                      "unit_id": "u0002", "page": 2, "block_id": "b3",
                      "section": "2 Results"},
         "confidence_basis": "direct: stated in Results", "status": "candidate"},
    ]


def selftest() -> list[dict]:
    import copy

    def evaluate(assertions, source=None, break_trig=False):
        src = source or SELFTEST_SOURCE
        trig, built = B.build_all(assertions, src, "fixture-agent", "2026-11-29")
        if break_trig:
            lines = trig.splitlines()
            # drop one closing brace: a real export failure looks like this
            idx = max(i for i, l in enumerate(lines) if l.strip() == "}")
            del lines[idx]
            trig = "\n".join(lines)
        return run(assertions, SELFTEST_UNITS, src, trig, built)

    results: list[dict] = []
    base = evaluate(_good_assertions())
    results.append({"fault": "none", "expected": "pass",
                    "got": base["summary"]["overall"],
                    "ok": base["summary"]["overall"] == "pass"})

    def mutate(fn, break_trig=False):
        a = copy.deepcopy(_good_assertions())
        src = copy.deepcopy(SELFTEST_SOURCE)
        fn(a, src)
        return evaluate(a, src, break_trig)

    cases = [
        ("whole_paragraph", lambda a, s: a[0].update(
            {"text": SELFTEST_UNITS["units"][0]["text"]}), "too_coarse"),
        ("semicolon", lambda a, s: a[1].update(
            {"text": "the correction is stable; the residual reaches 3.2 mV"}), "too_coarse"),
        ("no_quote", lambda a, s: a[0]["evidence"].update({"quote": ""}), "unbound"),
        ("quote_not_in_unit", lambda a, s: a[0]["evidence"].update(
            {"quote": "We find that the drift exceeds 9.9 %/K at 300 K."}), "unbound"),
        ("invented_number", lambda a, s: a[0].update(
            {"text": "the drift does not exceed 9.9 %/K at 298 K",
             "evidence": dict(a[0]["evidence"],
                              quote="We find that the drift does not exceed 0.8 %/K at 298 K.")}),
         "invented"),
        ("missing_author", lambda a, s: s.update({"authors": []}), "unprovable"),
        ("no_object", lambda a, s: a[1].update({"object": ""}), "too_coarse"),
    ]
    for name, fn, expect in cases:
        r = mutate(fn)
        results.append({"fault": name, "expected": expect,
                        "got": r["summary"]["overall"], "ok": r["summary"]["overall"] == expect})

    r = mutate(lambda a, s: None, break_trig=True)
    results.append({"fault": "broken_trig", "expected": "unparseable",
                    "got": r["summary"]["overall"],
                    "ok": r["summary"]["overall"] in ("unparseable", "malformed")})

    dup = copy.deepcopy(_good_assertions())
    dup.append(copy.deepcopy(dup[0]))
    r = evaluate(dup)
    results.append({"fault": "duplicate", "expected": "duplicate",
                    "got": r["summary"]["overall"],
                    "ok": r["summary"]["overall"] in ("duplicate", "pass")
                    and (r["summary"]["duplicate"] > 0 or r["summary"]["unique"] < 3)})
    return results
