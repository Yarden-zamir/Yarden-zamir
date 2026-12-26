"""Draws README.md and profile/img/ from profile/data.json. Reads nothing else, so it always works."""
import datetime as dt
import json
import math
import os
import re
from pathlib import Path

import draw
import shop
from collect import DATA, LOGIN, NOW, SIGN_DAYS, ago, host_of, is_dead
from draw import BOLD, LIGHT, MONO, SANS, Picture, boxes, drawable, line, middle, paper, picture, rule, things, width

HERE = Path(__file__).parent
OLD_AFTER_DAYS = 3
TAP = f"{LOGIN.lower()}/tap"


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
    draw.IMG.mkdir(exist_ok=True)
    for old_picture in draw.IMG.glob("*.svg"):
        old_picture.unlink()
    github, sites, tap = data["github"]["data"], data["sites"]["data"], data["tap"]["data"]
    own = [r for r in github["repos"] if not r["isFork"]]
    grave = sum(map(is_dead, own)) + data["account"]["data"]["private_grave"]
    tourists = sum(r["isFork"] and not r["commits"] for r in github["repos"])
    numbers = data["account"]["data"]
    stars = sum(r["stargazerCount"] for r in own) + numbers["private_stars"]
    downloads = [("Modrinth", sum(m["downloads"] for m in data["modrinth"]["data"].values() if m["own"]), "green"),
                 ("CurseForge", sum(data["curseforge"]["data"].values()), "violet"),
                 ("GitHub", sum(data["releases"]["data"].values()), "accent")]
    total = sum(n for _, n, _ in downloads)
    # The site with the newest commit comes first. Sites without a known commit or release stand at the end.
    live = sorted(((h, s) for h, s in sites.items() if s["live"]), key=lambda s: s[0])
    live.sort(key=lambda s: (s[1].get("changed", ""), s[1]["since"]), reverse=True)
    tap = sorted(tap, key=lambda f: f["updatedAt"], reverse=True)
    domain = host_of(github["website"])
    at = {name: dt.datetime.fromisoformat(source["at"]) for name, source in data.items()}
    old = sorted(name for name, when in at.items() if NOW - when > dt.timedelta(days=OLD_AFTER_DAYS))
    day = min(at.values())
    level, top = grade(numbers, stars)
    risen = [name.split("/")[1] for name in github["risen"]]
    down = [(h, s) for h, s in sites.items() if s.get("down", "") > ago(SIGN_DAYS)[:10]]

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
        graveyard = f"{drawable(risen[0])} is back from the dead!" if risen else "projects with no commit from me in 2+ years"
        for name, n, note, shapes in (("Graveyard", grave, graveyard, ["stone"] * grave),
                                      ("Tourist forks", tourists, "forked, looked around, never committed", ["bag"] * tourists)):
            line(p, x, right, y, name, str(n))
            p.text(x, y + 17, note, SANS, 12.5, "muted")
            things(p, shapes, x, y + 24, 1.03, 14.1, 27, 19)
            extra = len(risen) if name == "Graveyard" else 0
            for i in range(extra):  # Who came back stands after the stones, and is bigger.
                spot = n + 2 * i + (1 if (n + 2 * i) % 27 == 26 else 0)
                things(p, ["risen"], x + spot % 27 * 14.1 + 4, y + 16 + spot // 27 * 19, 1.6, 1, 1, 1)
            y += 24 + 19 * math.ceil((n + 2 * extra) / 27) + 21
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
            if site.get("down"):
                size = 14
                while width(name, BOLD, size) > w - 104:
                    size -= 0.3
                p.text(14, h / 2 + 5.5, name, BOLD, size, "muted")
                p.tag(w - 11, h / 2 - 8, "back soon", "coral", -7)
                return 36
            p.parts.append(f'<path d="M34 5V{h - 3}" stroke="{p.theme["muted"]}" stroke-width="1.3" stroke-dasharray="2.5 3"/>')
            year = "’" + site["since"][2:4]
            p.text(20 - width(year, MONO, 11.5) / 2, h / 2 + 4.5, year, MONO, 11.5, "muted")
            size = 15.5
            while width(name, BOLD, size) > w - 56:
                size -= 0.3
            p.text(43, h / 2 + 5.5, name, BOLD, size)
            return 36
        title = "back soon" if site.get("down") else site["title"] if site["title"] != host else ""
        return picture("ticket-" + re.sub(r"[^a-z0-9]+", "-", host), 187, f"{name}: {title}" if title else name, draw, f"https://{host}/")

    counts = f"{github['contributions']:,} contributions in 12 months, grade {level}, {total:,} downloads, {grave} projects in the graveyard, {tourists} tourist forks"
    tickets = [ticket(host, site) for host, site in down + live]
    tap_card = picture("tap", 382, f"On tap: {len(tap)} Homebrew tools. " + ", ".join(f["name"] for f in tap), menu, f"https://brew.{domain}")
    # The receipt floats at the left. The card ends where the receipt ends, and the tickets after it use the full width.
    free = receipt(Picture(440, 0, LIGHT, "")) - menu(Picture(382, 0, LIGHT, ""))
    before = max(0, 2 * int(free // 40))
    pictures = [picture("receipt", 440, f"Receipt of {long_date(day)}: {counts}", receipt, left=True),
                *tickets[:before], tap_card, *tickets[before:]]
    status = f"⚠️ **Some of these numbers are old.** The last full update was on {long_date(day)}." if old else f"Updated on {long_date(day)}."
    # A fork counts here too: the belt shows where the work went.
    week = sorted((r for r in github["repos"] if r["week"] and r["name"] != LOGIN and not r["name"].startswith(".")), key=lambda r: (r["week"], r["last"]), reverse=True)
    mood = shop.mood(github["days"], github["joined"], bool(risen), day.date())
    scene = f"{shop.MOODS[mood]} It stands at the checkout. On the belt: the {len(week)} projects of this week, " + ", ".join(f"{r['name']} {r['week']}" for r in week)
    # Two halves: beside each other on a desktop, below each other on a phone.
    checkout = "".join(picture(f"checkout-{i + 1}", shop.WIDE // 2, scene if i == 0 else "", lambda p: shop.checkout(p, week, mood), start=i * shop.WIDE // 2, full=shop.WIDE) for i in (0, 1))
    everything = sorted((r for r in own if not r["name"].startswith(".")), key=lambda r: r["commits"], reverse=True)
    long = picture("everything", 440, f"All {len(everything)} public projects by commits: " + ", ".join(f"{r['name']} {r['commits']}" for r in everything), lambda p: shop.everything(p, everything))
    page = ["<!-- profile/render.py writes this file twice a day. Edit profile/intro.md or the script, not this file. -->",
            (HERE / "intro.md").read_text().strip(), checkout, " ".join(pictures), '<br clear="left">',
            f"<details><summary><b>Print the full receipt</b> (it is long)</summary><br>\n\n{long}\n\n</details>",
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
