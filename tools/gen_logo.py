"""Draws the integration's logo, in the Cassar & Son Industries style (the CSI mark's green monitor, blue stand,
plug and two-tone bolt), with a photo (mountains and the sun, in a picture frame) on the screen for Piwigo:

    python tools/gen_logo.py

Writes custom_components/piwigo/brand/icon.png (256 px) and icon@2x.png (512 px), the icon Home Assistant shows for
the integration, and images/logo_wordmark.png and logo_wordmark_dark.png (2048 x 512), the README's banner for light
and dark pages. Drawn 4 times larger, then reduced, for smooth edges. Needs Pillow and Windows' Segoe UI fonts.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = Path("C:/Windows/Fonts")

# The CSI mark's colours, as ha-nagweb's logo uses them.
GREEN = (141, 198, 63, 255)
BLUE = (0, 87, 170, 255)
BLUE_STAND = (21, 101, 176, 255)
BLUE_LIGHT = (47, 115, 186, 255)
PAGE = (255, 255, 255, 255)
LINE_SOFT = (118, 163, 214, 255)
TITLE = {"light": BLUE, "dark": (110, 175, 245, 255)}
SUBTITLE = {"light": (70, 80, 92, 255), "dark": (200, 208, 216, 255)}

S = 4  # supersampling


def _p(points: list[tuple[float, float]], scale: float, dx: float = 0, dy: float = 0) -> list[tuple[float, float]]:
    return [((x + dx) * scale, (y + dy) * scale) for x, y in points]


def draw_mark(size: int) -> Image.Image:
    """The mark on a transparent square, size x size pixels (designed on a 512 grid)."""
    k = size * S / 512
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        return [x0 * k, y0 * k, x1 * k, y1 * k]

    # Stand: neck and base.
    d.rectangle(box(214, 384, 298, 436), fill=BLUE_STAND)
    d.rounded_rectangle(box(140, 424, 372, 472), radius=24 * k, fill=BLUE_STAND)

    # Screen: green frame, white page.
    d.rounded_rectangle(box(28, 52, 484, 392), radius=62 * k, fill=GREEN)
    d.rounded_rectangle(box(62, 86, 450, 358), radius=34 * k, fill=PAGE)

    # The photo: a framed picture with the sun and two mountains, on the left of the screen.
    d.rounded_rectangle(box(92, 112, 300, 330), radius=18 * k, fill=BLUE_STAND)  # the frame
    d.rounded_rectangle(box(108, 128, 284, 314), radius=10 * k, fill=PAGE)  # the picture
    d.ellipse(box(220, 148, 264, 192), fill=GREEN)  # the sun
    d.polygon(_p([(108, 314), (170, 206), (232, 314)], k), fill=BLUE_LIGHT)  # the far mountain
    d.polygon(_p([(150, 314), (226, 226), (284, 290), (284, 314)], k), fill=BLUE)  # the near mountain
    d.polygon(_p([(170, 206), (186, 234), (176, 228), (166, 238), (156, 230)], k), fill=PAGE)  # snow

    # Plug on the frame's lower edge, as in the CSI mark: the cord is the frame, a gap shows the prongs.
    d.rectangle(box(346, 352, 404, 398), fill=PAGE)
    d.rounded_rectangle(box(296, 344, 350, 406), radius=14 * k, fill=GREEN)
    d.rounded_rectangle(box(346, 360, 392, 372), radius=6 * k, fill=GREEN)
    d.rounded_rectangle(box(346, 378, 392, 390), radius=6 * k, fill=GREEN)

    # The bolt, on the right of the screen, as in ha-piaware's mark.
    def bolt(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [((330 + (x - 182) * 0.56) * k, (112 + (y - 72) * 0.56) * k) for x, y in points]

    d.polygon(bolt([(262, 72), (352, 72), (298, 196), (360, 196), (196, 410), (240, 252), (182, 252)]), fill=BLUE_STAND)
    d.polygon(bolt([(262, 72), (310, 72), (252, 214), (182, 252)]), fill=BLUE_LIGHT)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def draw_wordmark(theme: str) -> Image.Image:
    """The banner: the mark, the name and what it does."""
    w, h = 2048, 512
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    mark = draw_mark(440).resize((440 * S, 440 * S), Image.Resampling.LANCZOS)
    im.alpha_composite(mark, (30 * S, 36 * S))
    d = ImageDraw.Draw(im)
    title = ImageFont.truetype(str(FONTS / "segoeuib.ttf"), 200 * S)
    sub = ImageFont.truetype(str(FONTS / "segoeui.ttf"), 66 * S)
    d.text((520 * S, 282 * S), "Piwigo", font=title, fill=TITLE[theme], anchor="ls")
    d.text((526 * S, 404 * S), "Your photo gallery, in Home Assistant", font=sub, fill=SUBTITLE[theme], anchor="ls")
    return im.resize((w, h), Image.Resampling.LANCZOS)


def main() -> None:
    brand = ROOT / "custom_components" / "piwigo" / "brand"
    images = ROOT / "images"
    brand.mkdir(parents=True, exist_ok=True)
    images.mkdir(exist_ok=True)
    draw_mark(256).save(brand / "icon.png", optimize=True)
    draw_mark(512).save(brand / "icon@2x.png", optimize=True)
    draw_wordmark("light").save(images / "logo_wordmark.png", optimize=True)
    draw_wordmark("dark").save(images / "logo_wordmark_dark.png", optimize=True)
    for path in (brand / "icon.png", brand / "icon@2x.png", images / "logo_wordmark.png", images / "logo_wordmark_dark.png"):
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
