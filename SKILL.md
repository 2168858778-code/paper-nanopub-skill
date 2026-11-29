---
name: weekly-skill
description: >-
  Turn a paper's claims into evidence-bound nanopublications: split a paragraph
  into single falsifiable assertions, bind each one to the exact source sentence
  and page, complete the citation chain (paper, authors, year, version,
  identifier), and export valid TriG whose four named graphs round-trip. Use when
  a task asks to extract assertions or claims from a paper, build a knowledge
  graph or RDF export, bind statements to evidence, or check whether a claim set
  is too coarse, unsupported or untraceable. 中文场景：断言抽取、断言拆解、证据绑定、
  Nanopublication 生成、RDF/TriG 导出、来源溯源、断言质量检查。
---

# Nanopublication: an assertion you can check, cite and parse

The topic asks four things, and this skill makes each of them a number:

| 题目要求 | 这个 skill 怎么保证 |
|---|---|
| **拆得细** 一段结论拆成各自可判真假的断言 | 在子句边界切（保护括号内的引用），动词映射到 15 个受控关系；`coarse` 计数：整段、多句、分号连句、无主/无宾、超长 |
| **对得上** 每条断言配最小证据片段 + 位置 | 每条必须带 `evidence.quote` + `unit_id` + 页码 + block；引文不在该段落、或短于 15 字符，一律 `unbound` |
| **追得回** 断言→证据→论文→作者→年份→版本 | `#provenance` 图里 `prov:wasDerivedFrom` + `dct:title/creator/issued/identifier/isVersionOf`；缺一项就 `unprovable` |
| **读得懂** 符合约定字段与序列化形态 | 每条断言产出 4 个命名图（head/assertion/provenance/pubinfo）的 TriG；用内置严格解析器**回读并比对三元组数** |

## What it does, and what it deliberately does not

It does **not** write your assertions for you. It:

1. **segments** the PDF into anchored paragraph units (columns in reading order,
   headers removed, page-break continuations linked);
2. **decomposes** each sentence into clause-level candidates, with subject /
   relation / object / qualifiers / numbers already filled in — and **counts the
   fragments it refused** instead of exporting them;
3. **builds** one nanopublication per assertion: four named graphs, content-hash
   URI, the full source chain in provenance;
4. **verifies** the set — granularity, evidence binding, invented numbers,
   metadata completeness, and a TriG round-trip;
5. **exports** `ASSERTIONS.md`, `assertions.tsv`, `EVIDENCE.md`, `nanopubs.trig`,
   `assertions.json`, `QA.md`.

## Requirements

Python 3.9+ and PyMuPDF (`python3 -m pip install pymupdf`; pdfplumber / poppler
`pdftotext` fall back with a visible `degraded` flag). **No RDF library is
required** — the TriG writer and its strict reader are part of the skill, so the
export can be validated where rdflib cannot be installed. No model, no network,
no credentials.

```bash
python3 "$SKILL_DIR/scripts/nanopub.py" doctor
```

## Five-minute path

```bash
# 1. PDF -> units + candidate assertions + guessed source metadata
python3 "$SKILL_DIR/scripts/nanopub.py" all paper.pdf -o work/ --agent you

# 2. curate work/assertions.json  (drop the weak ones, split the coarse ones,
#    fix subject/relation/object).  The candidate list is a proposal, not the answer.
#    Re-run from step 3 after editing.

# 3. build + check + export
python3 "$SKILL_DIR/scripts/nanopub.py" build  work/ --agent you --created 2026-11-29
python3 "$SKILL_DIR/scripts/nanopub.py" check  work/ --agent you --created 2026-11-29
python3 "$SKILL_DIR/scripts/nanopub.py" export work/ --agent you --created 2026-11-29
```

`check` exits non-zero unless the verdict is `pass`, and it names every offending
assertion, so the loop is: curate → check → fix what it names → check again.

Case directory (`/input/case.json` + `task.md` + PDF):

```bash
python3 "$SKILL_DIR/scripts/run_case.py" prepare --input /input --output /app/output
# ... curate /app/output/assertions.json ...
python3 "$SKILL_DIR/scripts/run_case.py" finish  --output /app/output --agent you
python3 "$SKILL_DIR/scripts/run_case.py" set assertion_count=20 --cite u0018 --output /app/output
python3 "$SKILL_DIR/scripts/run_case.py" check   --output /app/output
```

## Inputs and outputs

| path | what |
|-|-|
| `units.json` | paragraph units: `page`, `block_id`, `bbox`, `section`, `role`, `sentences` |
| `document.json` | the full parse: outline, tables, figures, coverage, uncertainties |
| `source.json` | paper metadata (`title`, `authors`, `year`, `identifier`, `version`, `uri`) — **guessed, then yours to correct** |
| `assertions.json` | **the file a human/agent curates** — one record per assertion |
| `nanopubs.trig` | four named graphs per assertion, TriG |
| `nanop-qa.json` | the verdict: summary, per-assertion flags, problems, `human_review` |
| `assertions.tsv` | one row per assertion, 13 columns, for a spreadsheet or DB |
| `ASSERTIONS.md` / `EVIDENCE.md` / `QA.md` | reviewer views: assertion table, evidence by page, check report |
| `result.json` | case answer: `case_id`, `status`, `result`, `nanopubs`, `artifacts`, `sources`, `uncertainty` |

An assertion record:

```jsonc
{
  "id": "a18",
  "text": "the drift coefficient does not exceed 0.8 %/K in the tested range",
  "subject": "the drift coefficient",
  "relation": "limited_to",           // must be in the controlled vocabulary
  "object": "0.8 %/K in the tested range",
  "qualifiers": ["in the tested range"],
  "numbers": ["0.8"],
  "evidence": {"quote": "The drift coefficient does not exceed 0.8 %/K in the tested range.",
               "unit_id": "u0018", "page": 1, "block_id": "b18",
               "section": "3 Results"},
  "confidence_basis": "direct: the sentence states it",
  "status": "curated"
}
```

## The export

```trig
@prefix np:   <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dct:  <http://purl.org/dc/terms/> .
@prefix sio:  <http://semanticscience.org/resource/> .

<https://w3id.org/np/RA...> {                      # head
  <…/RA...> a np:Nanopublication ;
            np:hasAssertion <…/RA...#assertion> ;
            np:hasProvenance <…/RA...#provenance> ;
            np:hasPublicationInfo <…/RA...#pubinfo> .
}
<…/RA...#assertion> {                             # the claim
  <…/terms/the_drift_coefficient> <…/relation/limited_to> "0.8 %/K in the tested range" .
  <…/RA...#assertion> rdfs:label "…" ; ex:qualifier "in the tested range" .
}
<…/RA...#provenance> {                            # the chain
  <…/RA...#assertion> prov:wasDerivedFrom <https://doi.org/10.0000/…> ;
                      sio:SIO_000772 <…/RA...#evidence> .
  <https://doi.org/…> dct:title "…" ; dct:creator <…#author1> ; dct:issued "2026"^^xsd:gYear ;
                      dct:identifier "…" ; dct:isVersionOf "v1" .
  <…/RA...#evidence> dct:source "the quoted sentence" ; ex:page 1 ;
                     ex:blockId "b18" ; ex:unitId "u0018" ; ex:section "3 Results" .
}
<…/RA...#pubinfo> {                               # who/when/licence
  <…/RA...> prov:wasAttributedTo <…/terms/agent> ; dct:created "2026-11-29"^^xsd:date ;
            dct:license <https://creativecommons.org/licenses/by/4.0/> .
}
```

The nanopublication URI is `RA` + the first 32 hex characters of a SHA-256 over
the canonical assertion, source and evidence. It is **computed locally, in the
trusty-URI style, and is not registered on any nanopublication server** — said
plainly because a fabricated trusty value would be worse than an honest local one.

## The four checks, in detail

**拆得细 — granularity.** Rejected and reported: the whole paragraph when the unit
has more than one sentence; more than one sentence in one assertion (`. ` followed
by a capital); a `;` outside parentheses; an empty subject or object; more than
320 characters. The decomposer protects parenthesised spans before splitting,
because `(Peters et al., 2018a; Radford et al., 2018)` is one citation, not two
claims — without that rule one sentence became four fragments.

**对得上 — binding.** The quote must be present, at least 15 characters, at most
800, and a normalised substring of the unit it points at. A paraphrase presented
as a quote therefore fails. `page` and `block_id` are required; together with
`unit_id` they resolve to a bounding box in `units.json`.

**追得回 — provenance.** `title`, at least one `authors` entry, `year`,
`identifier` and `version` must all be present, and the TriG must contain one
`prov:wasDerivedFrom` and one `sio:SIO_000772` per assertion.

**读得懂 — serialisation.** The TriG is parsed back with a strict reader of the
subset the writer emits (no `;`/`,` shorthand, no collections); unbalanced braces,
duplicate triples and unresolvable prefixes are errors. The parsed triple count
must equal the built count, and the graph counts must be four per assertion.

## Design decisions worth arguing about

1. **Fragments are counted, not exported.** Emitting a clause with no verb found
   as `reports_value` with an empty object turned a 327-unit paper into 702
   candidates, 85 % of them noise. Now they are reported as
   `skipped_fragments` and the candidate list is usable.
2. **A controlled vocabulary, not free-text predicates.** Fifteen relations, and
   the checker rejects anything else. Free text predicates are unmergeable across
   papers, which is the whole point of the format.
3. **Every number in an assertion must be a number the paper prints.** One
   directional: omitting a value is fine, inventing one turns the verdict into
   `invented`.
4. **The reader is part of the skill.** An exporter that trusts a library can emit
   invalid TriG and never notice; here the export is parsed back with the same
   strictness the reviewer would apply.
5. **The checker is tested against itself.** Ten defects (whole paragraph,
   semicolon, missing quote, quote not in unit, invented number, unknown
   relation, missing author, empty object, truncated TriG, duplicate) must each
   be caught, or a `pass` means nothing.

## Limits

* It does not judge whether an assertion is *true*, only whether it is atomic,
  anchored, traced and parseable.
* Relation assignment is pattern-based; a sentence whose verb is not in the
  vocabulary is skipped rather than mislabelled.
* `has_property` (copular claims) is the most common fallback and often the
  least interesting — curation is expected, and the rubric's 20-assertion
  sample is curated by hand.
* A nanopublication URI is local; publishing it needs a nanopub server and is
  out of scope.
* Tables and figure captions are available as units but their internal cells are
  not decomposed into assertions.

## Failure handling

| symptom | cause | action |
|-|-|-|
| exit 4, `unreadable` / `not_a_pdf` | truncated download / HTML page | re-fetch |
| `units=0` | scan without a text layer | OCR, or read rendered pages and say so |
| `overall: too_coarse` | paragraph / multi-sentence / `;` / empty side | split the clause, one claim per assertion |
| `overall: unbound` | missing quote, quote not in unit, no page/block | quote verbatim, fill the position |
| `overall: invented` | a number the paper never printed | remove it or cite the unit that has it |
| `overall: unprovable` | authors/year/identifier missing | correct `source.json`, then rebuild |
| `overall: unparseable` / `malformed` | TriG does not balance or the graph counts differ | rebuild; do not hand-edit the TriG |

## Minimum example

```bash
$ python3 "$SKILL_DIR/scripts/nanopub.py" all examples/demo.pdf -o /tmp/np --agent you
OK units=29 paragraphs=29 sentences=29 sections=6 chars=1892
OK assertions=17 units=16 skipped_fragments=8 with_qualifier=4 with_number=6
OK nanopublications=17 triples=520
OK overall=pass … round_trip=True

$ python3 examples/run_example.py
EXAMPLE OK  assertions=20 nanopublications=20 triples=612 round_trip=True verdict=pass
```

*(示意输出 — from the fixture in `examples/`, not a graded case.)* The 20 curated
assertion samples are in `examples/demo_assertions.json`.

More: `references/assertion-schema.md` (every field),
`references/relations.md` (the controlled vocabulary),
`references/method.md` (thresholds and the failures that set them),
`references/limitations.md`, `references/troubleshooting.md`.
