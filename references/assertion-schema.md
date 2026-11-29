# Field dictionary

Every field of every file the skill reads or writes. Types are JSON types; `req`
means the checker fails without it.

## `source.json` — the paper

| field | type | req | meaning |
|-|-|-|-|
| `title` | string | ✔ | as printed on the paper |
| `authors` | string[] | ✔ | at least one; `dct:creator` is emitted per entry |
| `year` | int | ✔ | publication year; `dct:issued` as `xsd:gYear` |
| `identifier` | string | ✔ | DOI, `arXiv:…`, or `local:<filename>` |
| `version` | string | ✔ | `v1`, `v2`, `preprint`, … ; `dct:isVersionOf` |
| `uri` | string? | | the resolvable IRI; derived from the DOI / arXiv id when guessed |

`segment` writes a first guess; correct it before `build`. The guess reads a DOI
and an arXiv id from page 1 and the filename, and a year from the first three
pages, falling back to the arXiv id prefix (`1810.04805` → 2018).

## `assertions.json` — the curated set

Top level: `schema`, `source`, `assertions[]`, `nanopublications[]` (after build).

| field | type | req | meaning |
|-|-|-|-|
| `id` | string | | `a01`, `a02`, … assigned by `decompose`, stable across edits |
| `text` | string | ✔ | the assertion, as a sentence fragment; ≤ 320 chars |
| `subject` | string | ✔ | what the claim is about |
| `relation` | string | ✔ | one of `references/relations.md` |
| `object` | string | ✔ | what is claimed about the subject |
| `qualifiers` | string[] | | conditions and scope lifted from the sentence (`at 298 K`, `only when …`) |
| `numbers` | string[] | | the values the assertion rests on |
| `evidence.quote` | string | ✔ | verbatim sentence, 15–800 chars |
| `evidence.unit_id` | string | ✔ | `u0018` — resolves to page + bbox in `units.json` |
| `evidence.page` | int | ✔ | 1-based |
| `evidence.block_id` | string | ✔ | the layout block the sentence sits in |
| `evidence.section` | string | | the heading path |
| `confidence_basis` | string | | why this is believed *as extracted* (`direct: the sentence states it`) |
| `status` | string | | `candidate` (from `decompose`) · `curated` (a human/agent edited it) · `inferred` |
| `flags` | string[] | | what `decompose` was unsure about |

The `evidence.quote` is what makes the record checkable: it is compared with the
unit's own text, so a paraphrase cannot pass as a quotation.

## `nanop-qa.json` — the verdict

`summary`:

| field | meaning |
|-|-|
| `assertions`, `unique` | records submitted / distinct after canonicalisation |
| `relations` | how many relation types are used |
| `with_qualifier` | assertions that kept a condition |
| `triples` | triples parsed back out of the TriG |
| `round_trip` | parsed count == built count |
| `graphs` | `{head, assertion, provenance, pubinfo}` counts; each must equal `unique` |
| `coarse` | granularity problems |
| `unbound` | evidence problems |
| `invented` | numbers not in the paper |
| `unprovable` | missing source metadata / derivation triples |
| `duplicate` | same canonical form twice |
| `structure` | TriG / vocabulary problems |
| `parse_error` | the reader's message, when the TriG does not parse |
| `overall` | `pass` · `too_coarse` · `unbound` · `invented` · `unprovable` · `duplicate` · `malformed` · `unparseable` |

`problems`: one list per category, each entry `"<id>: <what is wrong>"`.
`assertions[]`: per record — `id`, `relation`, `chars`, `quote_chars`, `flags`.
`human_review[]`: `where`, `reason`, `action` — the work list.

## `assertions.tsv` — the flat export

`id, text, subject, relation, object, qualifiers, numbers, status, page,
block_id, unit_id, nanopub, quote`

One row per assertion, tab separated, no embedded tabs (they are normalised to
spaces). This is the file to load into a spreadsheet, a database, or a comparison
across papers.

## `nanopubs.trig` — the serialisation

Four named graphs per nanopublication, in this order: head, assertion, provenance,
publication info. Prefixes used: `np`, `prov`, `dct`, `sio`, `rdfs`, `xsd`, `ex`,
`rel`. The reader accepts exactly this subset — `@prefix`, named graph blocks,
IRIs, prefixed names, blank nodes, literals with `@lang` or `^^<datatype>` — and
rejects anything else, including unbalanced braces and duplicate triples.

## `result.json` — the case answer

| field | meaning |
|-|-|
| `case_id`, `status`, `status_reason` | `success` / `partial` / `cannot_answer` |
| `input` | `input_dir`, `case_json`, `pdf`, `task_chars`, `contract_fields[]` |
| `result` | one key per `output_contract` field |
| `nanopubs` | `units`, `sentences`, `sections`, `candidates`, `source`, then after `finish`: `overall`, `assertions`, `unique`, `relations`, `triples`, `round_trip`, `graphs` |
| `evidence` | per contract field: `[{ref, resolved}]`; a ref is a `unit_id` or `p3:b12` |
| `artifacts` | pointers to the TriG, JSON, TSV, MD and QA files |
| `sources` | the PDF and its page count |
| `uncertainty` | every QA problem, as `{code, detail}` |
| `change_log` | `prepare` / `finish` / `set` |
