#!/usr/bin/env python3
"""End-to-end regression for the nanopublication skill.

    python3 examples/run_example.py      # PASS/FAIL, exit 0/1

Builds the fixture PDF, segments it, installs the 20 curated assertions,
builds nanopublications, checks them (must pass), exports, then breaks the set
eight ways (each must be caught).  No network, no model.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CLI = os.path.join(ROOT, "scripts", "nanopub.py")


def run(args: list[str]) -> tuple[int, str]:
    r = subprocess.run([sys.executable, CLI] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def run_script(path: str, args: list[str]) -> tuple[int, str]:
    r = subprocess.run([sys.executable, path] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def load(p):
    with open(p, encoding="utf-8-sig") as fh:
        return json.load(fh)


def dump(p, obj):
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def main() -> int:
    fails: list[str] = []

    def check(cond, msg):
        if not cond:
            fails.append(msg)

    tmp = tempfile.mkdtemp(prefix="nanop-example-")
    pdf = os.path.join(tmp, "demo.pdf")
    out = os.path.join(tmp, "out")

    rc, o = run_script(os.path.join(HERE, "make_demo.py"), ["--out", pdf])
    if rc != 0:
        print(o)
        print("FAIL could not build the fixture")
        return 1

    for args in (["segment", pdf, "-o", out],):
        rc, o = run(args)
        print(o.strip().splitlines()[0] if o.strip() else "")
        check(rc == 0, "segment failed")

    demo = load(os.path.join(HERE, "demo_assertions.json"))
    rec = load(os.path.join(out, "assertions.json")) if os.path.exists(
        os.path.join(out, "assertions.json")) else {"source": {}}
    dump(os.path.join(out, "assertions.json"),
         {"schema": "nanop-assertions/1.0", "source": demo["source"],
          "assertions": demo["assertions"]})
    dump(os.path.join(out, "source.json"), demo["source"])

    rc, o = run(["build", out, "--agent", "fixture-agent", "--created", "2026-11-29"])
    print(o.strip())
    check(rc == 0, "build failed")

    rc, o = run(["check", out, "--agent", "fixture-agent", "--created", "2026-11-29"])
    print(o.strip())
    qa = load(os.path.join(out, "nanop-qa.json"))
    s = qa["summary"]
    check(s["overall"] == "pass", f"overall {s['overall']}")
    check(s["assertions"] == 20, f"{s['assertions']} assertions (want 20)")
    check(s["unique"] == 20, f"{s['unique']} unique")
    check(s["round_trip"] is True, "round-trip mismatch")
    check(s["triples"] == 612, f"{s['triples']} triples (want 612)")
    check(s["coarse"] == 0 and s["unbound"] == 0 and s["invented"] == 0
          and s["unprovable"] == 0 and s["duplicate"] == 0 and s["structure"] == 0,
          f"problems present: {s}")
    g = s["graphs"]
    check(g["head"] == 20 and g["assertion"] == 20 and g["provenance"] == 20
          and g["pubinfo"] == 20, f"graph counts {g}")

    rc, o = run(["export", out, "--agent", "fixture-agent", "--created", "2026-11-29"])
    for f in ("ASSERTIONS.md", "assertions.tsv", "EVIDENCE.md", "QA.md",
              "nanopubs.trig", "assertions.json"):
        check(os.path.exists(os.path.join(out, f)), f"{f} missing")
    tsv = [l for l in open(os.path.join(out, "assertions.tsv"), encoding="utf-8")
           .read().splitlines() if l]
    check(len(tsv) - 1 == 20, f"{len(tsv)-1} rows in assertions.tsv")
    hdr = tsv[0].split("\t")
    check(all(len(r.split("\t")) == len(hdr) for r in tsv[1:]), "ragged tsv")

    # ---- the checker must still be able to say NO ---------------------- #
    mutations = {
        "whole_paragraph": lambda a, s: a[0].update(
            {"text": "Thermal drift is the dominant systematic error. It reaches 3.2 mV."}),
        "semicolon": lambda a, s: a[1].update(
            {"text": "the drift coefficient is bounded; the residual reaches 3.2 mV"}),
        "no_quote": lambda a, s: a[0]["evidence"].update({"quote": ""}),
        "quote_not_in_unit": lambda a, s: a[0]["evidence"].update(
            {"quote": "Thermal drift is negligible in every device."}),
        "invented_number": lambda a, s: a[2].update({"text": "the residual reaches 9.9 mV"}),
        "bad_relation": lambda a, s: a[3].update({"relation": "vibes_with"}),
        "missing_author": lambda a, s: s.update({"authors": []}),
        "no_object": lambda a, s: a[4].update({"object": ""}),
    }
    for name, fn in mutations.items():
        d = os.path.join(tmp, "bad_" + name)
        shutil.copytree(out, d)
        rec = load(os.path.join(d, "assertions.json"))
        a = copy.deepcopy(rec["assertions"])
        src = copy.deepcopy(demo["source"])
        fn(a, src)
        dump(os.path.join(d, "assertions.json"),
             {"schema": "nanop-assertions/1.0", "source": src, "assertions": a})
        dump(os.path.join(d, "source.json"), src)
        if os.path.exists(os.path.join(d, "nanop-qa.json")):
            os.remove(os.path.join(d, "nanop-qa.json"))
        rb, ob = run(["build", d, "--agent", "x", "--created", "2026-11-29"])
        if rb != 0:
            got, caught = "build_rejected", True
        else:
            rc, o = run(["check", d, "--agent", "x", "--created", "2026-11-29"])
            qp = os.path.join(d, "nanop-qa.json")
            got = load(qp)["summary"]["overall"] if os.path.exists(qp) else "no_qa"
            caught = rc != 0 or got != "pass"
        print(f"fault {name:<18} caught: {'yes' if caught else 'NO'} ({got})")
        check(caught, f"fault {name} not caught")

    # a truncated export must be rejected too
    d = os.path.join(tmp, "bad_trig")
    shutil.copytree(out, d)
    trig = open(os.path.join(d, "nanopubs.trig"), encoding="utf-8").read().splitlines()
    idx = max(i for i, l in enumerate(trig) if l.strip() == "}")
    del trig[idx]
    open(os.path.join(d, "nanopubs.trig"), "w", encoding="utf-8").write("\n".join(trig))
    rc, o = run(["check", d, "--agent", "x", "--created", "2026-11-29"])
    got = load(os.path.join(d, "nanop-qa.json"))["summary"]
    caught = got["overall"] in ("unparseable", "malformed")
    print(f"fault {'broken_trig':<18} caught: {'yes' if caught else 'NO'} ({got['overall']})")
    check(caught, "broken TriG not caught")

    if fails:
        print("\nEXAMPLE FAILED")
        for f in fails:
            print("  - " + f)
        return 1
    print(f"\nEXAMPLE OK  assertions=20 nanopublications=20 triples={s['triples']} "
          f"round_trip={s['round_trip']} verdict={s['overall']}")
    print(f"artifacts: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
