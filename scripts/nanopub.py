#!/usr/bin/env python3
"""nanopub -- claims from a paper, bound to evidence, exported as nanopublications.

    doctor                        what this machine can do
    segment PAPER.pdf -o OUT      PDF -> units.json + document.json + source.json
    decompose OUT                 -> assertions.json (candidate assertions, anchored)
    build   OUT                   -> nanopubs.trig (four graphs per assertion)
    check   OUT                   -> nanop-qa.json (granularity, binding, chain, TriG)
    export  OUT                   -> ASSERTIONS.md / assertions.tsv / EVIDENCE.md / QA.md
    all PAPER.pdf -o OUT          segment + decompose + build + check + export
    selftest                      prove the checker catches known defects

`decompose` proposes; the agent corrects; `check` refuses a set that is coarse,
unbound, invented or unparseable.  No model, no network.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DOI_RX = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ARXIV_RX = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", re.I)
ARXIV_FILE_RX = re.compile(r"\b(\d{4}\.\d{4,5})(v\d+)?\b")
YEAR_RX = re.compile(r"\b(19|20)\d{2}\b")


def die(msg: str, code: int = 2) -> None:
    print(f"ERROR {msg}", file=sys.stderr)
    raise SystemExit(code)


def load(p: str, what: str):
    if not os.path.exists(p):
        die(f"no {what} at {p}")
    with open(p, encoding="utf-8-sig") as fh:
        return json.load(fh)


def save(p: str, obj) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(p)) or ".", exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def paths(out: str) -> dict[str, str]:
    return {"units": os.path.join(out, "units.json"),
            "doc": os.path.join(out, "document.json"),
            "source": os.path.join(out, "source.json"),
            "assertions": os.path.join(out, "assertions.json"),
            "trig": os.path.join(out, "nanopubs.trig"),
            "qa": os.path.join(out, "nanop-qa.json")}


def guess_source(doc: dict, pdf: str) -> dict:
    meta = doc.get("meta") or {}
    pages = doc.get("pages") or []
    text = " ".join((p.get("text") or "") for p in pages[:1])
    # a year on page 1 is often in a footer the layout engine drops; look wider
    wide = " ".join((p.get("text") or "") for p in pages[:3]) or text
    doi = DOI_RX.search(text)
    arx = (ARXIV_RX.search(text) or ARXIV_RX.search(os.path.basename(pdf))
           or ARXIV_FILE_RX.search(os.path.basename(pdf)))
    year = None
    ym = YEAR_RX.search(wide)
    if ym:
        year = int(ym.group(0))
    elif arx:
        # arXiv ids start with the submission year and month: 1810.04805 -> 2018
        yy = int(arx.group(1)[:2])
        year = 2000 + yy if yy < 90 else 1900 + yy
    ident = (doi.group(1) if doi else (f"arXiv:{arx.group(1)}" if arx else "local:" +
             os.path.basename(pdf)))
    uri = (f"https://doi.org/{doi.group(1)}" if doi else
           (f"https://arxiv.org/abs/{arx.group(1)}" if arx else None))
    authors = meta.get("authors") or []
    if isinstance(authors, str):
        authors = [a.strip() for a in re.split(r"[;,]", authors) if a.strip()]
    return {"title": meta.get("title") or os.path.basename(pdf),
            "authors": authors, "year": year, "identifier": ident,
            "version": (arx.group(2) or "v1") if arx else "v1",
            "uri": uri}


def cmd_doctor(a) -> int:
    rows = []
    try:
        import pymupdf
        rows.append(("pymupdf", True, getattr(pymupdf, "__version__", "?")))
    except Exception:
        rows.append(("pymupdf", False, "pip install pymupdf"))
    try:
        import rdflib  # noqa: F401
        rows.append(("rdflib", True, "present (not required)"))
    except Exception:
        rows.append(("rdflib", True, "absent -- the built-in TriG reader is used"))
    print(f"{'module':<10}{'ok':<6}note")
    for m, ok, note in rows:
        print(f"{m:<10}{str(ok):<6}{note}")
    return 0


def cmd_segment(a) -> int:
    from nanop import units as U
    from nanop.engines import PDFError
    from nanop.pipeline import parse

    if not os.path.exists(a.pdf):
        die(f"no such file: {a.pdf}")
    try:
        doc = parse(a.pdf, prefer=a.prefer, ocr="auto")
    except PDFError as exc:
        die(f"{exc.code}: {exc.detail}", 4)
    os.makedirs(a.out, exist_ok=True)
    p = paths(a.out)
    save(p["doc"], doc)
    udoc = U.build(doc)
    save(p["units"], udoc)
    src = guess_source(doc, a.pdf)
    save(p["source"], src)
    s = udoc["stats"]
    print(f"OK units={s['units']} paragraphs={s['paragraphs']} sentences={s['sentences']} "
          f"sections={s['sections']} chars={s['chars']}")
    print(f"   source: {src['title'][:60]!r} · {src['year']} · {src['identifier']} · "
          f"{len(src['authors'])} author(s)")
    if s["units"] == 0:
        print("WARN no text layer -- scan? see document.json coverage")
        return 3
    return 0


def cmd_decompose(a) -> int:
    from nanop import decompose as D
    p = paths(a.out)
    udoc = load(p["units"], "units")
    sections = a.section or None
    res = D.decompose(udoc, sections)
    cands = res["assertions"]
    if a.max:
        cands = cands[:a.max]
    for i, c in enumerate(cands, 1):
        c["id"] = f"a{i:02d}"
    save(p["assertions"], {"schema": "nanop-assertions/1.0", "source": {},
                           "assertions": cands})
    st = D.stats(cands, res.get("skipped"))
    print(f"OK assertions={st['assertions']} units={st['units']} "
          f"skipped_fragments={st['skipped_fragments']} "
          f"with_qualifier={st['with_qualifier']} with_number={st['with_number']} "
          f"flagged={st['flagged']}")
    print("   relations: " + ", ".join(f"{k}({v})" for k, v in st["relations"].items()))
    if st["flagged"]:
        print("   flagged (needs a human or a split):")
        for c in cands:
            if c["flags"]:
                print(f"     {c['id']} {','.join(c['flags'])} :: {c['text'][:80]}")
    return 0


def _load_parts(out: str):
    from nanop import build as B
    p = paths(out)
    udoc = load(p["units"], "units")
    src_p = p["source"]
    src = load(src_p, "source") if os.path.exists(src_p) else {}
    rec = load(p["assertions"], "assertions")
    if rec.get("source"):
        src = {**src, **rec["source"]}
    return udoc, src, rec.get("assertions") or [], B


def cmd_build(a) -> int:
    p = paths(a.out)
    udoc, src, assertions, B = _load_parts(a.out)
    agent = a.agent or "agent"
    created = a.created or "2026-11-29"
    trig, built = B.build_all(assertions, src, agent, created)
    with open(p["trig"], "w", encoding="utf-8", newline="\n") as fh:
        fh.write(trig)
    rec = load(p["assertions"], "assertions")
    rec["source"] = src
    rec["nanopublications"] = built
    save(p["assertions"], rec)
    print(f"OK nanopublications={len(built)} triples={sum(b['triples'] for b in built)} "
          f"-> {p['trig']}")
    return 0


def cmd_check(a) -> int:
    from nanop import verify_np as V
    p = paths(a.out)
    udoc, src, assertions, B = _load_parts(a.out)
    if not os.path.exists(p["trig"]):
        die("no nanopubs.trig -- run `build` first")
    trig_text = open(p["trig"], encoding="utf-8").read()
    _, built = B.build_all(assertions, src, a.agent or "agent", a.created or "2026-11-29")
    qa = V.run(assertions, udoc, src, trig_text, built)
    save(p["qa"], qa)
    s = qa["summary"]
    print(f"OK overall={s['overall']} assertions={s['assertions']} unique={s['unique']} "
          f"triples={s['triples']} round_trip={s['round_trip']}")
    print(f"   coarse={s['coarse']} unbound={s['unbound']} invented={s['invented']} "
          f"unprovable={s['unprovable']} duplicate={s['duplicate']} structure={s['structure']}")
    for kind, items in qa["problems"].items():
        for it in items[:6]:
            print(f"   {kind}: {it}")
    return 0 if s["overall"] == "pass" else 1


def cmd_export(a) -> int:
    from nanop import build as B
    from nanop import render_np as R
    p = paths(a.out)
    udoc, src, assertions, _ = _load_parts(a.out)
    trig_text = open(p["trig"], encoding="utf-8").read() if os.path.exists(p["trig"]) else ""
    _, built = B.build_all(assertions, src, a.agent or "agent", a.created or "2026-11-29")
    qa = load(p["qa"], "qa") if os.path.exists(p["qa"]) else None
    written = R.write_all(a.out, assertions, udoc, src, trig_text, qa, built)
    for k, v in written.items():
        print(f"WROTE {k}: {v}")
    return 0


def cmd_all(a) -> int:
    ns = argparse.Namespace(**vars(a))
    rc = cmd_segment(ns)
    if rc not in (0,):
        return rc
    rc = cmd_decompose(argparse.Namespace(out=a.out, section=a.section, max=a.max))
    if rc != 0:
        return rc
    rc = cmd_build(ns)
    if rc != 0:
        return rc
    rc = cmd_check(ns)
    cmd_export(ns)
    return rc


def cmd_selftest(a) -> int:
    from nanop import verify_np as V
    results = V.selftest()
    bad = [r for r in results if not r["ok"]]
    print(f"{'fault':<20}{'expected':<14}{'got':<14}ok")
    for r in results:
        print(f"{r['fault']:<20}{r['expected']:<14}{str(r.get('got')):<14}"
              f"{'yes' if r['ok'] else 'NO'}")
    if bad:
        print(f"\nSELFTEST FAILED ({len(bad)})")
        return 1
    print("\nSELFTEST OK (granularity, binding, numbers, metadata, TriG, duplicates)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nanopub", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor").set_defaults(func=cmd_doctor)

    mk = lambda name, fn: (sub.add_parser(name).set_defaults(func=fn))
    p = sub.add_parser("segment")
    p.add_argument("pdf"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--prefer", default=None); p.set_defaults(func=cmd_segment)

    for name, fn, extra in (("decompose", cmd_decompose, True),
                            ("build", cmd_build, False),
                            ("check", cmd_check, False),
                            ("export", cmd_export, False)):
        p = sub.add_parser(name)
        p.add_argument("out")
        if extra:
            p.add_argument("--section", action="append", default=[])
            p.add_argument("--max", type=int, default=0)
        p.add_argument("--agent", default=None)
        p.add_argument("--created", default=None)
        p.set_defaults(func=fn)

    p = sub.add_parser("all")
    p.add_argument("pdf"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--prefer", default=None)
    p.add_argument("--section", action="append", default=[])
    p.add_argument("--max", type=int, default=0)
    p.add_argument("--agent", default=None)
    p.add_argument("--created", default=None)
    p.set_defaults(func=cmd_all)

    sub.add_parser("selftest").set_defaults(func=cmd_selftest)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
