"""The shop around the receipt: the checkout with the cat, and the receipt that is too long."""
import datetime as dt
import math

from collect import is_dead
from draw import BOLD, MONO, SANS, drawable, icon, line, middle, paper, rule, things, width

WIDE = 836
NAMED = 13  # The busiest projects get a big box with a name.
PILE = 9  # The small boxes stand in up to 3 layers on this many places.
SLOT = 31.6  # The 13th box ends at the middle, so no box is cut where the two halves meet.
INK = "#19191b"

# What the cat does, by the contributions of the best of the last two days.
MOODS = {
    "party": "A black cat with a party hat: it is the GitHub birthday.",
    "spooked": "A black cat with its fur on end: a project came back from the dead.",
    "holiday": "A black cat with sunglasses and a drink: no contributions for three days.",
    "asleep": "A black cat, asleep: a day with no contributions.",
    "bored": "A bored black cat: fewer than 10 contributions.",
    "working": "A black cat at work: 10 to 49 contributions.",
    "focused": "A black cat with glasses: 50 to 99 contributions.",
    "amazed": "A black cat with huge eyes: 100 contributions or more.",
    "overclocked": "A black cat with spinning eyes and a coffee: 300 contributions or more.",
}
SCREEN = {"party": "hooray", "spooked": "BOO", "holiday": "closed-ish", "asleep": "zzz", "bored": "...", "amazed": "beep!!", "overclocked": "beepbeep"}


def mood(days, joined, risen, today):
    """`days` holds [date, contributions], oldest first. Today is often not over, so the better of the last two days counts."""
    if today.strftime("%m-%d") == joined[5:]:
        return "party"
    if risen:
        return "spooked"
    recent = [n for day, n in days if dt.date.fromisoformat(day) <= today]
    if len(recent) >= 4 and not any(recent[-4:]):
        return "holiday"
    n = max(recent[-2:], default=0)
    return next(name for least, name in ((300, "overclocked"), (100, "amazed"), (50, "focused"), (10, "working"), (1, "bored"), (0, "asleep")) if n >= least)


def path(p, d, fill="none", stroke="none", thick=1.5):
    p.parts.append(f'<path d="{d}" fill="{p.theme.get(fill, fill)}" stroke="{p.theme.get(stroke, stroke)}" stroke-width="{thick}" stroke-linecap="round" stroke-linejoin="round"/>')


def dot(p, x, y, r, fill="none", stroke="none", thick=1.5):
    p.parts.append(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{p.theme.get(fill, fill)}" stroke="{p.theme.get(stroke, stroke)}" stroke-width="{thick}"/>')


def centered(p, x, y, text, font, size, fill):
    p.text(x - width(text, font, size) / 2, y, text, font, size, fill)


def cat(p, x, y, mood):
    """Sits at x with its feet at y, about 125 high."""
    fur, back = "ink", "surface"
    low = 22 if mood == "asleep" else 8 if mood == "bored" else 0  # A tired head hangs lower.
    if mood == "spooked":
        spikes = "".join(f"L{x + side * a} {y - b}" for side, points in ((-1, [(48, 14), (36, 22), (50, 34), (36, 42), (46, 58), (26, 60)]), (1, [(26, 60), (46, 58), (36, 42), (50, 34), (36, 22), (48, 14)])) for a, b in points)
        path(p, f"M{x - 36} {y}{spikes}L{x + 36} {y}Z", fur)
        path(p, f"M{x + 30} {y - 8}Q{x + 58} {y - 20} {x + 50} {y - 92}", stroke=fur, thick=13)
    else:
        path(p, f"M{x - 36} {y}C{x - 40} {y - 46} {x - 26} {y - 62} {x} {y - 62}S{x + 40} {y - 46} {x + 36} {y}Z", fur)
        path(p, f"M{x - 30} {y - 16}Q{x - 60} {y - 20} {x - 70} {y - 8}", stroke=fur, thick=9)
    h = y + low
    ears = f"M{x - 28} {h - 74}L{x - 31} {h - 112}L{x - 13} {h - 98}H{x + 13}L{x + 31} {h - 112}L{x + 28} {h - 74}"
    if mood in ("bored", "asleep"):
        ears = f"M{x - 28} {h - 74}L{x - 39} {h - 103}L{x - 13} {h - 98}H{x + 13}L{x + 39} {h - 103}L{x + 28} {h - 74}"
    path(p, f"{ears}A28 24 0 0 1 {x - 28} {h - 74}Z", fur)
    for side in (-1, 1):
        ex, ey = x + side * 11, h - 80
        if mood == "asleep":
            path(p, f"M{ex - 5} {ey}Q{ex} {ey + 5} {ex + 5} {ey}", stroke="accent", thick=2)
        elif mood == "party":
            path(p, f"M{ex - 5} {ey + 2}Q{ex} {ey - 5} {ex + 5} {ey + 2}", stroke="accent", thick=2.2)
        elif mood == "holiday":
            path(p, f"M{ex - 9} {ey - 5}H{ex + 9}Q{ex + 9} {ey + 7} {ex} {ey + 7}T{ex - 9} {ey - 5}Z", "coral", back, 1.2)
        elif mood == "overclocked":
            dot(p, ex, ey, 8.5, "accent")
            dot(p, ex, ey, 5.8, stroke=INK, thick=1.5)
            dot(p, ex, ey, 2.6, stroke=INK, thick=1.5)
        else:
            size, pupil = {"amazed": (9, 6), "spooked": (9, 1.6)}.get(mood, (4.8, 2))
            dot(p, ex, ey, size, "accent")
            dot(p, ex + (1.5 if mood == "bored" else 0), ey, pupil, INK)
            if mood == "bored":
                path(p, f"M{ex - 6} {ey - 6}H{ex + 6}V{ey - .5}H{ex - 6}Z", fur)
            if mood == "focused":
                dot(p, ex, ey, 9, stroke=back, thick=2)
            if mood == "amazed":
                dot(p, ex - 2, ey - 2.5, 1.7, "#ffffff")
    if mood == "focused":
        path(p, f"M{x - 2} {h - 80}H{x + 2}", stroke=back, thick=2)
    if mood == "holiday":
        path(p, f"M{x - 3} {h - 85}H{x + 3}", stroke=back, thick=2.5)
    path(p, f"M{x - 3} {h - 69}H{x + 3}L{x} {h - 66}Z", "coral", "coral", 1)
    if mood in ("spooked", "amazed", "overclocked"):
        dot(p, x, h - 60, 2.6, back)
    badge = y - 40 + low * .6
    p.rect(x - 22, badge, 44, 17, "accent", 3, 1.2)
    centered(p, x, badge + 12, "YARDEN", BOLD, 9.5, INK)
    if mood == "asleep":
        for i, size in enumerate((11, 14, 18)):
            p.text(x + 30 + i * 9, h - 100 - i * 13, "z", BOLD, size, "muted")
    if mood == "party":
        path(p, f"M{x - 13} {h - 98}L{x + 2} {h - 128}L{x + 13} {h - 98}Z", "violet", "ink")
        dot(p, x + 2, h - 129, 4, "accent", "ink", 1.2)
        for a, b, c in ((-46, 110, "coral"), (-38, 92, "info"), (42, 116, "green"), (48, 94, "coral"), (36, 134, "info")):
            p.rect(x + a, h - b, 4.5, 4.5, c, 1)
    if mood in ("holiday", "overclocked"):  # A drink in front: juice, or a lot of coffee.
        cup = x - 62
        path(p, f"M{cup - 9} {y - 25}H{cup + 9}L{cup + 7} {y}H{cup - 7}Z", "#ffad4d" if mood == "holiday" else "surface", "ink")
        if mood == "holiday":
            path(p, f"M{cup} {y - 25}L{cup + 8} {y - 44}", stroke="ink")
            path(p, f"M{cup - 7} {y - 38}Q{cup + 4} {y - 56} {cup + 21} {y - 46}Z", "coral", "ink", 1.2)
        else:
            path(p, f"M{cup + 8.5} {y - 20}h4a4 4 0 0 1 0 10h-5", stroke="ink")
            path(p, f"M{cup - 7.5} {y - 19}H{cup + 7.5}", stroke="#7a4a21", thick=4)
            path(p, f"M{cup - 3} {y - 31}q-3 -4 0 -8M{cup + 4} {y - 31}q-3 -4 0 -8", stroke="muted")
    if mood == "spooked":
        centered(p, x - 48, h - 96, "!", BOLD, 26, "coral")


def checkout(p, week, mood, icons={}):
    """One box on the belt for each project of this week, and the cat behind the till."""
    floor = 184
    p.rect(1, floor, WIDE - 2, 14, "grave", 7, 1.5)
    for x in range(12, WIDE - 4, 26):
        dot(p, x, floor + 7, 3.4, "surface", "ink", 1.2)
    colors = ("green", "accent", "info", "violet", "coral")
    for i, r in enumerate(week[:NAMED]):
        name, x = drawable(r["name"]), 8.5 + i * SLOT
        tall = 54 + min(82, 11 * math.log2(r["week"] + 1))
        picture = icons.get(r["nameWithOwner"])
        foot = 28 if picture else 6  # The name starts above the icon.
        p.rect(x, floor - tall, 27, tall, colors[i % 5], 3, 1.5)
        p.rect(x, floor - tall, 27, 7, "#ffffff", 3, 1.2)
        size = min(12.5, 12 * (tall - 10 - foot) / width(name, BOLD, 12))
        p.parts.append(f'<g transform="translate({x + 17.8:.1f} {floor - foot}) rotate(-90)">')
        p.text(0, 0, name, BOLD, size, INK)
        p.parts.append("</g>")
        if picture:
            icon(p, x + 4, floor - 24, 19, picture, on_color=True)
        centered(p, x + 13.5, floor - tall - 5, f"{r['week']:,}", BOLD, 11, "ink")
    # The quiet projects are still there, as a pile of small boxes without a name.
    small = week[NAMED:]
    base = next((b for b in range(1, PILE) if 3 * b - 3 >= len(small) or b >= len(small)), PILE)
    left, spot = len(small), 0
    for layer in range(3):
        for i in range(min(left, base - layer)):
            x, y = 8.5 + NAMED * SLOT + (i + layer / 2) * 21.5, floor - 20 * (layer + 1)
            p.rect(x, y, 20, 20, colors[(spot + NAMED) % 5], 2.5, 1.4)
            if picture := icons.get(small[spot]["nameWithOwner"]):
                icon(p, x + 2.5, y + 2.5, 15, picture, radius=2, on_color=True)
            spot += 1
        left = len(small) - spot
    if not week:
        p.text(12, floor - 14, "Nothing on the belt this week. Suspicious.", SANS, 14, "muted")
    path(p, f"M640 {floor}V{floor - 34}h40V{floor}", "stone", "ink")
    path(p, f"M646 {floor - 26}h28", stroke="coral", thick=3)
    path(p, f"M673 {floor - 90}V{floor - 34}", stroke="ink", thick=3)
    p.rect(626, floor - 140, 94, 50, INK, 5, 1.5)
    p.text(636, floor - 120, SCREEN.get(mood, "beep"), MONO, 13, "#6ee7a0")
    p.text(636, floor - 102, f"x{len(week)}", BOLD, 16, "#6ee7a0")
    cat(p, 776, floor, mood)
    note = "The last 7 days. The number is my commits this week."
    if left:
        note = f"The last 7 days, and {left} more projects in the cart."
    p.text(4, floor + 35, note, SANS, 12.5, "muted")
    return floor + 44


def everything(p, projects):
    x, right = 26, p.width - 29
    if p.height:
        paper(p)
    middle(p, 44, "The full receipt", BOLD, 22)
    middle(p, 62, "every public project, by commits from me", SANS, 13, "muted")
    rule(p, x, right, 76)
    y = 98
    for r in projects:
        name, commits = drawable(r["name"]) or r["name"], f"{r['commits']:,}"
        name = name if len(name) < 34 else name[:32] + "…"
        line(p, x, right, y, name, commits, 12.8)
        if is_dead(r):
            things(p, ["stone"], right - 23 - width(commits, MONO, 12.8), y - 10.5, .82, 1, 1, 1)
        y += 18.5
    rule(p, x, right, y - 4)
    line(p, x, right, y + 22, "Commits, all time", f"{sum(r['commits'] for r in projects):,}", 16)
    line(p, x, right, y + 46, "Finished", "pending", 16)
    middle(p, y + 76, "Thank you for scrolling", MONO, 12, "muted")
    return y + 104
