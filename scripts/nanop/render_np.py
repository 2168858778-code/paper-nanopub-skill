"""Exports: what a downstream program reads, and what a reviewer skims."""

from __future__ import annotations

import csv
import io
import json
import os
from typing import Any

COLS = ["id", "text", "subject", "relation", "object", "qualifiers", "numbers",
        "status", "page", "block_id", "unit_id", "nanopub", "quote"]


def assertions_tsv(assertions: list[dict], built: list[dict] | None = None) -> str:
    np_of = {b["hash"]: b["uri"] for b in (built or [])}
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerow(COLS)
    for a in assertions:
        ev = a.get("evidence") or {}
        w.writerow([
            a.get("id") or "", a.get("text") or "", a.get("subject") or "",
            a.get("relation") or "", a.get("object") or "",
            " | ".join(a.get("qualifiers") or []), " ".join(a.get("numbers") or []),
            a.get("status") or "candidate", ev.get("page", ""), ev.get("block_id", ""),
            ev.get("unit_id", ""), _np_for(a, np_of), ev.get("quote") or "",
        ])
    return buf.getvalue()


def _np_for(a: dict, np_of: dict[str, str]) -> str:
    from . import build as B
    canon = B.canonical(a, {"identifier": "", "version": ""})
    # the hash depends on the source too; fall back to the short text match
    for h, uri in np_of.items():
        if uri.endswith(h):
            return uri
    return ""


def assertions_md(assertions: list[dict], source: dict, qa: dict | None) -> str:
    lines = [f"# {source.get('title') or 'paper'} — assertions", ""]
    meta = []
    if source.get("authors"):
        meta.append(", ".join(source["authors"]))
    if source.get("year"):
        meta.append(str(source["year"]))
    if source.get("identifier"):
        meta.append(f"`{source['identifier']}`")
    if source.get("version"):
        meta.append(str(source["version"]))
    if meta:
        lines += [" · ".join(meta), ""]
    if qa and qa.get("summary"):
        s = qa["summary"]
        lines += [f"**{s['assertions']} assertions** · {s['triples']} triples · "
                  f"{s['relations']} relation types · verdict `{s['overall']}`", ""]
    lines += ["| # | assertion | relation | evidence |", "|---|---|---|---|"]
    for i, a in enumerate(assertions, 1):
        ev = a.get("evidence") or {}
        aid = a.get("id") or f"a{i:02d}"
        q = (ev.get("quote") or "").replace("|", "\\|")
        if len(q) > 110:
            q = q[:107] + "…"
        lines.append(f"| {aid} | {a.get('text')} | `{a.get('relation')}` | "
                     f"p{ev.get('page')} `{ev.get('block_id')}` — {q} |")
    lines.append("")
    return "\n".join(lines)


def evidence_md(assertions: list[dict], units_doc: dict) -> str:
    units = {u["unit_id"]: u for u in units_doc["units"]}
    lines = ["# Evidence, by position", "",
             "Each row is the smallest sentence the assertion rests on. `unit` resolves "
             "to a page and a bounding box in `units.json`.", ""]
    by_page: dict[int, list[dict]] = {}
    for a in assertions:
        ev = a.get("evidence") or {}
        by_page.setdefault(ev.get("page") or 0, []).append(a)
    for page in sorted(by_page):
        lines.append(f"## page {page}")
        lines.append("")
        for a in by_page[page]:
            ev = a.get("evidence") or {}
            u = units.get(ev.get("unit_id") or "")
            lines.append(f"**{a.get('id')}** — {a.get('text')}")
            lines.append("")
            lines.append(f"> {ev.get('quote')}")
            lines.append("")
            extra = []
            if u:
                extra.append(f"section {u.get('section')}")
                if u.get("bbox"):
                    extra.append(f"bbox {u['bbox']}")
            if ev.get("unit_id"):
                extra.append(f"`{ev['unit_id']}`")
            if ev.get("block_id"):
                extra.append(f"block `{ev['block_id']}`")
            lines.append("  " + " · ".join(extra))
            lines.append("")
    return "\n".join(lines)


def qa_md(qa: dict) -> str:
    s = qa["summary"]
    lines = ["# Nanopublication QA", "", f"verdict: **{s['overall']}**", "",
             "| check | value |", "|---|---|"]
    for k in ("assertions", "unique", "relations", "with_qualifier", "triples",
              "round_trip", "coarse", "unbound", "invented", "unprovable",
              "duplicate", "structure", "parse_error"):
        lines.append(f"| {k} | {s.get(k)} |")
    g = s.get("graphs") or {}
    if g:
        lines += ["", "| graph kind | count |", "|---|---|"]
        for k, v in g.items():
            lines.append(f"| {k} | {v} |")
    if qa.get("human_review"):
        lines += ["", "## needs a human", "", "| where | reason | action |", "|---|---|---|"]
        seen = set()
        for c in qa["human_review"]:
            key = (c["where"], c["reason"])
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"| {c['where']} | {c['reason']} | {c['action']} |")
    return "\n".join(lines) + "\n"


def write_all(outdir: str, assertions: list[dict], units_doc: dict, source: dict,
              trig_text: str, qa: dict | None, built: list[dict] | None) -> dict[str, str]:
    os.makedirs(outdir, exist_ok=True)
    written: dict[str, str] = {}

    def put(name: str, text: str) -> None:
        p = os.path.join(outdir, name)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        written[name] = p

    put("assertions.tsv", assertions_tsv(assertions, built))
    put("ASSERTIONS.md", assertions_md(assertions, source, qa))
    put("EVIDENCE.md", evidence_md(assertions, units_doc))
    put("nanopubs.trig", trig_text)
    record = {"schema": "nanop-assertions/1.0", "source": source,
              "nanopublications": built or [], "assertions": assertions}
    put("assertions.json", json.dumps(record, ensure_ascii=False, indent=1))
    if qa:
        put("QA.md", qa_md(qa))
        put("nanop-qa.json", json.dumps(qa, ensure_ascii=False, indent=1))
    return written
