# Nanopublication — assertions you can check, cite and parse

**Challenge:** `product-arena-09-0e8befd4` — 阅读14｜Nanopublication
**Entry point:** [`SKILL.md`](SKILL.md)

A paragraph goes in; single falsifiable assertions come out, each bound to the
sentence that supports it, wrapped in a four-graph nanopublication whose TriG
round-trips. The four things the topic asks for are numbers in `nanop-qa.json`,
not adjectives.

## Quick start

```bash
python3 -m pip install pymupdf
python3 scripts/nanopub.py doctor
python3 examples/run_example.py                       # fixture + 20 assertions + 9 injected faults

python3 scripts/nanopub.py all paper.pdf -o work/ --agent you   # segment + decompose + build + check + export
#  ... curate work/assertions.json ...
python3 scripts/nanopub.py check work/ --agent you --created 2026-11-29
python3 scripts/nanopub.py export work/ --agent you --created 2026-11-29
```

Case directory (`/input/case.json` + `task.md` + PDF):

```bash
python3 scripts/run_case.py prepare --input /input --output /app/output
python3 scripts/run_case.py finish  --output /app/output --agent you
python3 scripts/run_case.py set assertion_count=20 --cite u0018 --output /app/output
python3 scripts/run_case.py check   --output /app/output
```

## Layout

| path | what |
|-|-|
| `SKILL.md` | the skill: when to use, commands, the four checks, limits |
| `scripts/nanopub.py` | CLI: `doctor`, `segment`, `decompose`, `build`, `check`, `export`, `all`, `selftest` |
| `scripts/run_case.py` | case runner: `prepare`, `finish`, `set`, `check` |
| `scripts/nanop/decompose.py` | clause splitting, subject/relation/object, controlled vocabulary, qualifiers |
| `scripts/nanop/build.py` | assertion → four named graphs, content-hash URI |
| `scripts/nanop/trig.py` | TriG writer + strict reader (no rdflib needed) |
| `scripts/nanop/verify_np.py` | granularity, binding, numbers, metadata, round-trip + self-test |
| `scripts/nanop/` (engine) | `engines` `layout` `blocks` `tables` `emit` `pipeline` `units` `protect` |
| `references/assertion-schema.md` | every field of every file |
| `references/relations.md` | the 17-relation controlled vocabulary and how verbs map |
| `references/method.md` | algorithms, thresholds, and the six rules a failure set |
| `references/limitations.md` · `references/troubleshooting.md` | what is not judged · symptom → cause → action |
| `examples/demo_assertions.json` | **20 curated assertion samples** |
| `examples/make_demo.py` | the claim fixture those samples cite |
| `examples/run_example.py` | the regression gate |

## Measured, not asserted

| what | result |
|-|-|
| Fixture, 20 curated assertions | **20 nanopublications · 612 triples · round-trip true · verdict `pass`**; coarse 0, unbound 0, invented 0, unprovable 0, duplicate 0, structure 0 |
| Graph shape | 20 head + 20 assertion + 20 provenance + 20 pubinfo |
| 9 injected defects (whole paragraph, `;` in one claim, missing quote, quote not in unit, invented number, unknown relation, missing author, empty object, truncated TriG) | **9/9 caught**, and the clean set still passes |
| `nanopub.py selftest` | 10/10 |
| Decomposition on the fixture (29 units, 23 claim sentences) | 17 candidates from 16 units, **8 fragments refused and reported** |
| BERT, 16 pages, two columns | 327 units → **270 candidates from 113 units**, 383 fragments refused, 5 flagged; build = 270 nanopublications / **8 130 triples**, round-trip true; `check` refuses with `coarse=18` until curated |
| French lecture notes | segments cleanly — the layout and unit layers are language-agnostic |

## The four questions, and where each is answered

* **拆得细 — granularity.** The decomposer masks parenthesised spans, then splits on
  `;` and on coordinating conjunctions where the right side is a real clause. The
  checker rejects: the whole paragraph, more than one sentence in one assertion, a
  `;` outside parentheses, an empty subject or object, more than 320 characters.
  Clauses with no mapped verb are **not emitted** — they are counted in
  `skipped_fragments`. That single rule took a 327-unit paper from 702 candidates
  (592 of them `no_object`) to 270 usable ones.
* **对得上 — binding.** Every assertion carries `evidence.quote` plus `unit_id`,
  `page`, `block_id`. The quote must be 15–800 characters and a normalised
  substring of the cited unit, so a paraphrase cannot pose as a quotation.
* **追得回 — provenance.** `prov:wasDerivedFrom` the paper; the paper's `dct:title`,
  `dct:creator` (one per author), `dct:issued`, `dct:identifier`,
  `dct:isVersionOf`; `sio:SIO_000772` to an evidence node with the quote and its
  position. Missing any of those is `unprovable`.
* **读得懂 — serialisation.** Four named graphs per assertion, TriG, deterministic
  subset, and the export is **parsed back** with a strict reader: unbalanced
  braces, duplicate triples and unresolvable prefixes are errors, and the parsed
  triple count must equal the built count.

## Design decisions worth arguing about

1. **Refusals are counted.** A candidate list that hides its own garbage is worse
   than a short list that says how many clauses it could not use.
2. **A controlled vocabulary.** 17 relations; `build` refuses anything else. A
   free-text predicate cannot be merged across papers, which is the point of the
   format.
3. **Numbers are checked one-directionally.** Omitting a value is fine; printing
   one the paper never printed is `invented`.
4. **The reader is part of the skill.** An exporter that trusts a library can emit
   invalid TriG and never notice. Mine emitted a bare IRI once — caught by its own
   reader, fixed at the single point where triples are added.
5. **The URI is honest.** `RA…` is a SHA-256 content hash in the trusty style,
   computed locally and **never registered**. Publishing needs a server; the docs
   say so rather than implying otherwise.

## Requirements

Python 3.9+ and PyMuPDF (preferred; pdfplumber / poppler fall back with a visible
`degraded` flag). **No RDF library required.** No model, no network, no
credentials. Verified: Python 3.12.14, PyMuPDF 2.2, Windows 11.

---

## Repository

Public: <https://github.com/2168858778-code/paper-nanopub-skill>

`README.md`, `SKILL.md` and `submission.zip` (the runnable tree, byte identical to
the submitted bundle).

## Change log

* `1.0.0` — clause decomposition with a 17-relation vocabulary, evidence binding,
  four-graph nanopublications with content-hash URIs, strict TriG reader,
  six-part verification, `assertions.tsv` / `ASSERTIONS.md` / `EVIDENCE.md`
  exports, `run_case.py`, 20 curated samples and a 9-fault regression gate.
* fixes during bring-up: parenthesised citation lists were being split into
  fragments; unmatched verbs defaulted to `reports_value` with an empty object
  (702 candidates, 85 % noise); bare IRIs were emitted without angle brackets;
  the head graph was looked for under a `#head` suffix; a `;` inside parentheses
  was counted as two claims; the copular fallback ranked too early and swallowed
  every specific relation.
