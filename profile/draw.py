"""The drawing tools: colors, letters, receipts, and shapes to count."""
import html
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).parent
IMG = HERE / "img"

# The tokens of kitshn (packages/ui/src/styles/tokens.css).
LIGHT = dict(surface="#ffffff", raised="#f4f4f2", ink="#19191b", muted="#606066", border="#19191b", shadow="#19191b",
             accent="#ffd23f", green="#6ee7a0", info="#5cc8ff", violet="#c4b5fd", coral="#ff7a6b", stone="#c8c8c3",
             grave="#8f8f8a", foam="#e9dcc0", stamp="#d8412f")
DARK = LIGHT | dict(surface="#1e1e23", raised="#27272e", ink="#f4f4ef", muted="#a1a1aa", border="#3c3c46", shadow="#070709",
                    green="#4ade80", violet="#b79eff", stone="#52525b", grave="#7d7d86", foam="#ffffff", stamp="#ff8a7c")
ON_COLOR = "#19191b"

# ---------- Drawing ----------

# A picture on GitHub cannot load a font, so text is drawn as outlines (Bricolage Grotesque and JetBrains Mono, SIL OFL 1.1).
FONTS = json.loads((HERE / "glyphs.json").read_text())
SANS, BOLD, MONO = "sans500", "sans800", "mono500"


def drawable(text):
    return re.sub(r"\s+", " ", "".join(c for c in text if c in FONTS[SANS]["glyphs"])).strip()


def width(text, font, size, track=0):
    return sum(FONTS[font]["glyphs"][c][0] / FONTS[font]["em"] * size + track for c in text)


class Picture:
    def __init__(self, width, height, theme, title):
        self.width, self.height, self.theme, self.title, self.parts, self.letters = width, height, theme, title, [], {}
        self.view = (0, width)  # What shows of the drawing. A part outside of it needs no big data.

    def rect(self, x, y, w, h, fill, radius=0, border=0):
        line = f' stroke="{self.theme["border"]}" stroke-width="{border}"' if border else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{self.theme.get(fill, fill)}"{line}/>')

    def text(self, x, y, text, font=SANS, size=13.5, fill="ink", end=False, track=0):
        if end:
            x -= width(text, font, size, track)
        # Each letter is drawn once per picture, in the units of its font, and used again wherever it appears.
        scale, at, letters = size / FONTS[font]["em"], 0, []
        for char in text:
            advance, d = FONTS[font]["glyphs"][char]
            if d:
                name = f"{font[0]}{font[-3]}{ord(char):x}"
                self.letters[name] = d
                letters.append(f'<use href="#{name}" x="{at:.0f}"/>')
            at += advance + track / scale
        self.parts.append(f'<g fill="{self.theme.get(fill, fill)}" transform="translate({x:.1f} {y:.1f}) scale({scale:.5f} -{scale:.5f})">{"".join(letters)}</g>')

    def tag(self, right, y, text, fill, tilt=0):
        text = text.upper()
        w = width(text, BOLD, 10.5, 0.45) + 12
        self.parts.append(f'<g transform="rotate({tilt} {right - w / 2:.1f} {y + 9})">')
        self.rect(right - w, y, w, 18, fill, 4, 1.5)
        self.text(right - w + 6, y + 12.8, text, BOLD, 10.5, "ink" if fill == "raised" else ON_COLOR, track=0.45)
        self.parts.append("</g>")

    def svg(self):
        letters = "".join(f'<path id="{name}" d="{d}"/>' for name, d in sorted(self.letters.items()))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}" role="img">'
                f'<title>{html.escape(self.title)}</title><defs>{letters}</defs>{"".join(self.parts)}</svg>\n')


def icon(p, x, y, size, address, name="", key="", radius=4, on_color=False):
    """The icon of a site on a light tile, so a dark icon shows in the dark too. Without one, the first letter in a color."""
    if address:
        if x + size < p.view[0] or x > p.view[1]:
            return
        tile = f"tile{len(p.parts)}"
        if p.theme is DARK or on_color:
            p.rect(x, y, size, size, "#ffffff" if on_color else "ink", radius)
        p.parts.append(f'<clipPath id="{tile}"><rect x="{x:g}" y="{y:g}" width="{size}" height="{size}" rx="{radius}"/></clipPath>'
                       f'<image href="{html.escape(address)}" x="{x:g}" y="{y:g}" width="{size}" height="{size}" clip-path="url(#{tile})"/>')
        return
    p.rect(x, y, size, size, ("green", "accent", "info", "violet", "coral")[sum(map(ord, key)) % 5], 4, 1.2)
    letter = next((c for c in name.upper() if c.isalnum()), "?")
    p.text(x + size / 2 - width(letter, BOLD, 12.5) / 2, y + size / 2 + 4.5, letter, BOLD, 12.5, ON_COLOR)


def picture(name, wide, alt, draw, link=None, left=False, start=0, full=None):
    """Saves a light and a dark picture, and returns the HTML that shows the right one. `draw` returns the height.
    `start` and `full` cut one part out of a wider drawing, so its parts can stand side by side or below each other."""
    height = round(draw(Picture(full or wide, 0, LIGHT, alt)))
    for theme_name, theme in (("light", LIGHT), ("dark", DARK)):
        p = Picture(full or wide, height, theme, alt)
        p.view = (start, start + wide)
        draw(p)
        svg = p.svg().replace(f'width="{p.width}" height="{height}" viewBox="0 0 {p.width}', f'width="{wide}" height="{height}" viewBox="{start} 0 {wide}', 1)
        (IMG / f"{name}-{theme_name}.svg").write_text(svg)
    tag = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="profile/img/{name}-dark.svg">'
           f'<img{' align="left"' if left else ""} src="profile/img/{name}-light.svg" alt="{html.escape(alt)}"></picture>')
    return f'<a href="{html.escape(link)}">{tag}</a>' if link else tag


# ---------- Paper ----------

def paper(p):
    """A receipt with a torn edge at the top and the bottom."""
    tooth, count = 9, round((p.width - 5) / 11)
    step = (p.width - 5) / count
    bottom = p.height - 5
    for shift, look in ((3, f'fill="{p.theme["shadow"]}"'), (0, f'fill="{p.theme["surface"]}" stroke="{p.theme["border"]}" stroke-width="1.5" stroke-linejoin="round"')):
        x, y = 1.5 + shift, 1.5 + shift
        d = f"M{x} {y + tooth}" + "".join(f"L{x + (i + .5) * step:.1f} {y}L{x + (i + 1) * step:.1f} {y + tooth}" for i in range(count))
        d += f"V{bottom - tooth + shift}" + "".join(f"L{x + (i + .5) * step:.1f} {bottom + shift}L{x + i * step:.1f} {bottom - tooth + shift}" for i in reversed(range(count)))
        p.parts.append(f'<path d="{d}Z" {look}/>')


def rule(p, x, right, y):
    p.parts.append(f'<path d="M{x} {y}H{right}" stroke="{p.theme["muted"]}" stroke-width="1.3" stroke-dasharray="5 4"/>')


def middle(p, y, text, font, size, fill="ink", track=0):
    p.text((p.width - 3 - width(text, font, size, track)) / 2, y, text, font, size, fill, track=track)


def line(p, x, right, y, name, value, size=14.5):
    p.text(x, y, name, SANS, size)
    p.text(right, y, value, MONO, size, end=True)
    start, stop = x + width(name, SANS, size) + 7, right - width(value, MONO, size) - 7
    p.parts.append(f'<path d="M{start:.0f} {y - 3}H{stop:.0f}" stroke="{p.theme["muted"]}" stroke-width="1.5" stroke-linecap="round" stroke-dasharray=".1 5"/>')


# One thing is one shape. Each shape stands in a cell of 12 by 14.
SHAPES = {
    "stone": [("M1.5 14V6a4.5 4.5 0 0 1 9 0v8ZM4 6.4v1.3h4V6.4ZM4 9v1.3h4V9Z", "grave")],
    "bag": [("M4 4V2.500h4V4h2.500A1 1 0 0 1 11.500 5v8a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM5 4h2V3.500H5Z", "coral")],
    # A stone in two halves, with a green hand between them.
    "risen": [("M.6 14L-.6 8.600A4.500 4.500 0 0 1 2.200 4.600L3 7.200 1.900 9 3.700 11.200 3.300 14ZM11.400 14L12.600 8.600A4.500 4.500 0 0 0 9.800 4.600L9 7.200 10.100 9 8.300 11.200 8.700 14Z", "grave"),
              ("M4.600 14V6.500L3 4.300 3.900 3.600 5 4.900V1.300H5.900V4.300H6.300V.5H7.200V4.300H7.600V1.500H8.500V7.500L7.600 9V14Z", "green")],
    "beer": [("M1.500 4h7l-.6 10H2.100Z", "accent"), ("M1 4a2 2 0 0 1 2-2.500 2.500 2.500 0 0 1 4 0A2 2 0 0 1 9 4Z", "foam"),
             ("M8.500 6h2.600v5H8.300V9.700h1.500V7.300H8.500Z", "accent")],
}


def things(p, shapes, x, y, scale, step, per_row, row):
    for i, shape in enumerate(shapes):
        for d, fill in SHAPES[shape]:
            p.parts.append(f'<path transform="translate({x + i % per_row * step:.2f} {y + i // per_row * row:.2f}) scale({scale})" d="{d}" fill="{p.theme[fill]}" fill-rule="evenodd"/>')


def boxes(p, groups, x, y):
    """One small box per 1,000 downloads, in the color of its platform."""
    colors = [color for _, n, color in groups for _ in range(round(n / 1000))]
    per_row = 48
    for i, color in enumerate(colors):
        p.rect(x + i % per_row * 7.95, y + i // per_row * 8.4, 6.4, 6.4, color, 1)
    return math.ceil(len(colors) / per_row) * 8.4
