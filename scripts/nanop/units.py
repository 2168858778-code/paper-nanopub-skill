"""Translation units: the addressable paragraphs a translation is delivered in.

A unit is one paragraph from the source document, carrying the anchors needed to
argue about it later (page, block id, bbox, section path) and the links that
survive a page break.  Units are what the glossary, the batch briefs, the
checker and the bilingual render all agree on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import protect as P

TRANSLATABLE = {"title", "abstract", "body", "heading", "list_item",
                "figure_caption", "table_caption", "footnote", "reference"}
SKIP = {"formula", "equation_number", "authors"}

MAX_UNIT_CHARS = 1400
CONTACT = re.compile(r"(@[\w.-]+\.\w+|https?://)")


@dataclass
class Unit:
    unit_id: str
    para_no: int
    role: str
    section: str
    section_level: int | None
    page: int
    block_id: str
    bbox: list[float]
    text: str
    continues: bool
    sentences: list[str] = field(default_factory=list)
    protected: dict[str, list[str]] = field(default_factory=dict)
    masked: str = ""
    parent: str | None = None
    part: int = 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id, "para_no": self.para_no, "part": self.part,
            "parent": self.parent, "role": self.role, "section": self.section,
            "section_level": self.section_level, "page": self.page,
            "block_id": self.block_id, "bbox": self.bbox,
            "continues_previous_page": self.continues, "text": self.text,
            "sentences": self.sentences, "n_sentences": len(self.sentences),
            "n_chars": len(self.text), "protected": self.protected,
        }


def _is_contact_line(text: str) -> bool:
    """An e-mail / URL block is not prose and must not be sent to a translator."""
    if len(text) > 160:
        return False
    return bool(CONTACT.search(text))


def _merge_titles(blocks: list[dict]) -> list[dict]:
    """A wrapped title arrives as several blocks; it is one translation unit."""
    out: list[dict] = []
    for b in blocks:
        if b.get("role") == "title" and out and out[-1].get("role") == "title":
            prev = out[-1]
            prev["text"] = (prev.get("text", "") + " " + (b.get("text") or "")).strip()
            pb, bb = prev.get("bbox") or [0, 0, 0, 0], b.get("bbox") or [0, 0, 0, 0]
            if len(pb) == 4 and len(bb) == 4:
                prev["bbox"] = [min(pb[0], bb[0]), min(pb[1], bb[1]),
                                max(pb[2], bb[2]), max(pb[3], bb[3])]
            continue
        out.append(dict(b))
    return out


def section_path(headings: list[dict], block_index: int) -> tuple[str, int | None]:
    best = ("", None)
    for h in headings:
        if h.get("block_index", -1) <= block_index:
            num = h.get("number") or ""
            best = ((num + " " + h["text"]).strip(), h.get("level"))
        else:
            break
    return best


def build(doc: dict, heading_levels: dict[str, int] | None = None) -> dict[str, Any]:
    """Turn a parsed document into translation units."""
    blocks = _merge_titles(doc.get("blocks", []))

    heads = []
    for i, b in enumerate(blocks):
        if b.get("role") == "heading" or b.get("heading_level"):
            heads.append({"block_index": i, "text": b.get("text", ""),
                          "number": b.get("number"), "level": b.get("heading_level")})

    units: list[Unit] = []
    para_no = 0
    skipped = {"contact": 0, "role": 0, "short": 0}

    for i, b in enumerate(blocks):
        role = b.get("role") or "body"
        if role in SKIP or role not in TRANSLATABLE:
            skipped["role"] += 1
            continue
        text = (b.get("text") or "").strip()
        if not text or len(text) < 2:
            skipped["short"] += 1
            continue
        if _is_contact_line(text):
            skipped["contact"] += 1
            continue

        para_no += 1
        sec, lvl = section_path(heads, i)
        pr = P.extract(text)
        masked = _mask(text, pr)
        sentences = P.split_sentences(text, masked)
        base_id = f"u{para_no:04d}"
        chunks = _split_long(text, sentences)

        if len(chunks) == 1:
            units.append(Unit(
                unit_id=base_id, para_no=para_no, role=role, section=sec,
                section_level=lvl, page=b.get("page", 0), block_id=b.get("block_id", ""),
                bbox=b.get("bbox") or [], text=text,
                continues=bool(b.get("continues_previous_page")),
                sentences=sentences, protected=pr.required_values(), masked=masked,
            ))
        else:
            for k, chunk in enumerate(chunks, 1):
                cp = P.extract(chunk)
                units.append(Unit(
                    unit_id=f"{base_id}.{k}", para_no=para_no, part=k, parent=base_id,
                    role=role, section=sec, section_level=lvl,
                    page=b.get("page", 0), block_id=b.get("block_id", ""),
                    bbox=b.get("bbox") or [], text=chunk,
                    continues=bool(b.get("continues_previous_page")) and k == 1,
                    sentences=P.split_sentences(chunk, _mask(chunk, cp)),
                    protected=cp.required_values(), masked=_mask(chunk, cp),
                ))

    sections: list[str] = []
    for u in units:
        if u.section and (not sections or sections[-1] != u.section):
            sections.append(u.section)

    return {
        "schema": "xl8-units/1.0",
        "source": doc.get("input", {}),
        "meta": doc.get("meta", {}),
        "stats": {
            "units": len(units),
            "paragraphs": len({u.para_no for u in units}),
            "sentences": sum(len(u.sentences) for u in units),
            "chars": sum(len(u.text) for u in units),
            "sections": len(sections),
            "continues": sum(1 for u in units if u.continues),
            "skipped": skipped,
        },
        "sections": sections,
        "units": [u.as_dict() for u in units],
    }


def _mask(text: str, pr: P.Protection) -> str:
    """Replace protected spans with placeholders so sentence splitting is safe."""
    if not pr.spans:
        return text
    out, cur = [], 0
    for s in sorted(pr.spans, key=lambda x: x.start):
        if s.start < cur:
            continue
        out.append(text[cur:s.start])
        out.append(f"⟦{s.kind.upper()}⟧")
        cur = s.end
    out.append(text[cur:])
    return "".join(out)


def _split_long(text: str, sentences: list[str]) -> list[str]:
    """Split a very long paragraph at sentence boundaries, never mid-sentence."""
    if len(text) <= MAX_UNIT_CHARS or len(sentences) < 2:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    size = 0
    for s in sentences:
        if cur and size + len(s) > MAX_UNIT_CHARS:
            chunks.append(" ".join(cur))
            cur, size = [s], len(s)
        else:
            cur.append(s)
            size += len(s) + 1
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def load_batches(units_doc: dict, target_chars: int = 3500) -> list[dict[str, Any]]:
    """Pack units into batches small enough for one model call."""
    batches: list[dict] = []
    cur: list[dict] = []
    size = 0
    for u in units_doc["units"]:
        n = len(u["text"])
        if cur and size + n > target_chars:
            batches.append({"units": cur})
            cur, size = [], 0
        cur.append(u)
        size += n
    if cur:
        batches.append({"units": cur})
    for i, b in enumerate(batches, 1):
        b["batch_id"] = f"b{i:02d}"
        b["chars"] = sum(len(u["text"]) for u in b["units"])
        b["sections"] = sorted({u["section"] for u in b["units"] if u["section"]})
    return batches
