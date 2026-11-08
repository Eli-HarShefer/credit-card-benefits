#!/usr/bin/env python3
"""Narrate a whole ad in one breath with Gemini's speech model.

The first attempt synthesised each sentence on its own and dropped the pieces
onto the cuts. That is why it did not flow: every sentence restarted its own
intonation and the gaps between them were mechanical. Here the entire script
goes to the model as one passage, so the reading carries across sentences the
way a person reads, and the sentence boundaries are then found in the audio
instead of being imposed on it.

    python scripts/make-vo-gemini.py ad1 charon

Writes ads/vo/<voice>/<ad>.wav plus a .json giving the second each sentence
starts at, which is what the .edl shot lengths are built from.
"""
import base64
import itertools
import json
import os
import pathlib
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
# the free tier allows ten requests a day per model, so the model is
# worth switching when one runs dry rather than waiting out the reset
MODEL = os.environ.get("TTS_MODEL", "gemini-3.1-flash-tts-preview")
RATE = 24000

# male voices, each with a different character - the ad wants a friendly,
# confident read rather than a news anchor
VOICES = {
    "charon": "Charon",      # informative, deeper
    "achird": "Achird",      # friendly
    "algieba": "Algieba",    # smooth
    "orus": "Orus",          # firm
}

DIRECTION = (
    "אתה קריין של פרסומת קצרה ברשתות החברתיות. הקרא את הטקסט הבא בעברית "
    "בקול גברי, חברי ובטוח. דבר ברצף טבעי, בקצב מהיר אבל ברור, "
    "עם הפסקה קצרה בלבד בין משפט למשפט. אל תקרא שום דבר חוץ מהטקסט עצמו.\n\n"
)

ADS = {
    "ad1": ["a1-01", "a1-02a", "a1-02b", "a1-03", "a1-04", "a1-05",
            "end-01", "end-02", "end-03"],
    "ad2": ["a2-01", "a2-02", "a2-03", "a2-04a", "a2-04b", "a2-05",
            "end-01", "end-02", "end-03"],
    "ad4": ["a4-01", "a4-02", "a4-03", "a4-04a", "a4-04b"],
}


def synth(text, voice):
    body = json.dumps({
        "contents": [{"parts": [{"text": DIRECTION + text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}
            },
        },
    }).encode()
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{MODEL}:generateContent?key={os.environ['GEMINI_API_KEY']}")
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    for wait in (0, 20, 45, 90, 150):
        if wait:
            time.sleep(wait)
        try:
            out = json.load(urllib.request.urlopen(req, timeout=180))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 503):
                raise
            continue
        part = out["candidates"][0]["content"]["parts"][0]
        return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError("speech model kept refusing - rate limited")


def write_wav(pcm, path):
    path.write_bytes(
        b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16)
        + b"data" + struct.pack("<I", len(pcm)) + pcm)


def silences(path, threshold="-38dB", minimum=0.16):
    """Every gap in the reading, longest first."""
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path),
         "-af", f"silencedetect=noise={threshold}:d={minimum}", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace").stderr
    gaps, start = [], None
    for line in out.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1])
        elif "silence_end:" in line and start is not None:
            end = float(line.split("silence_end:")[1].split("|")[0])
            gaps.append((start, end))
            start = None
    return gaps


def sentence_starts(path, weights):
    """Find where each sentence begins inside one continuous reading.

    Picking the longest pauses does not work: a comma inside a sentence can
    outlast the break between two short ones. Instead every pause is a
    candidate, and the combination of breaks is chosen whose resulting
    sentence lengths best match how long each sentence ought to be relative
    to the others.
    """
    gaps = silences(path, threshold="-40dB", minimum=0.10)
    lead = gaps[0][1] if gaps and gaps[0][0] < 0.05 else 0.0
    tail = gaps[-1][0] if gaps and gaps[-1][1] > duration(path) - 0.05 else duration(path)
    inner = [g for g in gaps if g[0] > lead + 0.05 and g[1] < tail - 0.05]

    need = len(weights) - 1
    if len(inner) < need:
        span = tail - lead
        total = sum(weights)
        at, out = lead, [lead]
        for w in weights[:-1]:
            at += span * w / total
            out.append(at)
        return out, tail

    want = [w / sum(weights) for w in weights]
    span, best = tail - lead, None
    for combo in itertools.combinations(range(len(inner)), need):
        edges = [lead] + [inner[i][1] for i in combo] + [tail]
        if any(edges[j + 1] - edges[j] < 0.35 for j in range(len(edges) - 1)):
            continue
        got = [(edges[j + 1] - edges[j]) / span for j in range(len(edges) - 1)]
        err = sum((a - b) ** 2 for a, b in zip(got, want))
        if best is None or err < best[0]:
            best = (err, edges)
    return best[1][:-1], tail


def duration(path):
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True,
        encoding="utf-8", errors="replace").stdout)


def ruler(keys):
    """How long each sentence should run next to the others.

    Only the ratios matter, so this is measured once and kept in
    ads/vo/ruler.json rather than re-synthesised; the speech model allows ten
    requests a day and they are better spent on the narration itself.
    """
    table = json.loads((ROOT / "ads" / "vo" / "ruler.json")
                       .read_text(encoding="utf-8"))
    return [table[k] for k in keys]


def main(argv):
    ad = argv[0] if argv else "ad1"
    name = argv[1] if len(argv) > 1 else "charon"
    keys = ADS[ad]
    lines = json.loads((ROOT / "ads" / "vo.json").read_text(encoding="utf-8"))
    text = " ".join(lines[k] for k in keys)

    outdir = ROOT / "ads" / "vo" / name
    outdir.mkdir(parents=True, exist_ok=True)
    weights = ruler(keys)
    wav = outdir / f"{ad}.wav"

    # the model paces a passage differently every time, and a take whose
    # pauses fall oddly cannot be split reliably. Judge the take by how far
    # the sentences land from their expected share and read it again if a
    # sentence is badly out.
    sys.stdout.reconfigure(encoding="utf-8")
    best = None
    for attempt in range(1, 3):
        write_wav(synth(text, VOICES[name]), wav)
        starts, tail = sentence_starts(wav, weights)
        cuts = starts + [tail]
        got = [cuts[i + 1] - cuts[i] for i in range(len(keys))]
        want = [w / sum(weights) * (tail - starts[0]) for w in weights]
        off = max(abs(g - w) / w for g, w in zip(got, want))
        print(f"  take {attempt}: {tail - starts[0]:.1f}s, worst sentence "
              f"{off * 100:.0f}% off its expected length")
        if best is None or off < best[0]:
            best = (off, wav.read_bytes(), starts, tail)
        if off < 0.30:
            break
    wav.write_bytes(best[1])
    starts, tail = best[2], best[3]
    cuts = starts + [tail]
    plan = {k: {"at": round(starts[i] - starts[0], 3),
                "len": round(cuts[i + 1] - cuts[i], 3)}
            for i, k in enumerate(keys)}
    plan["_lead"] = round(starts[0], 3)
    (outdir / f"{ad}.json").write_text(
        json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{ad}  {name}  {tail - starts[0]:.2f}s of narration")
    for k in keys:
        print(f"  {k:<8} at {plan[k]['at']:>6.2f}  shot {plan[k]['len']:>5.2f}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
