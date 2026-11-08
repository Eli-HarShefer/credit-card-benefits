#!/usr/bin/env python3
"""Re-find the sentence boundaries in a narration already rendered.

Speech synthesis is not deterministic, so re-running make-vo-gemini.py to try
a different fit would also change the audio. This re-fits the existing take.

    python scripts/refit-vo.py ad2 achird
"""
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("g", ROOT / "scripts" / "make-vo-gemini.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def main(argv):
    ad, name = argv[0], argv[1]
    keys = g.ADS[ad]
    vodir = ROOT / "ads" / "vo" / name
    weights = g.ruler(keys)

    wav = vodir / f"{ad}.wav"
    starts, tail = g.sentence_starts(wav, weights)
    cuts = starts + [tail]
    plan = {k: {"at": round(starts[i] - starts[0], 3),
                "len": round(cuts[i + 1] - cuts[i], 3)}
            for i, k in enumerate(keys)}
    plan["_lead"] = round(starts[0], 3)
    (vodir / f"{ad}.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{ad}  {name}  {tail - starts[0]:.2f}s")
    for k in keys:
        print(f"  {k:<8} at {plan[k]['at']:>6.2f}  shot {plan[k]['len']:>5.2f}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
