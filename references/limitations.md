# Known limitations

Each item is visible at run time (`nanop-qa.json` → `problems`,
`skipped_fragments`, `result.json` → `uncertainty`), so an answer can be qualified.

## What is not judged

| not judged | consequence |
|-|-|
| whether an assertion is **true** | a false claim that is atomic, anchored and parseable passes |
| whether the relation is the **best** one | `has_property` is accepted where `causes` would be sharper |
| whether the evidence is **sufficient** | a quote can support half a claim and still pass the substring test |
| whether two assertions contradict each other | the set is checked per record, not for consistency |

## Decomposition

* Pattern-based. A sentence whose verb is not in the vocabulary produces **no
  assertion**, and is reported in `skipped_fragments` — a paper written in unusual
  phrasing therefore yields a short list, which is honest but not complete.
* Compound sentences are split only where the right-hand side has ≥4 words and a
  finite verb. "It is fast and cheap" stays one assertion (correctly), but so does
  some genuine two-claim sentence with a two-word right side.
* `has_property` is the fallback and often the least interesting relation; on a
  327-unit paper it is roughly half the candidates. Curation is expected.
* A relative clause keeps the whole clause: "the residual, which reaches 3.2 mV,
  is stable" becomes one assertion with both facts.
* Numbers written in Chinese numerals are not verified against the paper.

## Evidence

* A quote is matched **normalised** (whitespace collapsed, case-insensitive) as a
  substring of the unit. A quote with `…`, reordered words or a typo fails — on
  purpose, since it is a quotation.
* The anchor is a **paragraph** (unit), not a character range. `ex:charStart` and
  `ex:charEnd` are emitted when the caller supplies them, but the decomposer does
  not compute them, so "where in the paragraph" is answered by the block and the
  quote itself.
* A quote spanning two paragraphs cannot be bound to one unit; split the assertion
  or quote the part that carries the claim.

## Provenance

* `source.json` is **guessed** from page 1 and the filename. A paper with no DOI,
  no arXiv stamp and no readable year gets `local:<filename>` and a null year; the
  checker then fails `unprovable` until you fill it in. That is the intended
  behaviour — an identifier invented by the tool would be worse.
* Authors are taken from the parsed metadata; a paper whose author line is set in
  an unusual font can come back with one author or none.
* The nanopublication URI is **local**. Publishing requires a nanopub server and a
  registered trusty URI; this skill does not and will not invent one.

## Serialisation

* The TriG writer emits a narrow, deterministic subset (no `;`/`,` shorthand, no
  collections, no lists). The reader accepts exactly that subset, so a hand-edited
  file using shorthand will be reported as unparseable rather than silently
  mis-read. If you need the full grammar, run the file through `rdflib` — the
  document says it is optional and unused.
* Blank nodes are emitted only as `_:x`; generated URIs never collide because the
  nanopublication URI is a hash.
* Graph order is head, assertion, provenance, pubinfo. Order is not semantic, but
  it is stable, so diffs are readable.

## Scale

* Linear in pages: 327 units → 270 candidates in about two seconds.
* A 300-page book should be processed per chapter; 2000 assertions in one TriG is
  not reviewable by a human, and the checker's report becomes a wall.
* Tables are available as units, but their cells are not decomposed into
  assertions — a claim that lives only inside a table will be missed.
