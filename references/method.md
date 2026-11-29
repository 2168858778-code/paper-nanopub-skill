# How it works, and why each threshold is what it is

## 1. PDF layer (reused)

`nanop/engines|layout|blocks|tables|emit|pipeline` is the author's `pdfstruct`
engine: an engine ladder (PyMuPDF → pdfplumber → `pdftotext -bbox-layout` → raw
stream decoder), per-row gutter clustering for two-column pages, banded reading
order, repeating header/footer removal, a character audit. On a 16-page
two-column paper it reports 0 unplaced characters — which is what makes "the quote
is on page 3, block b9" a fact rather than a guess.

## 2. Units (`nanop/units.py`)

One unit per paragraph, with `unit_id`, `page`, `block_id`, `bbox`, `section`,
`role`, `sentences`, `continues_previous_page`. Units are the evidence space: a
quote is only accepted if it is a normalised substring of the unit it cites.

## 3. Decomposition (`nanop/decompose.py`)

**Splitting.** First mask parenthesised spans, then split on `;` and on
coordinating conjunctions where the right-hand side looks like a full clause (≥4
words and a finite verb). Then unmask.

**Relation.** Patterns in specificity order (`references/relations.md`).

**Subject / object.** The clause is cut at the matched verb phrase; the left side
is the subject, the right side the object (prepositional tails stay in the object
— `by 3 %`, `from 280 to 400 K`).

**Qualifiers.** Condition patterns (`only when`, `at …`, `after N`, `between … and
…`, `when`, `if`, `where`) produce at most four fragments, each ±12/40 characters
around the match.

**Refusal.** A clause with no mapped verb, or with an empty subject or object, is
**not emitted**. It is appended to `skipped` and reported as
`skipped_fragments`. This is the single most important decision in the module:

> The first version defaulted an unmatched verb to `reports_value` with an empty
> object. A 327-unit paper produced 702 candidates, 592 of them `no_object`.
> Counting refusals instead of exporting them took the same paper to 270
> candidates with the object present in all of them.

## 4. Nanopublication (`nanop/build.py`)

Four named graphs per assertion — head, assertion, provenance, publication info —
following the Nanopublication Guidelines. Provenance carries the whole chain:
`prov:wasDerivedFrom` the paper, the paper's `dct:title/creator/issued/identifier/
isVersionOf`, and `sio:SIO_000772` to an evidence node holding the quoted sentence
plus `ex:page`, `ex:blockId`, `ex:unitId`, `ex:section`, and optional character
offsets.

The URI is `https://w3id.org/np/RA<32 hex>` — the first 32 hex characters of
SHA-256 over `text ␟ subject ␟ relation ␟ object ␟ qualifiers ␟ quote ␟ unit_id ␟
identifier ␟ version`. Same assertion, same URI; edit any part and it moves. It is
computed locally and **never registered**, which the SKILL.md says in as many
words.

## 5. Serialisation (`nanop/trig.py`)

A writer plus a strict reader for the subset the writer emits. The writer brackets
bare IRIs at the single point where triples are added, so no caller can emit one:

> The first version let `entity()` return a bare IRI. The export contained
> `https://w3id.org/np/terms/thermal_drift` with no angle brackets — invalid TriG
> that a permissive parser would have accepted and a real one would not.

The reader rejects unbalanced braces and duplicate triples, and the checker
requires `parsed count == built count`. A truncated export is therefore a
failure, not a smaller graph.

## 6. Verification (`nanop/verify_np.py`)

| question | measurement | verdict |
|-|-|-|
| 拆得细 | whole paragraph, >1 sentence, `;` outside parens, empty side, >320 chars | `too_coarse` |
| 对得上 | quote present, 15–800 chars, substring of the cited unit; page + block present | `unbound` |
| 追得回 | title, ≥1 author, year, identifier, version; one `wasDerivedFrom` and one `SIO_000772` per assertion | `unprovable` |
| 读得懂 | strict parse, 4 graphs per assertion, parsed == built | `malformed` / `unparseable` |
| — | every number in the assertion is a number the paper prints | `invented` |
| — | identical canonical form twice | `duplicate` |

## 7. Rules that were set by a failure, not by taste

1. **Parenthesised spans are never split points.** `(Peters et al., 2018a; Radford
   et al., 2018)` is one citation; splitting on its `;` turned one sentence into
   four fragments (`a02…a04`).
2. **The `;` check masks parentheses too.** Otherwise the citation's own `;`
   reappears after unmasking and the checker flags a correct assertion.
3. **A semicolon is not the only compound signal.** "Claim one. Claim two." in a
   single assertion is also two claims, so `.` + capital is checked as well.
4. **The copular fallback goes last.** With `is` early in the pattern list, every
   sentence became `has_property` and real relations were lost.
5. **The head graph is named by the nanopublication URI**, not by a `#head`
   suffix; the first version's checker looked for a suffix and found zero heads.
6. **arXiv ids carry a year.** `1810.04805` → 2018, which fixed `unprovable` on a
   paper whose first page has no readable year.

## 8. What is not measured, on purpose

Whether the assertion is *true*, and whether the relation is the *best* one. The
tool proves atomicity, anchoring, traceability and parseability; truth is the
reader's job, and `confidence_basis` exists so the extractor has to say what it
knows rather than assert.
