"""A small, strict TriG/N-Triples writer and reader.

Why not rdflib: it is not installed here, the exporter has to run with nothing but
the standard library, and a validator that *round-trips its own output* is more
useful than one that trusts a library.  The subset is deliberately narrow:

  * `@prefix p: <iri> .`
  * `<graph> { triple triple }`  (TriG named graphs)
  * subjects/objects: `<iri>`, `_:blank`, `"literal"`, `"literal"@lang`,
    `"literal"^^<iri>`, and the bare prefixed names `p:local`
  * `;` and `,` shorthand is written but not parsed (the writer never emits it)

Anything outside the subset is a parse error, which is what we want: a broken
export must fail loudly, not silently produce fewer triples.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

PNAME = re.compile(r"^([A-Za-z][\w.\-]*)\.?([\w\-.]*)$")


class TrigError(ValueError):
    pass


# --------------------------------------------------------------------------- #
# terms
# --------------------------------------------------------------------------- #

def iri(value: str) -> str:
    if not (value.startswith("http://") or value.startswith("https://")
            or value.startswith("urn:")):
        raise TrigError(f"not an absolute IRI: {value!r}")
    return f"<{value}>"


def blank(value: str) -> str:
    return "_: " .replace(" ", "") + value.lstrip("_:")


def lit(value: str, lang: str | None = None, datatype: str | None = None) -> str:
    esc = (str(value).replace("\\", "\\\\").replace('"', '\\"')
           .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
    out = f'"{esc}"'
    if lang:
        out += f"@{lang}"
    elif datatype:
        out += f"^^<{datatype}>"
    return out


def prefixed(p: str, local: str) -> str:
    if not re.fullmatch(r"[\w\-.]*", local):
        raise TrigError(f"prefixed name local part is not safe: {local!r}")
    return f"{p}:{local}"


# --------------------------------------------------------------------------- #
# writer
# --------------------------------------------------------------------------- #

@dataclass
class Triple:
    s: str
    p: str
    o: str

    def line(self, indent: str = "  ") -> str:
        return f"{indent}{self.s} {self.p} {self.o} ."


def _bracket(term: str) -> str:
    t = (term or "").strip()
    if not t or t.startswith("<") or t.startswith('"') or t.startswith("_:"):
        return t
    if t.startswith("http://") or t.startswith("https://") or t.startswith("urn:"):
        return f"<{t}>"
    return t


class Document:
    def __init__(self) -> None:
        self.prefixes: dict[str, str] = {}
        self.graphs: list[tuple[str, list[Triple]]] = []

    def prefix(self, p: str, ns: str) -> None:
        self.prefixes[p] = ns

    def graph(self, name: str) -> list[Triple]:
        g: list[Triple] = []
        self.graphs.append((name, g))
        return g

    def add(self, graph: list[Triple], s: str, p: str, o: str) -> None:
        # a bare IRI is not legal TriG; normalise here so no caller can emit one
        graph.append(Triple(_bracket(s), _bracket(p), _bracket(o)))

    def serialize(self) -> str:
        out: list[str] = []
        for p, ns in self.prefixes.items():
            out.append(f"@prefix {p}: <{ns}> .")
        out.append("")
        for name, triples in self.graphs:
            out.append(f"{name} {{")
            for t in triples:
                out.append(t.line())
            out.append("}")
            out.append("")
        return "\n".join(out).rstrip() + "\n"

    def count(self) -> int:
        return sum(len(t) for _, t in self.graphs)


# --------------------------------------------------------------------------- #
# reader
# --------------------------------------------------------------------------- #

@dataclass
class ParsedTriple:
    s: str
    p: str
    o: str
    graph: str

    def key(self) -> tuple[str, str, str, str]:
        return (self.graph, self.s, self.p, self.o)


def _split_statements(text: str) -> list[str]:
    """Split on '.' that is outside <>, outside quotes and not a decimal point."""
    statements: list[str] = []
    buf: list[str] = []
    in_iri = in_str = escaped = False
    i = 0
    while i < len(text):
        ch = text[i]
        if in_str:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == "<" and not in_iri:
            in_iri = True
            buf.append(ch)
            i += 1
            continue
        if ch == ">" and in_iri:
            in_iri = False
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_iri:
            in_str = True
            buf.append(ch)
            i += 1
            continue
        if ch == "." and not in_iri:
            nxt = text[i + 1] if i + 1 < len(text) else " "
            prev = text[i - 1] if i else " "
            if (nxt in " \n\r\t" or i + 1 == len(text)) and not prev.isdigit():
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
                i += 1
                continue
        if ch == "{":
            stmt = "".join(buf).strip()
            buf = []
            statements.append("{ " + stmt)
            i += 1
            continue
        if ch == "}":
            stmt = "".join(buf).strip()
            buf = []
            if stmt:
                statements.append("} " + stmt if stmt.startswith(")") else stmt)
            statements.append("}")
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def parse(text: str) -> list[ParsedTriple]:
    prefixes: dict[str, str] = {}
    out: list[ParsedTriple] = []
    graph = "default"
    depth = 0
    for raw in text.splitlines():
        for stmt in _split_statements(raw):
            s = stmt.strip()
            if not s:
                continue
            m = re.match(r"@prefix\s+([A-Za-z][\w.\-]*):\s*<([^>]+)>", s) or \
                re.match(r"PREFIX\s+([A-Za-z][\w.\-]*):\s*<([^>]+)>", s, re.I)
            if m:
                prefixes[m.group(1)] = m.group(2)
                continue
            if s == "{":
                raise TrigError("graph block without a name")
            if s.startswith("{ "):
                name = s[2:].strip()
                if not name:
                    raise TrigError("graph block without a name")
                graph = _expand(name, prefixes)
                depth += 1
                continue
            if s == "}":
                if depth == 0:
                    raise TrigError("unbalanced '}': no open graph block")
                depth -= 1
                graph = "default"
                continue
            if re.match(r"^[A-Za-z][\w.\-]*:\s*<", s) and s.count(" ") == 1 and not s.endswith("."):
                continue
            parts = _split_terms(s)
            if len(parts) != 3:
                raise TrigError(f"expected 3 terms, got {len(parts)}: {s[:90]!r}")
            out.append(ParsedTriple(_term(parts[0], prefixes), _term(parts[1], prefixes),
                                    _term(parts[2], prefixes), graph))
    if depth != 0:
        raise TrigError(f"unbalanced graph blocks: {depth} left open")
    uniq = {(t.graph, t.s, t.p, t.o) for t in out}
    if len(uniq) != len(out):
        raise TrigError(f"{len(out) - len(uniq)} duplicate triple(s)")
    return out


def _split_terms(statement: str) -> list[str]:
    terms: list[str] = []
    buf: list[str] = []
    in_iri = in_str = escaped = False
    for ch in statement:
        if in_str:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == "<" and not in_iri:
            in_iri = True
            buf.append(ch)
            continue
        if ch == ">" and in_iri:
            in_iri = False
            buf.append(ch)
            continue
        if ch == '"' and not in_iri:
            in_str = True
            buf.append(ch)
            continue
        if ch.isspace() and not in_iri and not in_str:
            if buf:
                terms.append("".join(buf))
                buf = []
            continue
        buf.append(ch)
    if buf:
        terms.append("".join(buf))
    return terms


RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"


def _term(tok: str, prefixes: dict[str, str]) -> str:
    tok = tok.strip()
    if tok == "a":
        return RDF_TYPE
    if tok.startswith("<") and tok.endswith(">"):
        return tok[1:-1]
    if tok.startswith("_:"):
        return tok
    if tok.startswith('"'):
        return tok
    return _expand(tok, prefixes)


def _expand(tok: str, prefixes: dict[str, str]) -> str:
    if tok.startswith("<") and tok.endswith(">"):
        return tok[1:-1]
    if tok == "a":
        return RDF_TYPE
    if ":" in tok:
        pre, local = tok.split(":", 1)
        if pre in prefixes:
            return prefixes[pre] + local
        if pre in ("http", "https", "urn"):
            return tok
    if tok.startswith("http") or tok.startswith("urn:"):
        return tok
    raise TrigError(f"cannot resolve term {tok!r} (unknown prefix?)")


# --------------------------------------------------------------------------- #
# helpers used by the verifier
# --------------------------------------------------------------------------- #

def graphs(triples: Iterable[ParsedTriple]) -> dict[str, list[ParsedTriple]]:
    out: dict[str, list[ParsedTriple]] = {}
    for t in triples:
        out.setdefault(t.graph, []).append(t)
    return out


def literal_text(o: str) -> str | None:
    """The text of a literal term, or None if it is an IRI/bnode."""
    if not o.startswith('"'):
        return None
    out: list[str] = []
    escaped = False
    for ch in o[1:]:
        if escaped:
            out.append({"n": "\n", "r": "\r", "t": "\t"}.get(ch, ch))
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            break
        out.append(ch)
    return "".join(out)


def is_literal(o: str) -> bool:
    return o.startswith('"')
