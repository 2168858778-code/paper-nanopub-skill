"""Protected spans: the parts of a sentence a translation may not change.

A translation of a scientific paragraph has to move words, not facts.  Numbers,
units, citations, cross-references, formulas, chemical formulae, identifiers and
Latin binomials are *facts*: they must survive with their value intact, and the
only acceptable change is typographic (``1,000`` → ``1000``, ``Fig. 3`` → ``图 3``
keeps the numeral).

Everything here is extracted deterministically so that the check afterwards can
be a set comparison rather than an opinion.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# --------------------------------------------------------------------------- #
# patterns
# --------------------------------------------------------------------------- #

# A number with an optional sign, thousands separators, decimal part, exponent.
NUM = re.compile(
    r"(?<![\w.])"
    r"(?P<sign>[+\-−±])?\s?"
    r"(?P<body>\d{1,3}(?:[,\u2009\u202f ]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s?[×x]\s?10\s?\^?\s?(?P<exp>[−\-+]?\d+)|[eE](?P<exp2>[−\-+]?\d+))?"
    r"(?![\w])"
)

UNIT = re.compile(
    r"(?<![\w])("
    r"%|‰|°C|°|℃|K|km|cm|mm|µm|μm|nm|pm|m|kg|mg|µg|μg|ng|g|mol|mmol|µmol|μmol|"
    r"L|mL|µL|μL|dL|s|ms|µs|μs|ns|min|h|Hz|kHz|MHz|GHz|THz|"
    r"eV|keV|MeV|GeV|TeV|V|mV|kV|µV|μV|A|mA|µA|μA|W|kW|mW|µW|μW|"
    r"J|kJ|MJ|cal|kcal|Pa|kPa|MPa|GPa|bar|mbar|atm|Torr|"
    r"N|mN|µN|μN|T|mT|µT|μT|Ω|kΩ|MΩ|S|mS|µS|μS|F|pF|nF|µF|μF|"
    r"C|c|Da|kDa|bp|kb|rpm|g/L|mg/L|mol/L|mM|µM|μM|nM|pM|"
    r"wt%|vol%|at%|ppm|ppb|a\.u\.)"
    r"(?![\w])"
)

CITATION = re.compile(
    r"\[(?:\d{1,4}(?:\s*[,–\-]\s*\d{1,4})*)\]"          # [12] [1,2] [3-5]
    r"|\([A-Z][A-Za-z’'\-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z’'\-]+))?"
    r",?\s*\d{4}[a-z]?(?:\s*[;,]\s*\d{4}[a-z]?)*\)"      # (Smith et al., 2020)
)

XREF = re.compile(
    r"\b(?:Fig(?:ure)?s?|Tab(?:le)?s?|Eq(?:uation)?s?|Sec(?:tion)?s?|"
    r"Supplement(?:ary)?|Appendix|Scheme|Algorithm)s?\.?\s*"
    r"(?:\(?\d{1,3}[a-zA-Z]?(?:\.\d+)*\)?)(?:\([a-z]\))?"
)

PANEL = re.compile(r"\((?:[a-h]|[ivx]{1,4})\)|(?<![\w])[a-h](?=\))|(?<![\w])[A-H](?=\))")

CHEM = re.compile(
    r"\b(?:[A-Z][a-z]?\d*){2,}(?:[A-Z][a-z]?\d*)*\b"      # H2O, CO2, NaCl, C6H12O6
    r"|(?<![\w])[A-Z][a-z]?\d+[+\-]?(?=\s|$|[),.;])"
)

IDENT = re.compile(
    r"\b(?:10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)"             # DOI
    r"|\bhttps?://[^\s<>\"']+"                            # URL
    r"|\b[\w.+-]+@[\w-]+\.[\w.]+\b"                       # email
    r"|\b(?:arXiv:\d{4}\.\d{4,5}(?:v\d+)?)"               # arXiv id
    r"|\b(?:ISBN|ISSN|PMID|PMCID)[:\s]?\d[\d-]*\b"
)

# Inline maths: a run that contains a relation and at least one math-ish glyph.
MATH_RUN = re.compile(
    r"(?<![\w])(?:[A-Za-z\\][\w\\{}^_]*\s*[=<>≈≤≥±]\s*"
    r"[^\s,;.][^,;.]{0,40})(?![\w])"
)

ELEMENTS = set("""
H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn
Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La
Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po
At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg
Cn Nh Fl Mc Lv Ts Og
""".split())


def looks_like_formula(tok: str) -> bool:
    """A chemical formula is element symbols with counts -- not an acronym.

    "CO2" is a formula (C, O2 are elements).  "BERT" is not (E is not an
    element), and neither is "F1" (the 1 is not attached to an element).  This
    keeps acronyms out of the protected-class list where they do not belong.
    """
    if not re.search(r"\d", tok):
        return False
    letters = [sym for sym, _n in re.findall(r"([A-Z][a-z]?)(\d*)", tok)]
    if len(letters) < 2:
        return False
    if not all(sym in ELEMENTS for sym in letters):
        return False
    return "".join(letters) == re.sub(r"\d", "", tok)


GREEK = "αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"

# Terms whose translation must be locked across the whole document.
TERM_HINT_CAP = re.compile(r"\b[A-Z][a-z]{2,}(?:[-\s][A-Z][a-z]{2,}){0,3}\b")
TERM_HINT_ACRONYM = re.compile(r"\b[A-Z]{2,6}s?\b")
TERM_HINT_HYPHEN = re.compile(r"\b[a-z]{3,}-[a-z]{3,}(?:-[a-z]{3,})?\b")

STOPWORDS = set("""
a an the and or but if then than that this these those there here it its they them
we our you your he she his her i my me us
of in on at to from by for with without into onto over under between among across
per via as is are was were be been being do does did doing have has had having
not no nor so such only also both each other another same own more most less least
can could may might must should would will shall
when where which who whom whose what why how
all any some every few many much several one two three four five six seven eight nine ten
use used uses using show shows showed shown see seen given give gives given
however therefore thus hence moreover furthermore although though while whereas
figure figures table tables section sections equation equations appendix
result results method methods approach approaches model models data set sets
new first second third last next previous following above below
paper work study article report note
""".split())

ABBREV = {
    "e.g", "i.e", "et al", "etc", "vs", "cf", "fig", "figs", "tab", "eq", "eqs",
    "sec", "no", "ref", "refs", "approx", "ca", "resp", "suppl", "min", "max",
    "Dr", "Prof", "St", "Mt", "Inc", "Ltd", "Co", "Univ", "Dept",
}


# --------------------------------------------------------------------------- #
# model
# --------------------------------------------------------------------------- #

@dataclass
class Span:
    text: str
    kind: str                 # number | unit | citation | xref | formula | chem |
                              # ident | math | panel | term
    start: int
    end: int
    value: str = ""           # normalised comparison value

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "kind": self.kind,
                "start": self.start, "end": self.end, "value": self.value}


@dataclass
class Protection:
    spans: list[Span] = field(default_factory=list)

    def by_kind(self) -> dict[str, list[Span]]:
        out: dict[str, list[Span]] = {}
        for s in self.spans:
            out.setdefault(s.kind, []).append(s)
        return out

    def required_values(self) -> dict[str, list[str]]:
        """The multiset that must reappear in the translation, per kind."""
        out: dict[str, list[str]] = {}
        for s in self.spans:
            out.setdefault(s.kind, []).append(s.value or s.text)
        for k in out:
            out[k].sort()
        return out

    def masked(self) -> str:
        """The sentence with every protected span replaced by a placeholder."""
        if not self.spans:
            return ""
        out, cur = [], 0
        for s in sorted(self.spans, key=lambda x: x.start):
            if s.start < cur:
                continue
            out.append(f"⟦{s.kind.upper()}_{s.value or s.text}⟧")
            cur = s.end
        return "".join(out)


# --------------------------------------------------------------------------- #
# normalisation
# --------------------------------------------------------------------------- #

def norm_number(raw: str) -> str:
    """Compare numbers by value, not by typography."""
    t = raw.strip().replace("\u2009", "").replace("\u202f", "")
    t = t.replace(" ", "").replace(",", "").replace("−", "-")
    t = t.replace("±", "").lstrip("+")
    m = re.match(r"^(\d+(?:\.\d+)?)(?:[eE]([+-]?\d+))?$", t)
    if m:
        try:
            v = float(m.group(1))
            if m.group(2):
                v *= 10 ** int(m.group(2))
            # keep the printed precision, but make 1000 == 1e3
            return ("%g" % v)
        except ValueError:
            return t
    return t


def norm_text(raw: str) -> str:
    """For citations / refs: drop spacing variants, keep the numerals."""
    t = re.sub(r"\s+", " ", raw.strip())
    t = t.replace("–", "-").replace("—", "-")
    return t


def _mostly_lower(text: str, low: str) -> bool:
    """True if the word appears lowercase at least as often as capitalised."""
    import re as _re
    cap = len(_re.findall(r"(?<![\w])" + _re.escape(low.capitalize()) + r"(?![\w])", text))
    lowc = len(_re.findall(r"(?<![\w])" + _re.escape(low) + r"(?![\w])", text))
    return lowc > cap


def _overlaps(a: Span, b: Span) -> bool:
    return a.start < b.end and b.start < a.end


# --------------------------------------------------------------------------- #
# extraction
# --------------------------------------------------------------------------- #

def extract(text: str, glossary_terms: set[str] | None = None) -> Protection:
    """Find every span of `text` that a translation must preserve."""
    spans: list[Span] = []

    def add(m: re.Match, kind: str, value: str | None = None) -> None:
        raw = m.group(0)
        if not raw.strip():
            return
        cand = Span(raw, kind, m.start(), m.end(), value if value is not None else norm_text(raw))
        if any(_overlaps(cand, s) for s in spans):
            return
        spans.append(cand)

    for m in IDENT.finditer(text):
        add(m, "ident", norm_text(m.group(0)).lower())
    for m in CITATION.finditer(text):
        add(m, "citation", norm_text(m.group(0)))
    for m in XREF.finditer(text):
        add(m, "xref", norm_text(m.group(0)))
    for m in MATH_RUN.finditer(text):
        add(m, "math", re.sub(r"\s+", "", m.group(0)))
    for m in CHEM.finditer(text):
        tok = m.group(0)
        if not looks_like_formula(tok):
            continue
        add(m, "chem", tok)
    for m in NUM.finditer(text):
        add(m, "number", norm_number(m.group(0)))
    for m in UNIT.finditer(text):
        # a lone "m" or "s" inside a word was already excluded by \w guards
        add(m, "unit", m.group(1))
    for m in PANEL.finditer(text):
        add(m, "panel", m.group(0))
    if glossary_terms:
        low = text.lower()
        for term in glossary_terms:
            tl = term.lower()
            if len(term) < 3:
                continue
            start = 0
            while True:
                i = low.find(tl, start)
                if i < 0:
                    break
                cand = Span(text[i:i + len(term)], "term", i, i + len(term), term)
                if not any(_overlaps(cand, s) for s in spans):
                    spans.append(cand)
                start = i + len(term)

    spans.sort(key=lambda s: s.start)
    return Protection(spans)


# --------------------------------------------------------------------------- #
# unit / term hints (used to build a glossary)
# --------------------------------------------------------------------------- #

def is_abbrev(tok: str) -> bool:
    return tok in ABBREV or tok.rstrip(".") in ABBREV


def split_sentences(text: str, protect_mask: str | None = None) -> list[str]:
    """Sentence split that refuses to cut inside a number, formula or citation."""
    if not text.strip():
        return []
    guard = protect_mask or text
    protected = [(m.start(), m.end()) for m in re.finditer(r"⟦[^⟧]*⟧", guard)]

    def inside(i: int) -> bool:
        return any(a <= i < b for a, b in protected)

    out, start = [], 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in ".!?":
            nxt = text[i + 1:i + 3]
            prev_word = re.search(r"([A-Za-z.]+)$", text[start:i])
            tok = prev_word.group(1) if prev_word else ""
            # "et al." is a two-word abbreviation: look at the word before too
            prev2 = re.search(r"([A-Za-z]+)\s+[A-Za-z.]+$", text[start:i])
            two = (prev2.group(1) + " " + tok) if prev2 else tok
            if not inside(i) and not is_abbrev(tok) and not is_abbrev(two.strip()):
                # a decimal point stays
                if ch == "." and i + 1 < len(text) and text[i + 1].isdigit():
                    i += 1
                    continue
                if nxt[:1] in " \n\t" or nxt == "" or nxt[:1] in "“\"'（(":
                    piece = text[start:i + 1].strip()
                    if piece:
                        out.append(piece)
                    start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def term_candidates(texts: list[dict], min_count: int = 2,
                    min_sections: int = 2) -> list[dict]:
    """Rank candidate domain terms by frequency and cross-section spread.

    `texts` is [{'text':..., 'section':...}].  A term that only ever appears in
    one section is a local phrase; a term that appears in the abstract *and* the
    body *and* a caption is what a glossary has to lock.
    """
    from collections import defaultdict

    hits: dict[str, dict] = defaultdict(lambda: {"count": 0, "sections": set(), "forms": set()})
    for item in texts:
        t = item.get("text") or ""
        sec = item.get("section") or ""
        for rx, kind in ((TERM_HINT_ACRONYM, "acronym"),
                         (TERM_HINT_HYPHEN, "compound"),
                         (TERM_HINT_CAP, "noun")):
            for m in rx.finditer(t):
                s = m.group(0).strip()
                low = s.lower()
                if len(s) < 3 or low in ABBREV or low in STOPWORDS:
                    continue
                # single capitalised words must be substantial, and a word that
                # mostly appears lowercase is being capitalised by the sentence,
                # not by the domain
                if kind == "noun" and len(s) < 5:
                    continue
                if " " not in s and s[0].isupper() and _mostly_lower(t, low):
                    continue
                key = s.lower()
                hits[key]["count"] += 1
                hits[key]["sections"].add(sec)
                hits[key]["forms"].add(s)
                hits[key].setdefault("kind", kind)

    out = []
    for key, h in hits.items():
        if h["count"] < min_count:
            continue
        if len(h["sections"]) < min_sections:
            continue
        forms = sorted(h["forms"], key=lambda x: (-len(x), x))
        out.append({
            "source": forms[0],
            "variants": sorted(h["forms"] - {forms[0]}),
            "count": h["count"],
            "sections": sorted(h["sections"]),
            "kind": h.get("kind", "noun"),
            # score: frequency, rewarded for spreading across sections
            "score": round(h["count"] * (1 + 0.5 * (len(h["sections"]) - 1)), 2),
        })
    out.sort(key=lambda x: (-x["score"], x["source"].lower()))
    return out
