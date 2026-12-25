"""Collects the public data behind the profile page into profile/data.json.

Needs no secret of its own: GITHUB_TOKEN is the token that GitHub makes for each run. It cannot
read private repositories, so no private name can reach the page.
Each source keeps its last good answer and its date. One broken source never empties the page.
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LOGIN = "Yarden-zamir"
OWNERS = [LOGIN, "game-design-driven"]
TAP = "https://brew.yarden-zamir.com/drill-404.json"
HIDDEN = ["example.yarden-zamir.com", "shahar-zamir.com"]  # Each entry also hides its subdomains.
IGNORED_HEADLINES = {"chore: add MIT license"}  # A housekeeping pass, not work on a project.
RECENT_DAYS = 90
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
        except (urllib.error.URLError, TimeoutError, ConnectionError):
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
pageInfo{hasNextPage endCursor} nodes{name nameWithOwner description homepageUrl isFork isArchived createdAt primaryLanguage{name} releases{totalCount}}}}}"""


def github():
    user = graphql("""query($login:String!){user(login:$login){id websiteUrl contributionsCollection{contributionCalendar{
        totalContributions weeks{firstDay contributionDays{contributionCount}}}}}}""", login=LOGIN)["user"]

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
            f'recent:history(since:$since,author:{{id:$id}}){{totalCount}} last:history(first:3,author:{{id:$id}}){{totalCount nodes{{committedDate messageHeadline}}}}}}}}}}}}'
            for i, r in enumerate(chunk))
        data = graphql(f"query($since:GitTimestamp!,$id:ID!){{{fields}}}", since=ago(RECENT_DAYS), id=user["id"])
        for i, r in enumerate(chunk):
            target = ((data[f"r{i}"] or {}).get("defaultBranchRef") or {}).get("target") or {}
            last = target.get("last", {"totalCount": 0, "nodes": []})
            r["recent"] = target.get("recent", {"totalCount": 0})["totalCount"]
            r["commits"] = last["totalCount"]
            r["last"] = next((c["committedDate"] for c in last["nodes"] if c["messageHeadline"] not in IGNORED_HEADLINES), "")

    with cf.ThreadPoolExecutor(4) as pool:
        repos = [r for rs in pool.map(repos_of, OWNERS) for r in rs]
        list(pool.map(commits_of, [repos[i:i + 10] for i in range(0, len(repos), 10)]))
    if not repos:
        raise RuntimeError("GitHub returned no repositories")
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = [[w["firstDay"], sum(d["contributionCount"] for d in w["contributionDays"])] for w in calendar["weeks"]]
    return {"website": user["websiteUrl"] or "", "contributions": calendar["totalContributions"], "weeks": weeks, "repos": repos}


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


def is_live(url):
    """True when a stranger gets a page there. A redirect to another host is a login or a move."""
    host = host_of(url)
    if any(host == h or host.endswith("." + h) for h in HIDDEN):
        return False
    try:
        socket.getaddrinfo(urllib.parse.urlparse(url).hostname, 443)
    except OSError:
        return False
    opener = urllib.request.build_opener(NoRedirect)
    for n in range(3):
        try:
            for _ in range(4):
                try:
                    with opener.open(urllib.request.Request(url, headers=AGENT), timeout=10) as r:
                        return "text/html" in r.headers.get("Content-Type", "")
                except urllib.error.HTTPError as e:
                    target = urllib.parse.urljoin(url, e.headers.get("Location") or "")
                    if e.code not in (301, 302, 303, 307, 308) or host_of(target) != host or re.search(r"/auth|log-?in|sign_?in", target):
                        if e.code < 500:
                            return False
                        raise
                    url = target
            return False
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            time.sleep(2 * n)
    return False


def readme_links(repo):
    """Links in the README of a repo to a host that starts with its name, such as kitshn.com for kitshn."""
    try:
        text = fetch(f"https://raw.githubusercontent.com/{repo['nameWithOwner']}/HEAD/README.md", tries=2).decode(errors="ignore")
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return []
    hosts = [host_of(u) for u in re.findall(r"https?://[^\s)>\"'`\]]+", text)]
    return [f"https://{h}" for h in dict.fromkeys(hosts) if h.split(".")[0] == repo["name"].lower()]


def sites(gh):
    """The address where each project is open to everybody. New projects need no entry anywhere."""
    domain = host_of(gh["website"])
    repos = [r for r in gh["repos"] if not r["isFork"] and not r["isArchived"] and "." not in r["name"]]
    # A template can point at the site of the project it came from. That site belongs to the project.
    named = {f"{r['name'].lower()}.{domain}" for r in repos}

    def find(r):
        own = f"{r['name'].lower()}.{domain}"
        home = r["homepageUrl"] or ""
        candidates = [home] if home and host_of(home) != domain and (host_of(home) == own or host_of(home) not in named) else []
        for url in dict.fromkeys(c for c in [*candidates, f"https://{own}"] if c):
            if is_live(url):
                return url
        return next((u for u in readme_links(r) if is_live(u)), None)

    with cf.ThreadPoolExecutor(24) as pool:
        found = dict(zip((r["nameWithOwner"] for r in repos), pool.map(find, repos)))
    found = {k: v for k, v in found.items() if v}
    if not found:
        raise RuntimeError("no site answered, so the check itself is broken")
    return found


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

    with cf.ThreadPoolExecutor(3) as pool:
        first = [("github", github), ("modrinth", modrinth, True), ("tap", tap)]
        list(pool.map(lambda s: refresh(*s), first))
        gh = data["github"]["data"]
        second = [("sites", lambda: sites(gh)), ("curseforge", lambda: curseforge(data), True), ("releases", lambda: releases(gh), True)]
        list(pool.map(lambda s: refresh(*s), second))
    DATA.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
