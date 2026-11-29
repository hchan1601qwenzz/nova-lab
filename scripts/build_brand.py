"""Generate the NOVA LAB vector wordmarks and crisp bitmap icons."""

from pathlib import Path

import matplotlib.font_manager as fonts
from matplotlib.textpath import TextPath
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1] / "assets" / "branding"
DEEP = "#102F30"
MINT = "#A9EFCC"
INK = "#101D29"
LIGHT = "#F3FAF7"
MONOGRAM = [(11, 36), (11, 12), (16, 12), (32, 28), (32, 12), (37, 12), (37, 36), (32, 36), (16, 20), (16, 36)]
TREND = [(34, 7), (41, 7), (41, 14)]


def vector_points(points):
    return " ".join(f"{x},{y}" for x, y in points)


def icon_svg():
    return (f'<rect width="48" height="48" rx="10" fill="{DEEP}"/>'
            f'<polygon points="{vector_points(MONOGRAM)}" fill="{MINT}"/>'
            f'<polyline points="{vector_points(TREND)}" fill="none" stroke="{MINT}" stroke-width="2.8" '
            'stroke-linecap="round" stroke-linejoin="round"/>')


def wordmark_path():
    letters = TextPath((0, 0), "NOVA LAB", size=23, prop=fonts.FontProperties(family="DejaVu Sans", weight="bold"))
    segments = []
    commands = {1: "M", 2: "L", 3: "Q", 4: "C", 79: "Z"}
    for points, code in letters.iter_segments(curves=True):
        xy = " ".join(f"{value:.2f}" for value in points) if code != 79 else ""
        segments.append(f"{commands[code]}{xy}")
    return " ".join(segments)


def bitmap(size):
    side = size * 4
    scale = side / 48
    image = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=round(10 * scale), fill=DEEP)
    draw.polygon([(round(x * scale), round(y * scale)) for x, y in MONOGRAM], fill=MINT)
    draw.line([(round(x * scale), round(y * scale)) for x, y in TREND], fill=MINT,
              width=max(1, round(2.8 * scale)), joint="curve")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    intro = '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="NOVA LAB" '
    (ROOT / "nova-icon.svg").write_text(intro + 'viewBox="0 0 48 48">' + icon_svg() + "</svg>\n",
                                       encoding="utf-8", newline="\n")
    for filename, color in (("nova-logo.svg", INK), ("nova-logo-light.svg", INK), ("nova-logo-dark.svg", LIGHT)):
        svg = (intro + 'viewBox="0 0 192 48">' + icon_svg()
               + f'<path transform="translate(60 32) scale(1 -1)" d="{wordmark_path()}" fill="{color}"/></svg>\n')
        (ROOT / filename).write_text(svg, encoding="utf-8", newline="\n")
    for size in (16, 32, 48):
        bitmap(size).save(ROOT / f"favicon-{size}x{size}.png")
    bitmap(180).save(ROOT / "apple-touch-icon.png")
    bitmap(48).save(ROOT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    bitmap(192).save(ROOT / "nova-icon.png")
    wordmark = Image.new("RGBA", (768, 192))
    wordmark.alpha_composite(bitmap(192))
    draw = ImageDraw.Draw(wordmark)
    font = ImageFont.truetype(fonts.findfont(fonts.FontProperties(family="DejaVu Sans", weight="bold")), 92)
    draw.text((240, 128), "NOVA LAB", font=font, fill=INK, anchor="ls")
    wordmark.save(ROOT / "nova-logo.png")


if __name__ == "__main__":
    main()
