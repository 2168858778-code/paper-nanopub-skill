#!/usr/bin/env python3
"""Build a one-page paper fixture whose every sentence is a checkable claim.

The sentences are listed here and quoted verbatim in `demo_assertions.json`, so
the fixture cannot drift away from the 20 assertion samples that cite it.

    python3 examples/make_demo.py --out demo.pdf
    python3 examples/make_demo.py --sentences        # the exact strings
"""

from __future__ import annotations

import argparse
import json
import os

W, H = 595.0, 842.0
LEFT, RIGHT = 56.0, 539.0

TITLE = "Thermal Drift Compensation in Piezoresistive Cantilever Calibration"
AUTHORS = "M. Fixture and A. Sample"
AFFIL = "Institute of Fabricated Metrology"

SECTIONS: list[tuple[str, list[str]]] = [
    ("Abstract", [
        "Thermal drift is the dominant systematic error in piezoresistive "
        "cantilever calibration.",
        "We ask whether a two-point calibration removes that drift without a "
        "temperature-controlled enclosure.",
        "Across 12 samples measured over 30 days, the drift coefficient does not "
        "exceed 0.8 %/K between 280 K and 340 K.",
        "The residual after two-point correction reaches 3.2 mV at 298 K.",
    ]),
    ("1 Introduction", [
        "The bridge output of a piezoresistive cantilever tracks both the applied "
        "stress and the enclosure temperature.",
        "A calibration performed at one temperature is therefore biased at another.",
        "Prior work assumes a stabilised enclosure, which is expensive and slow.",
        "Two-point correction is attractive because it needs only the endpoints of "
        "a temperature ramp.",
    ]),
    ("2 Method", [
        "We measured the bridge output of three cantilevers while the enclosure "
        "temperature was ramped from 280 K to 340 K at 0.5 K/min.",
        "Each sample was recorded after a 20 min settling period.",
        "The drift coefficient was obtained from a first-order fit of output against "
        "temperature.",
        "A two-point correction was applied at the endpoints of the ramp.",
    ]),
    ("3 Results", [
        "The drift coefficient does not exceed 0.8 %/K in the tested range.",
        "The residual after correction reaches 3.2 mV at 298 K.",
        "The correction is stable only when the temperature ramp is monotonic.",
        "When the ramp reverses, the residual increases by a factor of two.",
        "The two-point method outperforms single-point calibration on 11 of the 12 "
        "samples.",
        "The difference between devices stays below 4 %.",
        "Hysteresis accounts for the residual increase under a cyclic profile.",
    ]),
    ("4 Conclusion", [
        "A two-point calibration removes most of the thermal drift in a short run.",
        "The model does not capture hysteresis.",
        "The method therefore cannot be extrapolated to a cyclic temperature profile.",
        "Future work should test a cyclic profile and a longer settling period.",
    ]),
]

SENTENCES: list[dict] = [
    {"section": sec, "text": s} for sec, paras in SECTIONS for s in paras]

PARAS: dict[str, list[str]] = {}
for sec, paras in SECTIONS:
    PARAS[sec] = [" ".join(paras)]


def build(path: str) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    y = 78.0
    page.insert_text((LEFT, y), TITLE, fontsize=15, fontname="hebo")
    y += 20
    page.insert_text((LEFT, y), AUTHORS, fontsize=10.5, fontname="tiro")
    y += 14
    page.insert_text((LEFT, y), AFFIL, fontsize=9, fontname="tiit")
    y += 26
    for sec, paras in SECTIONS:
        size = 12 if sec == "Abstract" else 11.5
        page.insert_text((LEFT, y), sec, fontsize=size, fontname="hebo")
        y += 18
        for p in paras:
            y = _wrap(page, p, LEFT, y, RIGHT - LEFT, 10, 14.5)
            y += 8
        y += 4
    doc.save(path)
    doc.close()


def _wrap(page, text, x, y, width, size, lead):
    import pymupdf

    words = text.split()
    line: list[str] = []
    for w in words:
        cand = " ".join(line + [w])
        if pymupdf.get_text_length(cand, fontsize=size, fontname="tiro") > width and line:
            page.insert_text((x, y), " ".join(line), fontsize=size, fontname="tiro")
            y += lead
            line = [w]
        else:
            line.append(w)
    if line:
        page.insert_text((x, y), " ".join(line), fontsize=size, fontname="tiro")
        y += lead
    return y


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "demo.pdf"))
    ap.add_argument("--sentences", action="store_true")
    a = ap.parse_args()
    if a.sentences:
        print(json.dumps(SENTENCES, ensure_ascii=False, indent=1))
    else:
        build(a.out)
        print(f"wrote {a.out}  ({len(SENTENCES)} claim sentences)")
