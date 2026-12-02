"""Regenerate assets/ascii_dark.txt and assets/ascii_light.txt from photo.jpg.

Structure-aware ASCII: every character cell is compared against the rendered shape of each
printable glyph, and the glyph whose pixels best match that patch of the photo is chosen.
Edges (eyes, brows, smile, lapels) therefore follow the photo instead of becoming flat noise.

    pip install pillow numpy scipy scikit-image
    python scripts/make_ascii.py            # needs photo.jpg (plain, light background)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage
from skimage import exposure

COLS = 104                 # characters across the portrait
CELL_W, CELL_H = 10, 19    # glyph raster size; ratio matches the card's line-height / char-width
CROP_SIDES = 0.13          # trim this fraction from left and right so the face gets more columns
FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
GLYPHS = [chr(c) for c in range(32, 127)]

ROOT = Path(__file__).resolve().parent.parent
photo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("photo.jpg")


def glyph_bank() -> np.ndarray:
    font = next(ImageFont.truetype(p, 16) for p in FONT_PATHS if Path(p).exists())
    bank = []
    for ch in GLYPHS:
        im = Image.new("L", (CELL_W * 4, CELL_H * 4), 0)
        d = ImageDraw.Draw(im)
        f = font.font_variant(size=int(CELL_H * 4 * 0.78))
        bbox = d.textbbox((0, 0), "M", font=f)
        x = (CELL_W * 4 - (bbox[2] - bbox[0])) / 2 - bbox[0]
        d.text((x, CELL_H * 4 * 0.08), ch, fill=255, font=f)
        bank.append(np.asarray(im.resize((CELL_W, CELL_H), Image.LANCZOS), dtype=float) / 255)
    return np.stack(bank)                       # (G, H, W)


def subject(rgb: np.ndarray):
    lum = rgb.mean(2)
    sat = rgb.max(2) - rgb.min(2)
    lab, _ = ndimage.label((lum > 226) & (sat < 24))
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bg = ndimage.binary_opening(np.isin(lab, list(edge)), iterations=2)
    fg = ndimage.binary_fill_holes(~bg)
    return lum / 255, fg


def main() -> None:
    rgb = np.asarray(Image.open(photo).convert("RGB"), dtype=float)
    lum, fg = subject(rgb)
    ys, _ = np.where(fg)
    h, w = lum.shape
    x0, x1 = int(w * CROP_SIDES), int(w * (1 - CROP_SIDES))
    y0 = max(0, ys.min() - 4)
    y1 = int(h * 0.90)
    lum, fg = lum[y0:y1, x0:x1], fg[y0:y1, x0:x1]

    # Gentle local contrast so features survive; keep overall tones photographic.
    lum = exposure.equalize_adapthist(lum, kernel_size=72, clip_limit=0.008)
    lum = np.asarray(Image.fromarray((lum * 255).astype(np.uint8))
                     .filter(ImageFilter.UnsharpMask(radius=2, percent=110, threshold=1)), float) / 255

    rows = round(COLS * lum.shape[0] / lum.shape[1] * CELL_W / CELL_H)
    big = (COLS * CELL_W, rows * CELL_H)
    L = np.asarray(Image.fromarray((lum * 255).astype(np.uint8)).resize(big, Image.LANCZOS), float) / 255
    M = np.asarray(Image.fromarray((fg * 255).astype(np.uint8)).resize(big, Image.BILINEAR), float) / 255

    bank = glyph_bank()
    G = bank.reshape(len(GLYPHS), -1)
    cover = G.mean(1)
    gmax = cover.max()

    def render(ink: np.ndarray) -> list[str]:
        out = []
        for r in range(rows):
            p = ink[r * CELL_H:(r + 1) * CELL_H].reshape(CELL_H, COLS, CELL_W).transpose(1, 0, 2).reshape(COLS, -1)
            m = M[r * CELL_H:(r + 1) * CELL_H].reshape(CELL_H, COLS, CELL_W).mean(axis=(0, 2))
            target = p * gmax * 1.55                                    # glyphs cover at most ~half a cell
            # shape term (pixel match) + tone term (mean coverage) keeps shading smooth
            d = ((target[:, None, :] - G[None]) ** 2).mean(2) + 2.5 * (target.mean(1)[:, None] - cover[None]) ** 2
            idx = d.argmin(1)
            line = "".join(" " if m[c] < 0.5 else GLYPHS[idx[c]] for c in range(COLS))
            out.append(line.rstrip())
        return out

    Lc = np.clip(L, 0, 1)
    dark = render(0.10 + 0.90 * Lc ** 1.7)          # light text on dark: bright skin = more ink; faint hair/blazer
    light = render(0.04 + 0.96 * (1 - Lc) ** 1.6)    # dark text on light: hair/blazer dense, skin airy
    assets = ROOT / "assets"
    (assets / "ascii_dark.txt").write_text("\n".join(dark) + "\n")
    (assets / "ascii_light.txt").write_text("\n".join(light) + "\n")
    print(f"{COLS} x {rows}")


if __name__ == "__main__":
    main()
