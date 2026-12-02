"""Renders the splash screen's liquid animation: three gooey blobs on a loop.

Build-time only (Pillow + numpy). Writes assets/splash/frame-NN.png; Studio plays them on
a Tk canvas, which can't draw the goo effect live. Re-run after changing anything here:

    python build/make_splash_frames.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "assets" / "splash"
W, H, SS, FRAMES = 300, 280, 2, 24
BG = np.array([0x0B, 0x0B, 0x14], dtype=np.float32)
# (base x, base y, radius, colour, x swing, y swing, phase) in output pixels
BLOBS = [
    (118, 140, 48, (0x7C, 0x3A, 0xED), 58, 30, 0.0),
    (182, 150, 40, (0xF4, 0x72, 0xB6), -60, -36, 1.9),
    (150, 90, 30, (0xA7, 0x8B, 0xFA), -34, 56, 3.7),
]


def frame(t: float) -> Image.Image:
    w, h = W * SS, H * SS
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    field = np.zeros((h, w), np.float32)
    rgb = np.zeros((h, w, 3), np.float32)
    for bx, by, r, col, sx, sy, ph in BLOBS:
        a = 2 * math.pi * t + ph
        cx, cy = (bx + sx * math.sin(a)) * SS, (by + sy * math.sin(a * 2 + ph * 0.5) * 0.6) * SS
        rr = (r * SS) * (1 + 0.08 * math.sin(a * 3))
        f = rr * rr / ((xs - cx) ** 2 + (ys - cy) ** 2 + 1.0)
        field += f
        rgb += f[..., None] * np.array(col, np.float32)
    colour = rgb / np.maximum(field, 1e-6)[..., None]
    # Soft edge around the threshold, plus a faint glow outside it.
    inside = np.clip((field - 1.0) / 0.08 + 0.5, 0, 1)
    glow = np.clip(field / 1.0, 0, 1) ** 3 * 0.18
    shade = 0.82 + 0.18 * np.clip((field - 1.0) / 1.5, 0, 1)  # brighter towards the centre
    mix = np.maximum(inside, glow)[..., None]
    img = BG * (1 - mix) + colour * shade[..., None] * mix
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
    return out.resize((W, H), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("frame-*.png"):
        old.unlink()
    for i in range(FRAMES):
        img = frame(i / FRAMES).quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
        img.save(OUT / f"frame-{i:02d}.png", optimize=True)
    print(f"Wrote {FRAMES} frames to {OUT}")


if __name__ == "__main__":
    main()
