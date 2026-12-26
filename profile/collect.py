"""Collects the public data behind the profile page into profile/data.json.

Needs no secret of its own: GITHUB_TOKEN is the token that GitHub makes for each run. It cannot
read private repositories, so no private name can reach the page.
Each source keeps its last good answer and its date. One broken source never empties the page.
"""
import concurrent.futures as cf
import base64
import datetime as dt
import hashlib
import html
import http.client
import json
import os
import re
import socket
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from xml.etree import ElementTree

LOGIN = "Yarden-zamir"
OWNERS = [LOGIN, "game-design-driven"]
TAP = "https://brew.yarden-zamir.com/formulae.json"
KITSHN = "https://kitshn.yarden-zamir.com"
# Each entry also hides its subdomains, and every other address with the same first word.
HIDDEN = ["example.yarden-zamir.com", "shahar-zamir.com"]
# The kitshn map decides what the page shows: a public site in one of these Rooms stays off it.
HIDDEN_ROOMS = {"Archive", "Private", "Shared files", "Family and friends (public)"}
# Yarden asked for these, whatever their Room.
SHOWN = {f"{name}.yarden-zamir.com" for name in ("money", "hot-cargo-features", "prints", "model-orchestration")}
# Previews, old copies, and addresses that kitshn made up for a file, such as nimble-comet-55.
NOT_A_SITE = re.compile(r"^pr[.-]?\d|\.pr\.|-pr-\d+\.|^[a-z]+-[a-z]+-\d+\.|^[^.]+-(old|next|demo|preview|staging)\.|^(kitshn|github-stats)\.yarden-zamir")
NOT_FOR_STRANGERS = re.compile(r"\b(placeholder|superseded|deprecated|experiments?)\b", re.I)
IGNORED_HEADLINES = {"chore: add MIT license"}  # A housekeeping pass, not work on a project.
RECENT_DAYS = 90
ICON_BYTES = 60_000
GRAVE_DAYS = 730
SIGN_DAYS = 3  # How long a site that is down keeps a ticket that says "back soon".
RISEN_DAYS = 7
DATA = Path(__file__).with_name("data.json")
NOW = dt.datetime.now(dt.timezone.utc)
AGENT = {"User-Agent": "github-profile-page"}


def ago(days):
    return (NOW - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(url, data=None, headers={}, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, {**AGENT, **headers}), timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as error:
            if n == tries - 1 or error.code in (401, 404):
                raise
            time.sleep(4 * 2**n)
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
            if n == tries - 1:
                raise
            time.sleep(4 * 2**n)


def graphql(query, **variables):
    headers = {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"}
    body = json.loads(fetch("https://api.github.com/graphql", json.dumps({"query": query, "variables": variables}).encode(), headers))
    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL: {body['errors'][0]['message']}")
    return body["data"]


REPOS = """query($owner:String!,$after:String){repositoryOwner(login:$owner){repositories(first:50,after:$after,privacy:PUBLIC,ownerAffiliations:OWNER){
pageInfo{hasNextPage endCursor} nodes{databaseId name nameWithOwner description homepageUrl isFork isArchived createdAt stargazerCount releases{totalCount}}}}}"""


def github():
    user = graphql("""query($login:String!){user(login:$login){id name createdAt websiteUrl contributionsCollection{contributionCalendar{
        totalContributions weeks{firstDay contributionDays{date contributionCount}}}}}}""", login=LOGIN)["user"]

    def repos_of(owner):
        found, after = [], None
        while True:
            page = graphql(REPOS, owner=owner, after=after)["repositoryOwner"]["repositories"]
            found += page["nodes"]
            if not page["pageInfo"]["hasNextPage"]:
                return found
            after = page["pageInfo"]["endCursor"]

    # Commit history is slow to count, so ask for a few repositories at a time.
    def commits_of(chunk):
        fields = " ".join(
            f'r{i}:repository(owner:{json.dumps(r["nameWithOwner"].split("/")[0])},name:{json.dumps(r["name"])}){{defaultBranchRef{{target{{... on Commit{{'
            f'recent:history(since:$since,author:{{id:$id}}){{totalCount}} week:history(since:$week,author:{{id:$id}}){{totalCount}} last:history(first:3,author:{{id:$id}}){{totalCount nodes{{committedDate messageHeadline}}}}}}}}}}}}'
            for i, r in enumerate(chunk))
        data = graphql(f"query($since:GitTimestamp!,$week:GitTimestamp!,$id:ID!){{{fields}}}", since=ago(RECENT_DAYS), week=ago(7), id=user["id"])
        for i, r in enumerate(chunk):
            target = ((data[f"r{i}"] or {}).get("defaultBranchRef") or {}).get("target") or {}
            last = target.get("last", {"totalCount": 0, "nodes": []})
            r["recent"] = target.get("recent", {"totalCount": 0})["totalCount"]
            r["week"] = target.get("week", {"totalCount": 0})["totalCount"]
            r["commits"] = last["totalCount"]
            r["last"] = next((c["committedDate"] for c in last["nodes"] if c["messageHeadline"] not in IGNORED_HEADLINES), "")

    with cf.ThreadPoolExecutor(4) as pool:
        repos = [r for rs in pool.map(repos_of, OWNERS) for r in rs]
        list(pool.map(commits_of, [repos[i:i + 10] for i in range(0, len(repos), 10)]))
    if not repos:
        raise RuntimeError("GitHub returned no repositories")
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = [[w["firstDay"], sum(d["contributionCount"] for d in w["contributionDays"])] for w in calendar["weeks"]]
    days = [[d["date"], d["contributionCount"]] for w in calendar["weeks"] for d in w["contributionDays"]][-14:]
    return {"days": days, "joined": user["createdAt"][:10], "name": user["name"] or LOGIN, "website": user["websiteUrl"] or "", "contributions": calendar["totalContributions"], "weeks": weeks, "repos": repos}


def account(data):
    """The totals that only Yarden's own login sees. send-account.sh puts them in a variable, with the time it read them."""
    sent = json.loads(os.environ.get("ACCOUNT_NUMBERS") or "{}")
    if sent and all(isinstance(n, int) for n in sent["data"].values()):
        data["account"] = {"at": sent["at"], "data": sent["data"]}
    elif "account" not in data:
        sys.exit("the variable ACCOUNT_NUMBERS is empty: run send-account.sh")


def is_dead(repo):
    return repo["createdAt"] < ago(GRAVE_DAYS) and repo["last"] < ago(GRAVE_DAYS)


def rise(before, now):
    """Remembers for a week which project came back from the graveyard."""
    dead = {r["nameWithOwner"] for r in before.get("repos", []) if not r["isFork"] and is_dead(r)}
    risen = {name: day for name, day in before.get("risen", {}).items() if day > ago(RISEN_DAYS)[:10]}
    risen |= {r["nameWithOwner"]: NOW.strftime("%Y-%m-%d") for r in now["repos"] if r["nameWithOwner"] in dead and not is_dead(r)}
    return now | {"risen": risen}


def modrinth():
    """Projects that belong to LOGIN. A mod that LOGIN only helps with belongs to its author."""
    facets = urllib.parse.quote(json.dumps([[f"author:{LOGIN}"]]))
    own = {h["slug"] for h in json.loads(fetch(f"https://api.modrinth.com/v2/search?facets={facets}&limit=100"))["hits"]}
    mods = json.loads(fetch(f"https://api.modrinth.com/v2/user/{LOGIN}/projects"))
    if not own or not mods:
        raise RuntimeError("Modrinth returned no projects")
    keys = ("title", "description", "downloads", "source_url", "project_type")
    return {m["slug"]: {**{k: m[k] for k in keys}, "own": m["slug"] in own} for m in mods}


def slim(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def curseforge(data):
    """CurseForge has no list by author without a key, so look up the names used on Modrinth and GitHub."""
    names = set(data["modrinth"]["data"])
    for r in data["github"]["data"]["repos"]:
        if not r["isFork"] and not r["nameWithOwner"].startswith(LOGIN + "/") and re.fullmatch(r"[\w-]+", r["name"]):
            names.add(r["name"].lower())
    slugs = {n for s in names for n in (s, s.replace("-", ""))}

    def look(path):
        try:
            found = json.loads(fetch(f"https://api.cfwidget.com/minecraft/{path}") or b"{}")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise
        owners = [slim(m["username"]) for m in found.get("members", []) if m["title"] == "Owner"]
        return (path.split("/")[1], found["downloads"]["total"]) if slim(LOGIN) in owners else None

    with cf.ThreadPoolExecutor(6) as pool:
        found = dict(filter(None, pool.map(look, [f"{k}/{s}" for s in sorted(slugs) for k in ("modpacks", "mc-mods")])))
    if not found:
        raise RuntimeError("CurseForge returned no projects")
    return found


# Installers fetch these next to the real file, so they would count one download twice.
SIDE_FILES = re.compile(r"sha256|checksum|\.(sig|asc|sha\d*|blockmap)$|^release\.json$|^latest.*\.(yml|json)$", re.I)


def releases(gh):
    headers = {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"}

    def count(repo):
        total, page = 0, 1
        while True:
            found = json.loads(fetch(f"https://api.github.com/repos/{repo['nameWithOwner']}/releases?per_page=100&page={page}", headers=headers))
            total += sum(a["download_count"] for r in found for a in r["assets"] if not SIDE_FILES.search(a["name"]))
            if len(found) < 100:
                return repo["nameWithOwner"], total
            page += 1

    with cf.ThreadPoolExecutor(6) as pool:
        found = dict(pool.map(count, [r for r in gh["repos"] if not r["isFork"] and r["releases"]["totalCount"]]))
    return {k: v for k, v in found.items() if v}


def tap():
    formulae = json.loads(fetch(TAP))["formulae"]
    if not formulae:
        raise RuntimeError("the tap returned no formulae")
    return [{k: f.get(k) or "" for k in ("name", "version", "desc", "updatedAt")} for f in formulae]


def host_of(url):
    return (urllib.parse.urlparse(url if "//" in url else f"https://{url}").hostname or "").removeprefix("www.")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def hidden(host):
    twin = host.split(".")[0] in {h.split(".")[0] for h in HIDDEN}  # shahar-zamir.com can also answer at shahar-zamir.yarden-zamir.com
    return twin or any(host == h or host.endswith("." + h) for h in HIDDEN)


def icon_links(page):
    """The icons that a page names, the best one for a small picture first: SVG, then small, then the big ones for phones."""
    found = []
    for tag in re.findall(r"""<link\b(?:"[^"]*"|'[^']*'|[^>"'])*>""", page, re.I):
        named = {k.lower(): html.unescape(a or b or c) for k, a, b, c in re.findall(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag)}
        rel, href = named.get("rel", "").lower(), named.get("href", "")
        if href and "icon" in rel and "mask" not in rel:
            size = int((re.match(r"\d+", named.get("sizes", "")) or ["48"])[0])
            found.append((0 if "svg" in tag.lower() else 2 if "apple" in rel else 1, abs(size - 48), href))
    return [href for _, _, href in sorted(found, key=lambda f: f[:2])]


def as_picture(raw):
    """An icon as a data address, or None if it is no picture that every browser can draw."""
    if raw[:4] == b"\0\0\1\0":  # An .ico file holds several sizes. Take the PNG nearest to 48 pixels, if there is one.
        count = struct.unpack("<H", raw[4:6])[0]
        entries = [struct.unpack("<BBBBHHII", raw[6 + 16 * i:22 + 16 * i]) for i in range(count)]
        pngs = [(abs((e[0] or 256) - 48), raw[e[7]:e[7] + e[6]]) for e in entries if raw[e[7]:e[7] + 4] == b"\x89PNG"]
        raw = min(pngs)[1] if pngs else raw
    kinds = ((b"\x89PNG", "png"), (b"\xff\xd8", "jpeg"), (b"GIF8", "gif"), (b"\0\0\1\0", "x-icon"))
    kind = next((name for start, name in kinds if raw.startswith(start)), None)
    if not kind and b"<svg" in raw[:2000] and b"http://www.w3.org/2000/svg" in raw:
        try:
            ElementTree.fromstring(raw)  # A drawing that is cut off would show as a broken picture.
            kind = "svg+xml"
        except ElementTree.ParseError:
            pass
    if kind and len(raw) <= ICON_BYTES:
        return f"data:image/{kind};base64,{base64.b64encode(raw).decode()}"


def icon_of(links):
    """The first icon that works. "" means that the site has none, and None that the site did not say."""
    broken = False
    for link in links:
        try:
            kind, _, inline = link.partition(",")
            raw = fetch(link, tries=1) if not link.startswith("data:") else base64.b64decode(inline) if kind.endswith("base64") else urllib.parse.unquote_to_bytes(inline)
            if picture := as_picture(raw):
                return picture
        except urllib.error.HTTPError as error:
            broken = broken or error.code >= 500
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, ValueError, struct.error):
            broken = True
    return None if broken else ""


def look(host):
    """The title of the page that a stranger gets at this host, the day of its kitshn release, if it names one,
    and the addresses of its icons.
    The title "" is an answer without a public page, such as a login. None is no answer at all."""
    url = f"https://{host}/"
    try:
        socket.getaddrinfo(host, 443)
    except OSError:
        return None, "", []
    opener = urllib.request.build_opener(NoRedirect)
    for n in range(3):
        try:
            for _ in range(4):
                try:
                    with opener.open(urllib.request.Request(url, headers=AGENT), timeout=10) as r:
                        kind = r.headers.get("Content-Type", "")
                        release = re.match(r"(20\d\d)(\d\d)(\d\d)(\d\d)(\d\d)", r.headers.get("x-kitshn-release", ""))
                        day = "{}-{}-{}T{}:{}".format(*release.groups()) if release else ""
                        if "application/pdf" in kind:
                            return host, day, []
                        if "text/html" not in kind:
                            return "", "", []
                        page = r.read(200_000).decode(errors="ignore")
                        title = re.search(r"<title[^>]*>([^<]*)", page, re.I)
                        icons = [urllib.parse.urljoin(url, i) for i in icon_links(page)] + [f"https://{host}/favicon.ico"]
                        return html.unescape(title[1]).strip() if title and title[1].strip() else host, day, icons
                except urllib.error.HTTPError as e:
                    target = urllib.parse.urljoin(url, e.headers.get("Location") or "")
                    if e.code not in (301, 302, 303, 307, 308) or host_of(target) != host_of(url) or re.search(r"/auth|log-?in|sign_?in", target):
                        if e.code < 500:
                            return "", "", []
                        raise
                    url = target
            return "", "", []
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, ValueError):
            time.sleep(2 * n)
    return None, "", []


def kitshn_state():
    """What kitshn shows to this run. GitHub proves who the run is, so there is no key, and kitshn answers with public cards only."""
    ask = f"{os.environ['ACTIONS_ID_TOKEN_REQUEST_URL']}&audience={KITSHN}"
    token = json.loads(fetch(ask, headers={"Authorization": f"bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"}))["value"]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    return json.loads(fetch(f"{KITSHN}/deploy/op/state.read", b"{}", headers))["data"]


def mark(host):
    """data.json is public, so a site that Yarden took off the page stays in there as a hash only."""
    return hashlib.sha256(host.encode()).hexdigest()[:16]


def public_hosts(state):
    rooms = {r["id"]: r["name"] for r in state["rooms"]}
    found, off, source = set(), set(), {}
    for card in state["cards"]:
        open_to_all = card["publicView"] and any(g["leafId"] == "everyone" for g in card["grants"])
        preview = any(link["relation"] == "preview_of" for link in card["links"])
        if not open_to_all or preview:
            continue
        texts = [c["config"].get(k) for c in card["capabilities"].values() for k in ("hostname", "hostnames", "address")]
        texts += [f["value"] for f in (card["status"] or {}).get("facts", []) if f["label"] == "Address"]
        hosts = {h.lower() for t in texts if t for h in ([t] if isinstance(t, str) else t) if re.fullmatch(r"[\w.-]+\.\w+", h)}
        shown = rooms.get(card["roomId"], "Private") not in HIDDEN_ROOMS or hosts & SHOWN
        if shown and not any(map(hidden, hosts)):
            found |= hosts
            # The id of a card that a repository deploys holds the number of that repository.
            if number := re.match(r"app-.*?-(\d{6,})(-|$)", card["id"]):
                source |= dict.fromkeys(hosts, int(number[1]))
        else:
            off |= hosts
    if not found:
        raise RuntimeError("kitshn shows no public site")
    return {"shown": sorted(found), "off": sorted(map(mark, off - found)), "repos": source}


def certificates(domain):
    """Hosts with a certificate of their own, from the public log. This finds sites that run outside kitshn."""
    try:
        found = json.loads(fetch(f"https://api.certspotter.com/v1/issuances?domain={domain}&include_subdomains=true&expand=dns_names", tries=2))
        return {name for entry in found for name in entry["dns_names"] if "*" not in name}
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        print(f"::warning::the certificate log failed, so a new site outside kitshn can be missing today: {error}")
        return set()


def sites(data):
    """Every site that a stranger can open. A site that was ever found is checked again each day."""
    gh, known = data["github"]["data"], data.get("sites", {}).get("data", {})
    domain = host_of(gh["website"])
    repos = {f"{r['name'].lower()}.{domain}": r for r in gh["repos"] if not r["isFork"] and re.fullmatch(r"[\w-]+", r["name"])}
    homes = {host_of(r["homepageUrl"]) for r in repos.values() if r["homepageUrl"] and not r["isArchived"]}
    # Another domain in a homepage field can belong to somebody else, so only domains that kitshn serves count.
    mine = {".".join(h.split(".")[-2:]) for h in data["kitshn"]["data"]["shown"]} | {domain}
    hosts = {*known, *data["kitshn"]["data"]["shown"], *certificates(domain), f"www.{domain}"}
    hosts |= {h for h in homes if ".".join(h.split(".")[-2:]) in mine} | {h for h, r in repos.items() if not r["isArchived"]}
    shown, off = set(data["kitshn"]["data"]["shown"]), set(data["kitshn"]["data"]["off"])
    skip = {h for h in hosts if mark(h) in off} | {h for h, r in repos.items() if h not in SHOWN and ( r["isArchived"] or NOT_FOR_STRANGERS.search(r["description"] or ""))}
    hosts = sorted(h for h in hosts if not hidden(h) and not NOT_A_SITE.search(h) and h not in skip and h != domain)

    with cf.ThreadPoolExecutor(24) as pool:
        answers = dict(zip(hosts, pool.map(look, hosts)))
        icons = dict(zip(hosts, pool.map(lambda h: icon_of(answers[h][2]) if answers[h][0] else None, hosts)))
    titles = {host: title for host, (title, _, _) in answers.items()}
    numbers = {r["databaseId"]: r for r in gh["repos"]}
    by_name = {r["name"].lower(): r for r in gh["repos"] if not r["isFork"]}
    private = json.loads(os.environ.get("ACCOUNT_NUMBERS") or "{}").get("private_last", {})

    def repo_of(host):
        number = data["kitshn"]["data"].get("repos", {}).get(host)
        repo = numbers.get(number) or repos.get(host) or by_name.get(host) or by_name.get((titles[host] or "").lower())
        return repo or next((r for r in gh["repos"] if not r["isFork"] and host_of(r["homepageUrl"] or "") == host), {})

    def last_commit(host):
        """The day of the last commit behind a site. A site without a repository has the day of its last release, if known."""
        number = data["kitshn"]["data"].get("repos", {}).get(host)
        return repo_of(host).get("last") or private.get(str(number)) or answers[host][1] or known.get(host, {}).get("changed", "")

    # One site can answer at several hosts, with the same title or the same first word. Keep the shortest one.
    best, seen = [], set()
    for host in sorted((h for h in hosts if titles[h]), key=lambda h: (len(h), h)):
        names = {titles[host], host.split(".")[0]}
        if not names & seen:
            best.append(host)
        seen |= names
    if not best:
        raise RuntimeError("no site answered, so the check itself is broken")
    today, result = NOW.strftime("%Y-%m-%d"), {}
    for host in hosts:
        was, title = known.get(host, {}), titles[host]
        if not was and not title:
            continue
        entry = {"changed": last_commit(host), "repo": repo_of(host).get("nameWithOwner", ""), "title": title or was["title"], "live": host in best, "kitshn": host in shown or was.get("kitshn", False),
                 "since": was.get("since") or (repos[host]["createdAt"][:10] if host in repos else today)}
        # A site that kitshn no longer shows was closed on purpose, so it gets no sign.
        broken = title is None and (host in shown or not entry["kitshn"]) or title == "" and host in shown
        if broken and (was.get("live") or was.get("down")) and not {entry["title"], host.split(".")[0]} & seen:
            entry["down"] = was.get("down", today)
        entry["icon"] = was.get("icon", "") if icons[host] is None else icons[host]
        result[host] = entry
    # Two sites with the same icon show the default icon of a tool, which says nothing about them.
    shown_icons = [e["icon"] for e in result.values() if e["live"]]
    for entry in result.values():
        if shown_icons.count(entry["icon"]) > 1:
            entry["icon"] = ""
    return result


# An icon file near the top of a repository, such as public/favicon.svg. Deeper ones are art of a game or a test.
ICON_FILE = re.compile(r"^(?:[^/]+/){0,3}(favicon|app-?icon|icon|logo)(?:[-_]?\d+(?:x\d+)?)?\.(svg|png|ico)$", re.I)


def project_icons(data):
    """The icon of each project of this week. Most have one on their site, and the rest is looked up in the repository."""
    on_site = {s["repo"]: s["icon"] for s in data["sites"]["data"].values() if s.get("icon") and s.get("repo")}
    week = [r["nameWithOwner"] for r in data["github"]["data"]["repos"] if r["week"]]
    headers = {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"}

    last = data.get("icons", {}).get("data", {})

    def find(name):
        try:
            return on_site.get(name) or in_files(name)
        except Exception as error:  # An icon is decoration, so it never stops the page.
            print(f"::warning::no answer about the icon of {name}, keeping the last one: {error}")
            return last.get(name, "")

    def in_files(name):
        files = json.loads(fetch(f"https://api.github.com/repos/{name}/git/trees/HEAD?recursive=1", headers=headers))["tree"]
        found = [(f["path"], ICON_FILE.match(f["path"])) for f in files if f.get("size", ICON_BYTES + 1) <= ICON_BYTES]
        # A favicon is made for a small place. Then SVG before a photo, and the file nearest to the top.
        best = sorted((m[1].lower() != "favicon", m[2].lower() != "svg", path.count("/"), path) for path, m in found if m)
        return icon_of([f"https://raw.githubusercontent.com/{name}/HEAD/{urllib.parse.quote(path)}" for *_, path in best[:3]]) or last.get(name, "") * bool(best)

    with cf.ThreadPoolExecutor(6) as pool:
        return {name: icon for name, icon in zip(week, pool.map(find, week)) if icon}


def main():
    data = json.loads(DATA.read_text()) if DATA.exists() else {}
    stamp = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")

    def refresh(name, load, merge=False):
        try:
            new = load()
            # A download that happened stays true, even if one answer leaves out a project.
            if merge:
                new = {**data.get(name, {}).get("data", {}), **new}
            data[name] = {"at": stamp, "data": new}
        except Exception as error:  # Any failure keeps the last answer. render.py marks it when it gets old.
            print(f"::warning::{name} failed, keeping the last answer: {error}")
            if name not in data:
                sys.exit(f"{name} has no earlier answer to keep")

    before = data.get("github", {}).get("data", {})
    with cf.ThreadPoolExecutor(4) as pool:
        first = [("github", lambda: rise(before, github())), ("modrinth", modrinth, True), ("tap", tap), ("kitshn", lambda: public_hosts(kitshn_state()))]
        list(pool.map(lambda s: refresh(*s), first))
        gh = data["github"]["data"]
        second = [("sites", lambda: sites(data)), ("curseforge", lambda: curseforge(data), True), ("releases", lambda: releases(gh), True)]
        list(pool.map(lambda s: refresh(*s), second))
    refresh("icons", lambda: project_icons(data))
    account(data)
    DATA.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
