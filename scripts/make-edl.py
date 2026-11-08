#!/usr/bin/env python3
"""Write an .edl from the narration timing, so the cut follows the voice.

The shot order and where each shot starts inside its clip are fixed creative
choices and live in SHOTS below. How long each shot runs is not a choice: it
is however long the sentence takes. A start of "+" means carry on from where
the previous shot left off in the same clip, which keeps a continuous take
continuous instead of jumping back into it.

    python scripts/make-edl.py ad1 achird
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SHOTS = {
    "ad1": [
        ("a1-01",  "ads/raw/01a-noa-gate.mp4",   0.6),
        (("a1-02a", "a1-02b"), "ads/raw/01b-noa-cafe.mp4", 0.5),
        ("a1-03",  "ads/raw/01b-noa-cafe.mp4",   5.6),
        ("a1-04",  "ads/raw/01d-noa-shops.mp4",  0.1),
        ("a1-05",  "ads/raw/01d-noa-shops.mp4",  "+"),
        ("end-01", "ads/site/app-map.mp4",       0.0),
        ("end-02", "ads/site/app-map.mp4",       "+"),
        ("end-03", "ads/site/app-cards.mp4",     0.0),
    ],
    "ad2": [
        ("a2-01",  "ads/raw/y2-red.mp4",         0.0),
        ("a2-02",  "ads/raw/y2-red.mp4",         "+"),
        ("a2-03",  "ads/raw/y3-shock.mp4",       0.45),
        (("a2-04a", "a2-04b"), "ads/raw/y3-shock.mp4", "+"),
        ("a2-05",  "ads/site/app-map.mp4",       0.0),
        ("end-01", "ads/site/app-map.mp4",       "+"),
        ("end-02", "ads/site/app-map.mp4",       "+"),
        ("end-03", "ads/site/app-cards.mp4",     0.0),
    ],
    "ad4": [
        ("a4-01",  "ads/site/map.mp4",           0.0),
        ("a4-02",  "ads/site/map.mp4",           "+"),
        ("a4-03",  "ads/site/map.mp4",           "+"),
        ("a4-04a", "ads/site/app-map.mp4",      0.0),
        ("a4-04b", "ads/site/app-cards.mp4",    0.0),
    ],
}


def main(argv):
    ad = argv[0] if argv else "ad1"
    voice = argv[1] if len(argv) > 1 else "achird"
    plan = json.loads((ROOT / "ads" / "vo" / voice / f"{ad}.json")
                      .read_text(encoding="utf-8"))

    rows, at, total = [], {}, 0.0
    for cap, src, start in SHOTS[ad]:
        # a tuple means two spoken sentences under one caption: the split
        # exists only so the narration can be located, not to be read
        if isinstance(cap, tuple):
            length = sum(plan[c]["len"] for c in cap)
            cap = cap[0].rstrip("ab")
        else:
            length = plan[cap]["len"]
        s = at.get(src, 0.0) if start == "+" else float(start)
        rows.append(f"{src:<30} {s:<6.2f} {length:<5.2f} {cap}")
        at[src] = s + length
        total += length

    out = ROOT / "ads" / f"{ad}.edl"
    # bytes, not text: on Windows a text write turns every newline into CRLF,
    # and the stray carriage return rides into the caption name in build-ad.sh
    out.write_bytes(("# source                       start  len   caption\n"
                     + "\n".join(rows) + "\n").encode("utf-8"))
    print(f"{out.name}  {len(rows)} shots  {total:.2f}s")
    for r in rows:
        print("  " + r)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
