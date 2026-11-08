#!/usr/bin/env python3
"""Draw Israel out of the benefits themselves, then light it up.

Veo was asked for a map of Israel three times and produced an island that was
not Israel. There is no need to guess at one: the project already knows where
12,263 of the benefits are, so the country can be drawn from the real
coordinates. Every dot is a real place a card gets you a discount.

    python scripts/make-map.py

Writes ads/site/map-dots.png (the dots, transparent) and ads/site/map.mp4,
in which the dots ignite outward from the centre and the frame drifts closer.
"""
import json
import io
import math
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
W, H = 1440, 2560          # twice the frame, so the push-in stays sharp
SECONDS, FPS = 9.0, 24
MARGIN = 90


def points():
    cache = json.load(io.open(ROOT / "data" / "geocache.json",
                              encoding="utf-8-sig"))
    pts = [(v[0], v[1]) for v in cache.values()
           if isinstance(v, list) and len(v) == 2
           and 29.3 <= v[0] <= 33.4 and 34.2 <= v[1] <= 35.9]
    lat0 = sum(p[0] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))          # degrees of longitude are shorter
    xs = [p[1] * k for p in pts]
    ys = [p[0] for p in pts]
    # a handful of outlying points would otherwise set the scale and squash
    # the dense middle of the country into a smudge
    def span(v, lo, hi):
        v = sorted(v)
        return v[int(len(v) * lo)], v[int(len(v) * hi)]
    x0, x1 = span(xs, 0.01, 0.99)
    # the far south is almost empty; framing on it would leave half the shot
    # black, so the view sits on the part of the country that has the dots
    y0, y1 = span(ys, 0.035, 0.995)
    scale = min((W - 2 * MARGIN) / (x1 - x0), (H - 2 * MARGIN) / (y1 - y0))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return [(round(W / 2 + (x - cx) * scale, 1),
             round(H / 2 - (y - cy) * scale, 1)) for x, y in zip(xs, ys)], len(pts)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;width:{w}px;height:{h}px;background:transparent;overflow:hidden}}
canvas{{display:block}}
</style></head><body><canvas id="c" width="{w}" height="{h}"></canvas>
<script>
const P = {pts};
const g = document.getElementById('c').getContext('2d');
g.globalCompositeOperation = 'lighter';
for (const [x, y] of P) {{
  const halo = g.createRadialGradient(x, y, 0, x, y, 6);
  halo.addColorStop(0, 'rgba(90,226,186,.42)');
  halo.addColorStop(1, 'rgba(90,226,186,0)');
  g.fillStyle = halo;
  g.beginPath(); g.arc(x, y, 6, 0, 7); g.fill();
}}
for (const [x, y] of P) {{
  g.fillStyle = 'rgba(232,255,249,.95)';
  g.beginPath(); g.arc(x, y, 1.25, 0, 7); g.fill();
}}
</script></body></html>"""


def render(pts, out):
    html = PAGE.format(w=W, h=H, pts=json.dumps(pts))
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False,
                                     encoding="utf-8") as fh:
        fh.write(html)
        path = fh.name
    try:
        subprocess.run(
            [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
             "--default-background-color=00000000", "--virtual-time-budget=20000",
             f"--window-size={W},{H}", f"--screenshot={out}", f"file:///{path}"],
            check=True, capture_output=True)
    finally:
        os.unlink(path)


def animate(dots, out):
    # the dots catch light outward from the middle, with a soft leading edge
    # so the spread reads as ignition rather than a circle opening
    reach = math.hypot(W, H) / 2
    grow = f"{reach:.0f}*min(T/3.4,1)"
    alpha = (f"alpha(X,Y)*clip(({grow}-hypot(X-{W/2:.0f},Y-{H/2:.0f}))/170,0,1)")
    zoom = f"min(1+0.06*on/{int(SECONDS * FPS)},1.06)"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-t", str(SECONDS),
         "-i", f"color=c=0x080c18:s={W}x{H}:r={FPS}",
         "-loop", "1", "-framerate", str(FPS), "-t", str(SECONDS), "-i", str(dots),
         "-f", "lavfi", "-t", str(SECONDS), "-i", "anullsrc=cl=stereo:r=48000",
         "-filter_complex",
         (f"[1:v]format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{alpha}'[d];"
          f"[0:v][d]overlay,zoompan=z='{zoom}':x='iw/2-(iw/zoom)/2'"
          f":y='ih/2-(ih/zoom)/2':d=1:s={W//2}x{H//2}:fps={FPS},format=yuv420p[v]"),
         "-map", "[v]", "-map", "2:a",
         "-c:v", "libx264", "-crf", "17", "-preset", "medium",
         "-c:a", "aac", "-b:a", "160k", "-shortest", str(out)],
        check=True)


def main():
    out = ROOT / "ads" / "site"
    out.mkdir(parents=True, exist_ok=True)
    pts, n = points()
    dots = out / "map-dots.png"
    render(pts, dots)
    animate(dots, out / "map.mp4")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"map.mp4 from {n:,} real benefit locations")


if __name__ == "__main__":
    sys.exit(main())
