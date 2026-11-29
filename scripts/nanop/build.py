"""Assertion record -> nanopublication -> TriG.

A nanopublication has four named graphs (Nanopublication Guidelines): the head
pointing at the other three, the assertion, its provenance, and the publication
info.  Every piece of the source chain lives in `#provenance`:

    assertion  prov:wasDerivedFrom  <paper>
    <paper>    dct:title / dct:creator / dct:issued / dct:isVersionOf
    assertion  sio:SIO_000772       <evidence>
    <evidence> dct:source "the quoted sentence" ; np:page 3 ; np:blockId "b9" ;
               np:charStart 120 ; np:charEnd 210 ; np:section "3 Results"

The nanopublication URI is a content hash (`RA…`), the same idea as a trusty URI,
computed locally.  It is *not* registered on a nanopublication server, and the
README says so -- a fabricated trusty value would be worse than an honest local one.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from . import trig as T
from . import decompose as D

NP_SCHEMA = "http://www.nanopub.org/nschema#"
PROV = "http://www.w3.org/ns/prov#"
DCT = "http://purl.org/dc/terms/"
SIO = "http://semanticscience.org/resource/"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
XSD = "http://www.w3.org/2001/XMLSchema#"
EX = "https://w3id.org/np/terms/"
REL_NS = "https://w3id.org/np/relation/"
NP_BASE = "https://w3id.org/np/"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"

PREFIXES = {
    "np": NP_SCHEMA, "prov": PROV, "dct": DCT, "sio": SIO, "rdfs": RDFS,
    "xsd": XSD, "ex": EX, "rel": REL_NS,
}


def slug(text: str, maxlen: int = 48) -> str:
    """A stable, readable local name.  Deterministic, so re-runs match."""
    s = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", text or "").strip()
    s = re.sub(r"\s+", "_", s)
    if not s:
        s = "x"
    if len(s) > maxlen:
        s = s[:maxlen].rstrip("_")
    return s


def entity(text: str) -> str:
    return f"{EX}{slug(text)}"


def relation(name: str) -> str:
    if name not in D.RELATIONS:
        raise ValueError(f"relation {name!r} is not in the controlled vocabulary")
    return f"{REL_NS}{name}"


def value(text: str, numbers: list[str]) -> str:
    """An object term: a literal when it is a bare value, otherwise an entity."""
    t = (text or "").strip()
    if not t:
        return T.lit("")
    if re.fullmatch(r"[-+]?\d[\d.,]*\s*%?(?:\s*/\s*\w+)?", t):
        return T.lit(t)
    return entity(t)


def canonical(assertion: dict, source: dict) -> str:
    parts = [
        (assertion.get("text") or "").strip(),
        assertion.get("subject") or "", assertion.get("relation") or "",
        assertion.get("object") or "",
        "|".join(sorted(assertion.get("qualifiers") or [])),
        (assertion.get("evidence") or {}).get("quote") or "",
        (assertion.get("evidence") or {}).get("unit_id") or "",
        source.get("identifier") or "", str(source.get("version") or ""),
    ]
    return "\x1f".join(parts)


def np_uri(canonical_str: str) -> str:
    h = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()[:32].upper()
    return f"{NP_BASE}RA{h}"


def source_node(source: dict) -> tuple[str, list[tuple[str, str, str]]]:
    """The paper node and its metadata triples."""
    sid = source.get("uri") or (f"{EX}paper_{slug(source.get('identifier') or source.get('title') or 'paper')}")
    triples = [
        (sid, "a", f"<{DCT}BibliographicResource>"),
        (sid, f"<{DCT}title>", T.lit(source.get("title") or "")),
        (sid, f"<{DCT}issued>", T.lit(str(source.get("year") or ""), datatype=XSD + "gYear")),
        (sid, f"<{DCT}identifier>", T.lit(str(source.get("identifier") or ""))),
        (sid, f"<{DCT}isVersionOf>", T.lit(str(source.get("version") or "v1"))),
    ]
    for i, a in enumerate(source.get("authors") or [], 1):
        an = f"{sid}#author{i}"
        triples.append((sid, f"<{DCT}creator>", an))
        triples.append((an, f"<{RDFS}label>", T.lit(a)))
    return sid, triples


def build_one(assertion: dict, source: dict, agent: str, created: str) -> dict[str, Any]:
    """One assertion -> {uri, trig, graphs, triples}."""
    canon = canonical(assertion, source)
    uri = np_uri(canon)
    ev = assertion.get("evidence") or {}
    sid, meta = source_node(source)

    doc = T.Document()
    for p, ns in PREFIXES.items():
        doc.prefix(p, ns)

    head = doc.graph(f"<{uri}>")
    doc.add(head, f"<{uri}>", "a", f"<{NP_SCHEMA}Nanopublication>")
    doc.add(head, f"<{uri}>", f"<{NP_SCHEMA}hasAssertion>", f"<{uri}#assertion>")
    doc.add(head, f"<{uri}>", f"<{NP_SCHEMA}hasProvenance>", f"<{uri}#provenance>")
    doc.add(head, f"<{uri}>", f"<{NP_SCHEMA}hasPublicationInfo>", f"<{uri}#pubinfo>")

    g_assert = doc.graph(f"<{uri}#assertion>")
    s_term = entity(assertion.get("subject") or "unspecified")
    o_term = value(assertion.get("object") or "", assertion.get("numbers") or [])
    doc.add(g_assert, s_term, relation(assertion["relation"]), o_term)
    doc.add(g_assert, f"<{uri}#assertion>", f"<{RDFS}label>",
            T.lit(assertion.get("text") or ""))
    for q in assertion.get("qualifiers") or []:
        doc.add(g_assert, f"<{uri}#assertion>", f"<{EX}qualifier>", T.lit(q))

    g_prov = doc.graph(f"<{uri}#provenance>")
    assert_node = f"<{uri}#assertion>"
    doc.add(g_prov, assert_node, f"<{PROV}wasDerivedFrom>", f"<{sid}>")
    for t in meta:
        doc.add(g_prov, *t)
    ev_node = f"<{uri}#evidence>"
    doc.add(g_prov, assert_node, f"<{SIO}SIO_000772>", ev_node)
    doc.add(g_prov, ev_node, "a", f"<{SIO}SIO_000001>")
    doc.add(g_prov, ev_node, f"<{DCT}source>", T.lit(ev.get("quote") or ""))
    doc.add(g_prov, ev_node, f"<{EX}page>",
            T.lit(str(ev.get("page") if ev.get("page") is not None else ""),
                  datatype=XSD + "integer"))
    doc.add(g_prov, ev_node, f"<{EX}blockId>", T.lit(str(ev.get("block_id") or "")))
    doc.add(g_prov, ev_node, f"<{EX}unitId>", T.lit(str(ev.get("unit_id") or "")))
    doc.add(g_prov, ev_node, f"<{EX}section>", T.lit(str(ev.get("section") or "")))
    if ev.get("char_start") is not None:
        doc.add(g_prov, ev_node, f"<{EX}charStart>",
                T.lit(str(ev["char_start"]), datatype=XSD + "integer"))
    if ev.get("char_end") is not None:
        doc.add(g_prov, ev_node, f"<{EX}charEnd>",
                T.lit(str(ev["char_end"]), datatype=XSD + "integer"))
    if assertion.get("confidence_basis"):
        doc.add(g_prov, assert_node, f"<{EX}confidenceBasis>",
                T.lit(assertion["confidence_basis"]))
    doc.add(g_prov, assert_node, f"<{EX}status>", T.lit(assertion.get("status") or "candidate"))

    g_pub = doc.graph(f"<{uri}#pubinfo>")
    doc.add(g_pub, f"<{uri}>", f"<{PROV}wasAttributedTo>", f"<{entity(agent)}>")
    doc.add(g_pub, f"<{uri}>", f"<{DCT}created>", T.lit(created, datatype=XSD + "date"))
    doc.add(g_pub, f"<{uri}>", f"<{DCT}license>", f"<{LICENSE}>")
    doc.add(g_pub, f"<{uri}>", f"<{EX}nanopubVersion>", T.lit("1.0.0"))
    doc.add(g_pub, entity(agent), f"<{RDFS}label>", T.lit(agent))

    return {"uri": uri, "hash": uri[len(NP_BASE) + 2:], "assertion": assertion,
            "document": doc, "triples": doc.count()}


def build_all(assertions: list[dict], source: dict, agent: str, created: str) -> tuple[str, list[dict]]:
    doc = T.Document()
    for p, ns in PREFIXES.items():
        doc.prefix(p, ns)
    built: list[dict] = []
    seen: set[str] = set()
    for a in assertions:
        one = build_one(a, source, agent, created)
        if one["hash"] in seen:
            one["duplicate_of"] = one["hash"]
            continue
        seen.add(one["hash"])
        for name, triples in one["document"].graphs:
            target = doc.graph(name)
            target.extend(triples)
        built.append({"uri": one["uri"], "hash": one["hash"], "triples": one["triples"]})
    return doc.serialize(), built
