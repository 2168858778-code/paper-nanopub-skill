# Troubleshooting: symptom → cause → action

## Setup

**`doctor` shows `pymupdf False`** — `python3 -m pip install pymupdf`. Without it
the reader falls back and marks itself `degraded`; columns and page-break
continuations become unreliable, so the page and block in every anchor are wrong.

**`rdflib` is absent** — expected. The TriG writer and its strict reader ship with
the skill; `rdflib` is optional and only useful for an independent second opinion.

**`ModuleNotFoundError: nanop`** — run scripts by path
(`python3 "$SKILL_DIR/scripts/nanopub.py" …`); they add their own directory.

## Decomposition

**`assertions=0`** — `units=0` (no text layer), or every clause was refused. Check
`skipped_fragments` in the `decompose` output; if it is large, the paper's verbs
are outside the vocabulary. Add patterns (see `references/relations.md`) or write
the assertions by hand.

**`skipped_fragments` is huge and the list feels empty** — that is the design: a
clause with no verb and no object would be noise. Look at the reported reasons
(`no_verb: …`, `no_object: …`) to see whether a pattern is missing.

**Almost everything came back `has_property`** — the copular fallback fired because
no specific verb matched. Rewrite `relation` during curation; the checker only
requires a vocabulary member, not a specific one.

**One assertion is a whole paragraph** — the unit had a single sentence, so the
`whole_paragraph` rule cannot fire. The `>320 chars` rule still applies; otherwise
split it by hand.

**`text` ends mid-clause** — the split happened at a comma-joined conjunction. Merge
it back or move the boundary; the quote must still cover the claim.

## Evidence

**`quote not in uXXXX`** — the quote is not a substring of the unit after
normalisation. Common causes: a ligature (`ﬁ`), a hyphen broken across a line
(`inter-\nnational`), or a typo introduced by hand. Copy from `units.json`, not
from a PDF viewer.

**`unknown unit`** — `units.json` was regenerated and the ids shifted (the parse
changed). Merge the old `assertions.json` by quote text, not by id.

**`quote shorter than 15 chars`** — a fragment is not evidence. Quote the sentence.

**`no page/block position`** — `evidence.page` or `evidence.block_id` is missing.
Both are required; take them from the same unit as the quote.

## The verdict

**`too_coarse`** — split the clause. The report names the reason: `whole
paragraph`, `more than one sentence`, `contains ';'`, `no object`, `no subject`,
`N chars`.

**`unbound`** — evidence problems: missing quote, quote not in the unit, no
position, or (from the TriG pass) fewer `sio:SIO_000772` links than assertions.
Rebuild after fixing `assertions.json`.

**`invented`** — a number in the assertion text is not a number the paper prints.
Often a rounded value or a unit conversion. Fix the value or cite the unit that
carries it.

**`unprovable`** — `source.json` is incomplete (`authors`, `year`, `identifier`,
`version`), or the TriG lost the `prov:wasDerivedFrom` triples. Fill the metadata,
rebuild.

**`malformed`** — graph counts do not match the assertion count, or `dct:created`
is not an ISO date. Pass `--created 2026-11-29`.

**`unparseable`** — the reader refused the TriG: unbalanced braces, an unresolvable
prefix, or duplicate triples. Run `build` again; do not hand-edit the file.

**`build_rejected` (non-zero exit from `build`)** — a relation is not in the
vocabulary. The message names it.

## Workflow

**`finish` says `verdict pass` but the contract fields are empty** — `finish` fills
the nanopublication metrics; the contract fields are yours:
`run_case.py set FIELD=... --cite u0018`.

**`run_case.py check` fails while `nanopub.py check` passes** — `result.json` is
stale; run `finish` again, then `set`.

**Re-running `segments` changed the unit ids and my assertions broke** — expected;
ids are assigned per parse. Curate against a stable `units.json` (do not re-segment
mid-edit), or rebind by quote.

## Still stuck

1. `nanopub.py selftest` — if this fails, the environment is broken, not the paper.
2. `python3 -c "import json;print(json.load(open('units.json'))['stats'])"` — check
   `units`, `sections`, `continues`.
3. `document.json` → `pages[].n_columns`: a two-column page read as one column
   interleaves its paragraphs and every anchor points at the wrong text.
