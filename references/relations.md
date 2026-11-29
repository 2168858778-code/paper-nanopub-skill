# Controlled relation vocabulary

Fifteen relations. `build` refuses any other value, and `check` reports
`relation … not in vocabulary` — a free-text predicate cannot be merged across
papers, which is the one thing a nanopublication exists to allow.

| relation | IRI local name | when to use | example assertion |
|-|-|-|-|
| `increases` | `rel:increases` | a value rises | the residual **increases** by a factor of two when the ramp reverses |
| `decreases` | `rel:decreases` | a value falls | two-point calibration **reduces** most of the drift |
| `correlates_with` | `rel:correlates_with` | association, direction not claimed | the bridge output **tracks** the enclosure temperature |
| `causes` | `rel:causes` | a causal claim | hysteresis **accounts for** the residual increase |
| `enables` | `rel:enables` | makes something possible | the endpoint correction **allows** a short run without stabilisation |
| `inhibits` | `rel:inhibits` | blocks / suppresses | the clamp **suppresses** the drift |
| `measures` | `rel:measures` | the study measured it | the drift coefficient **was obtained from** a first-order fit |
| `reports_value` | `rel:reports_value` | reports a number | the residual **reaches** 3.2 mV at 298 K |
| `outperforms` | `rel:outperforms` | better than a named comparator | the two-point method **outperforms** single-point calibration |
| `requires` | `rel:requires` | a precondition | the correction is stable **only when** the ramp is monotonic |
| `limited_to` | `rel:limited_to` | scope / range restriction | the coefficient stays below 0.8 %/K **in the tested range** |
| `contains` | `rel:contains` | composition / membership | the corpus **comprises** 12 samples |
| `composed_of` | `rel:composed_of` | made of parts | the instrument **is composed of** three cantilevers |
| `contradicts` | `rel:contradicts` | conflicts with a prior result | **unlike** recent models, this one is bidirectional |
| `proposes` | `rel:proposes` | introduces a method / model / dataset | we **introduce** a two-point correction |
| `does_not_apply_to` | `rel:does_not_apply_to` | the authors say it does not hold | the model **does not capture** hysteresis |
| `has_property` | `rel:has_property` | copular / state claim (fallback) | the method **is** conceptually simple |

## How a verb is mapped

Patterns are tried **in order**, most specific first, so `"improves latency by
reducing misses"` becomes `decreases` (the reduction is the claim), not
`increases`. The copular `has_property` pattern is tried **last** for exactly this
reason: almost every English sentence contains an *is*.

| pattern (abridged) | relation |
|-|-|
| `only when / if`, `limited to`, `restricted to` | `limited_to` |
| `requir*`, `depend*`, `needs` | `requires` |
| `contradict*`, `unlike`, `inconsistent with` | `contradicts` |
| `outperform*`, `better than`, `state-of-the-art` | `outperforms` |
| `inhibit*`, `block*`, `suppress*` | `inhibits` |
| `caus*`, `lead to`, `result in` | `causes` |
| `decreas*`, `reduc*`, `drop*`, `lower*` | `decreases` |
| `increas*`, `ris*`, `improv*`, `boost*` | `increases` |
| `correlat*`, `associat*`, `track*` | `correlates_with` |
| `enabl*`, `allow*`, `permit*` | `enables` |
| `measur*`, `quantif*`, `estimat*`, `evaluat*` | `measures` |
| `introduc*`, `propos*`, `present*`, `design*` | `proposes` |
| `contain*`, `compris*`, `includ*` | `contains` |
| `composed of`, `made of` | `composed_of` |
| `found`, `show*`, `report*`, `achiev*`, `reach*` | `reports_value` |
| `is`, `are`, `remains`, `becomes`, `stays` | `has_property` |

## Extending it

Add a pair to `RELATIONS` and a pattern to `VERB_MAP` in
`scripts/nanop/decompose.py` — but put the new pattern **before** the copular
fallback, and add a case to `selftest` so the vocabulary does not silently drift.
If a relation cannot be decided from the verb alone, leave it as `has_property`
and fix it during curation; a wrong specific relation is worse than a weak one.
