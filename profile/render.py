"""Draws README.md and profile/img/ from profile/data.json. Reads nothing else, so it always works."""
import datetime as dt
import html
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from collect import LOGIN, DATA, NOW, ago, host_of, slim

HERE = Path(__file__).parent
IMG = HERE / "img"
OLD_AFTER_DAYS = 3
CARDS, SITES, TOOLS, MODS = 6, 8, 8, 5
NOT_FOR_STRANGERS = re.compile(r"\b(placeholder|superseded|deprecated|experiments?)\b", re.I)
TAP = f"{LOGIN.lower()}/tap"

# The tokens of kitshn (packages/ui/src/styles/tokens.css).
LIGHT = dict(surface="#ffffff", raised="#f4f4f2", ink="#19191b", muted="#606066", border="#19191b", shadow="#19191b",
             accent="#ffd23f", green="#6ee7a0", info="#5cc8ff", violet="#c4b5fd", coral="#ff7a6b", stone="#c8c8c3")
DARK = LIGHT | dict(surface="#1e1e23", raised="#27272e", ink="#f4f4ef", muted="#a1a1aa", border="#3c3c46", shadow="#070709",
                    green="#4ade80", violet="#b79eff", stone="#52525b")
ON_COLOR = "#19191b"
# Three pictures fit beside each other on a desktop, two on a small laptop, one on a phone.
W = 278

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


def wrap(text, size, room, most):
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if width(longer, SANS, size) <= room:
            lines[-1] = longer
        else:
            lines.append(word)
    if len(lines) > most:
        lines = lines[:most]
        while width(lines[-1].rstrip(",;:.") + "…", SANS, size) > room and " " in lines[-1]:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] = lines[-1].rstrip(",;:.") + "…"
    return lines


class Picture:
    def __init__(self, height, theme, title):
        self.height, self.theme, self.title, self.parts = height, theme, title, []

    def rect(self, x, y, w, h, fill, radius=0, border=0):
        line = f' stroke="{self.theme["border"]}" stroke-width="{border}"' if border else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{self.theme.get(fill, fill)}"{line}/>')

    def box(self, x, y, w, h, fill="surface", radius=8):
        self.rect(x + 3, y + 3, w, h, "shadow", radius)
        self.rect(x, y, w, h, fill, radius, 1.5)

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
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{self.height}" viewBox="0 0 {W} {self.height}" role="img">'
                f'<title>{html.escape(self.title)}</title>{"".join(self.parts)}</svg>\n')


def picture(name, height, alt, draw, link=None):
    """Saves a light and a dark picture, and returns the HTML that shows the right one."""
    for theme_name, theme in (("light", LIGHT), ("dark", DARK)):
        p = Picture(height, theme, alt)
        draw(p)
        (IMG / f"{name}-{theme_name}.svg").write_text(p.svg())
    tag = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="profile/img/{name}-dark.svg">'
           f'<img src="profile/img/{name}-light.svg" alt="{html.escape(alt)}"></picture>')
    return f'<a href="{html.escape(link)}">{tag}</a>' if link else tag


# ---------- Projects ----------

def tidy(text, name):
    """The first sentences of a description, without the name of the project in front."""
    text = re.sub(r"\s*\([^)]*(Active Site|recipe)\)|\s*Deploys with kitshn\.?", "", text or "", flags=re.I).strip()
    start = r"[\W_]*".join(map(re.escape, re.findall(r"[A-Za-z]+|\d+", re.sub(r"\W?\d+$", "", name))))
    text = re.sub(rf"^{start}(\s*[:–—-]\s*|\s+(?=an?\s))", "", text, flags=re.I)
    if len(re.findall(r"[A-Za-z]{2,}", text)) < 3:
        return ""
    first, *rest = re.split(r"(?<=[.!?])\s+", text)
    for sentence in rest:
        if len(first) + len(sentence) > 125:
            break
        first += " " + sentence
    return first[0].upper() + first[1:]


def projects(data):
    github, sites, tap = data["github"]["data"], data["sites"]["data"], data["tap"]["data"]
    modrinth = {slim(slug): (slug, m) for slug, m in data["modrinth"]["data"].items()}
    curseforge = {slim(slug): n for slug, n in data["curseforge"]["data"].items()}
    formulae = {f["name"].lower(): f for f in tap}
    live, tools, mods = [], [], []
    for r in github["repos"]:
        # The page itself, the tap and sites under the domain of somebody else are not projects to show.
        if r["isFork"] or r["isArchived"] or r["name"] == LOGIN or r["name"].startswith("homebrew-") or "." in r["name"]:
            continue
        slug, listing = modrinth.get(slim(r["name"]), (None, None))
        formula = formulae.get(r["name"].lower())
        about = tidy(r["description"], r["name"]) or tidy((formula or {}).get("desc"), r["name"]) or tidy((listing or {}).get("description"), r["name"])
        if not about or NOT_FOR_STRANGERS.search(r["description"] or ""):
            continue
        p = dict(name=r["name"], about=about, url=f"https://github.com/{r['nameWithOwner']}", busy=(r["recent"], r["last"]), downloads=0)
        if site := sites.get(r["nameWithOwner"]):
            live.append(p | dict(kind="live", url=site, tag="live"))
        elif formula:
            tools.append(p | dict(kind="tool", tag=formula["version"], updated=formula["updatedAt"]))
        elif not r["nameWithOwner"].startswith(LOGIN + "/") and (listing["own"] if listing else re.search(r"\bmod(pack)?\b", about, re.I)):
            n = curseforge.get(slim(r["name"]), 0) + data["releases"]["data"].get(r["nameWithOwner"], 0)
            if listing:
                n += listing["downloads"]
                p |= dict(name=listing["title"], url=f"https://modrinth.com/project/{slug}")
            mods.append(p | dict(kind="mod", downloads=n, tag=f"{n:,} downloads" if n else "game mod"))
    live.sort(key=lambda p: p["busy"], reverse=True)
    tools.sort(key=lambda p: p["updated"], reverse=True)
    mods.sort(key=lambda p: p["downloads"], reverse=True)
    return live, tools, mods


# ---------- Page ----------

def long_date(day):
    return f"{day.day} {day:%B %Y}"


def build(data):
    IMG.mkdir(exist_ok=True)
    for old in IMG.glob("*.svg"):
        old.unlink()
    github = data["github"]["data"]
    live, tools, mods = projects(data)
    own = [r for r in github["repos"] if not r["isFork"]]
    started = sum(r["createdAt"] > ago(365) for r in own)
    grave = sum(r["createdAt"] < ago(730) and r["last"] < ago(730) for r in own)
    places = [("Modrinth", sum(m["downloads"] for m in data["modrinth"]["data"].values() if m["own"]), "green"),
              ("CurseForge", sum(data["curseforge"]["data"].values()), "coral"),
              ("GitHub", sum(data["releases"]["data"].values()), "violet")]
    downloads = sum(n for _, n, _ in places)
    at = {name: dt.datetime.fromisoformat(source["at"]) for name, source in data.items()}
    old = sorted(name for name, when in at.items() if NOW - when > dt.timedelta(days=OLD_AFTER_DAYS))
    day = min(at.values())
    height = 192

    def year(p):
        p.box(2, 2, W - 7, height - 7, radius=12)
        p.text(17, 50, f"{github['contributions']:,}", BOLD, 36, track=-0.9)
        p.text(17, 70, "contributions in a year", fill="muted")
        if old:
            p.tag(W - 17, 13, "old numbers", "coral", -3)
        else:
            p.tag(W - 17, 13, f"{day.day} {day:%b}", "raised")
        weeks = github["weeks"]
        step, most, base = (W - 39) / len(weeks), max(n for _, n in weeks) or 1, height - 32
        for i, (_, n) in enumerate(weeks):
            h = max(1.5, 78 * n / most)
            p.rect(17 + i * step, base - h, step - 1.1, h, "accent", 0.8, 0.6)
        first, last = (dt.date.fromisoformat(weeks[i][0]) for i in (0, -1))
        p.text(17, height - 16, f"{first:%b %Y}", MONO, 10.5, "muted")
        p.text(W - 22, height - 16, f"{last:%b %Y}", MONO, 10.5, "muted", end=True)

    def spread(p):
        p.box(2, 2, W - 7, height - 7, radius=12)
        p.text(17, 50, f"{downloads:,}", BOLD, 36, track=-0.9)
        p.text(17, 70, "downloads of my work", fill="muted")
        for i, (name, n, color) in enumerate(places):
            y = 96 + i * 32
            p.text(17, y, name, SANS, 12.5)
            p.text(W - 22, y, f"{n:,}", MONO, 11.5, end=True)
            p.rect(17, y + 6, max(4, (W - 39) * n / max(m for _, m, _ in places)), 8, color, 2, 1)

    facts = [(len(live), "projects open to try", "", "green"), (started, "projects started", "in the last 12 months", "info"),
             (grave, "in the graveyard,", "quiet for 2+ years", "stone")]

    def counts(p):
        h = (height - 7 - 16) / 3
        for i, (n, a, b, color) in enumerate(facts):
            y = 2 + i * (h + 8)
            ink = "ink" if color == "stone" else ON_COLOR
            p.box(2, y, W - 7, h, color)
            p.text(17, y + h / 2 + 10, str(n), BOLD, 28, ink, track=-0.6)
            if b:
                p.text(82, y + h / 2 - 3.5, a, SANS, 13, ink)
                p.text(82, y + h / 2 + 12.5, b, SANS, 13, ink)
            else:
                p.text(82, y + h / 2 + 4.5, a, SANS, 13, ink)

    colors = dict(live="green", tool="accent", mod="violet")

    def card(project):
        def draw(p):
            h = 150
            p.box(2, 2, W - 7, h - 7)
            p.parts.append(f'<path d="M2.75 10a7.25 7.25 0 0 1 7.25-7.25V{h - 5.75}a7.25 7.25 0 0 1-7.25-7.25z" fill="{p.theme[colors[project["kind"]]]}"/>'
                           f'<path d="M10 2.75V{h - 5.75}" stroke="{p.theme["border"]}" stroke-width="1.5"/>')
            size = 18.0
            while width(drawable(project["name"]), BOLD, size, -0.3) > W - 44:
                size -= 0.5
            p.text(22, 31, drawable(project["name"]), BOLD, size, track=-0.3)
            for i, line in enumerate(wrap(drawable(project["about"]), 13, W - 44, 4)):
                p.text(22, 52 + i * 17, line, size=13)
            p.tag(W - 17, h - 33, project["tag"], colors[project["kind"]])
            host = host_of(project["url"])
            if width(host, MONO, 10.5) < W - 54 - width(project["tag"].upper(), BOLD, 10.5, 0.45):
                p.text(22, h - 20, host, MONO, 10.5, "muted")
        name = re.sub(r"[^a-z0-9]+", "-", project["name"].lower()).strip("-")
        return picture(f"card-{name}", 150, f"{project['name']}: {project['about']} ({project['tag']})", draw, project["url"])

    # The busiest projects first, then the one that most people use.
    now = sorted(live + tools + mods, key=lambda p: p["busy"], reverse=True)[:CARDS]
    if mods and mods[0] not in now:
        now[-1] = mods[0]

    def rows(group, most, extra=lambda p: ""):
        lines = []
        for p in [p for p in group if p not in now][:most]:
            about = re.sub(r"([\\`*_\[\]<>|@#])", r"\\\1", p["about"].rstrip("."))
            lines.append(f"- **[{p['name']}]({p['url']})** {about}{extra(p)}")
        return "\n".join(lines)

    website = github["website"] if "//" in github["website"] else f"https://{github['website']}"
    sections = [
        ("What I work on now", " ".join(map(card, now))),
        ("More to open", rows(live, SITES)),
        ("Tools for your terminal", (t := rows(tools, TOOLS)) and f"`brew install {TAP}/<name>`, or see [the whole tap](https://brew.{host_of(website)}).\n\n{t}"),
        ("Mods for your game", rows(mods, MODS, lambda p: f" ({p['downloads']:,} downloads)" if p["downloads"] else "")),
    ]
    status = f"⚠️ **Some of these numbers are old.** The last full update was on {long_date(day)}." if old else f"Updated on {long_date(day)}."
    hero = " ".join([
        picture("year", height, f"{github['contributions']:,} contributions in a year, as of {long_date(day)}", year),
        picture("downloads", height, f"{downloads:,} downloads: " + ", ".join(f"{n:,} on {name}" for name, n, _ in places), spread),
        picture("counts", height, f"{len(live)} projects open to try, {started} started in the last 12 months, {grave} quiet for more than 2 years", counts)])
    page = [
        "<!-- profile/render.py writes this file every day. Edit profile/intro.md or the script, not this file. -->",
        (HERE / "intro.md").read_text().strip(), hero,
        *(f"### {title}\n\n{body}" for title, body in sections if body),
        f"<sub>{status} This page draws itself every day from public data. [All {len(own)} projects](https://github.com/{LOGIN}?tab=repositories)</sub>",
    ]
    (HERE.parent / "README.md").write_text("\n\n".join(page) + "\n")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as f:
            f.write(f"old={' '.join(old)}\n")
    print(f"live {len(live)}, tools {len(tools)}, mods {len(mods)}, downloads {downloads:,}, old: {old or 'nothing'}")


if __name__ == "__main__":
    build(json.loads(DATA.read_text()))
