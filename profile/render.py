"""Draws README.md and profile/img/ from profile/data.json. Reads nothing else, so it always works."""
import datetime as dt
import html
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from collect import DATA, LOGIN, NOW, ago, host_of

HERE = Path(__file__).parent
IMG = HERE / "img"
OLD_AFTER_DAYS = 3
TAP = f"{LOGIN.lower()}/tap"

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


@lru_cache(None)
def outline(font, char):
    width, path = FONTS[font]["glyphs"][char]
    return width / FONTS[font]["em"], re.findall(r"([MLQCZ])([^MLQCZ]*)", path)


def drawable(text):
    return re.sub(r"\s+", " ", "".join(c for c in text if c in FONTS[SANS]["glyphs"])).strip()


def width(text, font, size, track=0):
    return sum(outline(font, c)[0] * size + track for c in text)


class Picture:
    def __init__(self, width, height, theme, title):
        self.width, self.height, self.theme, self.title, self.parts = width, height, theme, title, []

    def rect(self, x, y, w, h, fill, radius=0, border=0):
        line = f' stroke="{self.theme["border"]}" stroke-width="{border}"' if border else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{self.theme.get(fill, fill)}"{line}/>')

    def text(self, x, y, text, font=SANS, size=13.5, fill="ink", end=False, track=0):
        if end:
            x -= width(text, font, size, track)
        scale, d = size / FONTS[font]["em"], []
        for char in text:
            advance, path = outline(font, char)
            for command, numbers in path:
                n = [int(v) for v in numbers.split()]
                d.append(command + " ".join(f"{x + a * scale:.1f} {y - b * scale:.1f}" for a, b in zip(n[::2], n[1::2])))
            x += advance * size + track
        self.parts.append(f'<path fill="{self.theme.get(fill, fill)}" d="{"".join(d)}"/>')

    def tag(self, right, y, text, fill, tilt=0):
        text = text.upper()
        w = width(text, BOLD, 10.5, 0.45) + 12
        self.parts.append(f'<g transform="rotate({tilt} {right - w / 2:.1f} {y + 9})">')
        self.rect(right - w, y, w, 18, fill, 4, 1.5)
        self.text(right - w + 6, y + 12.8, text, BOLD, 10.5, "ink" if fill == "raised" else ON_COLOR, track=0.45)
        self.parts.append("</g>")

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}" role="img">'
                f'<title>{html.escape(self.title)}</title>{"".join(self.parts)}</svg>\n')


def picture(name, wide, alt, draw, link=None, left=False):
    """Saves a light and a dark picture, and returns the HTML that shows the right one. `draw` returns the height."""
    height = round(draw(Picture(wide, 0, LIGHT, alt)))
    for theme_name, theme in (("light", LIGHT), ("dark", DARK)):
        p = Picture(wide, height, theme, alt)
        draw(p)
        (IMG / f"{name}-{theme_name}.svg").write_text(p.svg())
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


# ---------- Page ----------

def grade(numbers, stars):
    """The same weights and medians as github-readme-stats, so the grade means what people expect."""
    fast, slow = (lambda x: 1 - 2**-x), (lambda x: x / (1 + x))
    parts = [(2, fast(numbers["commits"] / 250)), (3, fast(numbers["pull_requests"] / 50)), (1, fast(numbers["issues"] / 25)),
             (1, fast(numbers["reviews"] / 2)), (4, slow(stars / 50)), (1, slow(numbers["followers"] / 10))]
    top = (1 - sum(weight * value for weight, value in parts) / sum(weight for weight, _ in parts)) * 100
    levels = [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+"), (62.5, "B"), (75, "B-"), (87.5, "C+"), (100, "C")]
    return next(name for limit, name in levels if top <= limit), max(1, round(top))


def long_date(day):
    return f"{day.day} {day:%B %Y}"


def build(data):
    IMG.mkdir(exist_ok=True)
    for old_picture in IMG.glob("*.svg"):
        old_picture.unlink()
    github, sites, tap = data["github"]["data"], data["sites"]["data"], data["tap"]["data"]
    own = [r for r in github["repos"] if not r["isFork"]]
    grave = sum(r["createdAt"] < ago(730) and r["last"] < ago(730) for r in own) + data["account"]["data"]["private_grave"]
    tourists = sum(r["isFork"] and not r["commits"] for r in github["repos"])
    numbers = data["account"]["data"]
    stars = sum(r["stargazerCount"] for r in own) + numbers["private_stars"]
    downloads = [("Modrinth", sum(m["downloads"] for m in data["modrinth"]["data"].values() if m["own"]), "green"),
                 ("CurseForge", sum(data["curseforge"]["data"].values()), "violet"),
                 ("GitHub", sum(data["releases"]["data"].values()), "accent")]
    total = sum(n for _, n, _ in downloads)
    live = sorted(((h, s) for h, s in sites.items() if s["live"]), key=lambda s: s[0])
    live.sort(key=lambda s: s[1]["since"], reverse=True)
    tap = sorted(tap, key=lambda f: f["updatedAt"], reverse=True)
    domain = host_of(github["website"])
    at = {name: dt.datetime.fromisoformat(source["at"]) for name, source in data.items()}
    old = sorted(name for name, when in at.items() if NOW - when > dt.timedelta(days=OLD_AFTER_DAYS))
    day = min(at.values())
    level, top = grade(numbers, stars)

    def receipt(p):
        x, right = 28, p.width - 31
        paper(p)
        middle(p, 46, " ".join(w[0].upper() + w[1:] for w in github["name"].split()), BOLD, 25, track=-0.3)
        middle(p, 66, f"github.com/{LOGIN}", MONO, 12.5, "muted")
        middle(p, 85, f"Printed on {long_date(day)}", MONO, 11.5, "muted")
        if old:
            p.tag(right, 22, "old numbers", "coral", -4)
        rule(p, x, right, 100)
        middle(p, 152, f"{github['contributions']:,}", BOLD, 52, track=-1.4)
        middle(p, 173, "contributions in 12 months", SANS, 15, "muted")
        # The weeks are the barcode: a busy week prints a thick bar.
        most = max(n for _, n in github["weeks"]) or 1
        bars = [1 + round(math.sqrt(n / most) * 4) for _, n in github["weeks"]]
        at_x = (p.width - 3 - sum(bars) - 2 * (len(bars) - 1)) / 2
        for bar in bars:
            p.rect(at_x, 186, bar, 48, "ink")
            at_x += bar + 2
        middle(p, 250, f"* {github['contributions']:07d} {day:%Y} *", MONO, 11, "muted", 3)
        rule(p, x, right, 263)
        y = 289
        items = [("Stars earned", stars), ("Commits in 12 months", numbers["commits"]), ("Pull requests", numbers["pull_requests"]),
                 ("Issues", numbers["issues"]), ("Contributed to", numbers["contributed_to"]),
                 ("Releases shipped", sum(r["releases"]["totalCount"] for r in own) + numbers["private_releases"]),
                 ("New projects in 12 months", sum(r["createdAt"] > ago(365) for r in own) + numbers["private_new"])]
        for name, value in items:
            line(p, x, right, y, name, f"{value:,}")
            y += 24
        stamp(p, right - 104, 351, level, top)
        rule(p, x, right, y - 8)
        y += 18
        line(p, x, right, y, "Downloads", f"{total:,}")
        at_x = x
        for name, n, color in downloads:
            p.rect(at_x, y + 9, 8, 8, color, 1.5)
            at_x += 12
            note = f"{name} {n / 1000:.0f}k"
            p.text(at_x, y + 17, note, SANS, 12.5, "muted")
            at_x += width(note, SANS, 12.5) + 14
        p.text(right, y + 17, "box = 1,000", SANS, 12.5, "muted", end=True)
        y += 25 + boxes(p, downloads, x, y + 25) + 22
        for name, n, note, shape in (("Graveyard", grave, "projects with no commit from me in 2+ years", "stone"),
                                     ("Tourist forks", tourists, "forked, looked around, never committed", "bag")):
            line(p, x, right, y, name, str(n))
            p.text(x, y + 17, note, SANS, 12.5, "muted")
            things(p, [shape] * n, x, y + 24, 1.03, 14.1, 27, 19)
            y += 24 + 19 * math.ceil(n / 27) + 21
        rule(p, x, right, y - 8)
        middle(p, y + 17, f"Live on the web: {len(live)}", BOLD, 15)
        middle(p, y + 35, "tear off a ticket", SANS, 13, "muted")
        middle(p, y + 58, "No refunds on abandoned projects", MONO, 11.5, "muted")
        return y + 84

    def menu(p):
        x, right = 24, p.width - 27
        paper(p)
        middle(p, 42, "On tap", BOLD, 21, track=-0.2)
        middle(p, 60, f"{len(tap)} tools, newest first", SANS, 13, "muted")
        step = min(20, (right - x) / len(tap))
        things(p, ["beer"] * len(tap), (p.width - 3 - len(tap) * step + 4) / 2, 71, 1.15, step, len(tap), 0)
        rule(p, x, right, 99)
        y = 122
        for formula in tap:
            line(p, x, right, y, drawable(formula["name"]), drawable(formula["version"].split(",")[0]), 14)
            y += 22
        rule(p, x, right, y - 8)
        middle(p, y + 14, f"$ brew tap {TAP}", MONO, 12.5)
        middle(p, y + 32, "click for the menu", SANS, 12.5, "muted")
        return y + 54

    def ticket(host, site):
        name = host.removesuffix("." + domain).removeprefix("www.") if host != f"www.{domain}" else domain
        name = drawable(name) or name

        def draw(p):
            w, h, r = p.width - 4, 32, 6
            for o, look in ((2.5, f'fill="{p.theme["shadow"]}"'), (0, f'fill="{p.theme["surface"]}" stroke="{p.theme["border"]}" stroke-width="1.5"')):
                p.parts.append(f'<path d="M{5 + o} {1 + o}H{w - 4 + o}Q{w + o} {1 + o} {w + o} {5 + o}V{h / 2 - r + o}A{r} {r} 0 0 0 {w + o} {h / 2 + r + o}V{h - 4 + o}Q{w + o} {h + o} {w - 4 + o} {h + o}'
                               f'H{5 + o}Q{1 + o} {h + o} {1 + o} {h - 4 + o}V{h / 2 + r + o}A{r} {r} 0 0 0 {1 + o} {h / 2 - r + o}V{5 + o}Q{1 + o} {1 + o} {5 + o} {1 + o}Z" {look}/>')
            p.parts.append(f'<path d="M34 5V{h - 3}" stroke="{p.theme["muted"]}" stroke-width="1.3" stroke-dasharray="2.5 3"/>')
            year = "’" + site["since"][2:4]
            p.text(20 - width(year, MONO, 11.5) / 2, h / 2 + 4.5, year, MONO, 11.5, "muted")
            size = 15.5
            while width(name, BOLD, size) > w - 56:
                size -= 0.3
            p.text(43, h / 2 + 5.5, name, BOLD, size)
            return 36
        title = site["title"] if site["title"] != host else ""
        return picture("ticket-" + re.sub(r"[^a-z0-9]+", "-", host), 187, f"{name}: {title}" if title else name, draw, f"https://{host}/")

    counts = f"{github['contributions']:,} contributions in 12 months, grade {level}, {total:,} downloads, {grave} projects in the graveyard, {tourists} tourist forks"
    tickets = [ticket(host, site) for host, site in live]
    tap_card = picture("tap", 382, f"On tap: {len(tap)} Homebrew tools. " + ", ".join(f["name"] for f in tap), menu, f"https://brew.{domain}")
    # The receipt floats at the left. The card ends where the receipt ends, and the tickets after it use the full width.
    free = receipt(Picture(440, 0, LIGHT, "")) - menu(Picture(382, 0, LIGHT, ""))
    before = max(0, 2 * int(free // 40))
    pictures = [picture("receipt", 440, f"Receipt of {long_date(day)}: {counts}", receipt, left=True),
                *tickets[:before], tap_card, *tickets[before:]]
    status = f"⚠️ **Some of these numbers are old.** The last full update was on {long_date(day)}." if old else f"Updated on {long_date(day)}."
    page = ["<!-- profile/render.py writes this file twice a day. Edit profile/intro.md or the script, not this file. -->",
            (HERE / "intro.md").read_text().strip(), " ".join(pictures), '<br clear="left">',
            f"<sub>{status} This page draws itself twice a day. [All {len(own)} projects](https://github.com/{LOGIN}?tab=repositories)</sub>"]
    (HERE.parent / "README.md").write_text("\n\n".join(page) + "\n")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as f:
            f.write(f"old={' '.join(old)}\n")
    print(f"sites {len(live)}, tools {len(tap)}, downloads {total:,}, old: {old or 'nothing'}")


def stamp(p, x, y, level, top):
    p.parts.append(f'<g transform="translate({x} {y}) rotate(-13)"><circle r="41" fill="{p.theme["surface"]}" fill-opacity=".85" stroke="{p.theme["coral"]}" stroke-width="3"/>'
                   f'<circle r="34.5" fill="none" stroke="{p.theme["coral"]}" stroke-width="1.3"/>')
    for text, size, at_y, track in (("GRADE", 9.5, -15, 1), (level, 30, 11, 0), (f"TOP {top}%", 9, 25, 0.5)):
        p.text(-width(text, BOLD, size, track) / 2, at_y, text, BOLD, size, "stamp", track=track)
    p.parts.append("</g>")


if __name__ == "__main__":
    build(json.loads(DATA.read_text()))
