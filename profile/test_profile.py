import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect
import draw
import render
import shop


class Profile(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(collect.DATA.read_text())
        for source in self.data.values():
            source["at"] = collect.ago(0)
        root = Path(tempfile.mkdtemp())
        (root / "profile").mkdir()
        (root / "profile/intro.md").write_text("Hello")
        for module, name, value in ((render, "HERE", root / "profile"), (draw, "IMG", root / "profile/img")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.readme = root / "README.md"
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(root / "out"), "ACCOUNT_NUMBERS": ""}).start()
        self.output = root / "out"

    def page(self, data):
        render.build(data)
        return self.readme.read_text()

    def test_fresh_numbers_have_no_warning(self):
        self.assertNotIn("are old", self.page(self.data))
        self.assertEqual(self.output.read_text(), "old=\n")

    def test_one_old_source_is_reported(self):
        self.data["tap"]["at"] = collect.ago(4)
        self.assertIn("**Some of these numbers are old.**", self.page(self.data))
        self.assertEqual(self.output.read_text(), "old=tap\n")

    def test_a_new_site_appears_by_itself(self):
        self.data["sites"]["data"]["brand-new.yarden-zamir.com"] = {"since": "2099-01-01", "title": "A <b>new</b> site", "live": True}
        page = self.page(self.data)
        self.assertIn('<a href="https://brand-new.yarden-zamir.com/">', page)
        self.assertNotIn("<b>new", page)

    def test_a_site_that_is_down_has_no_ticket(self):
        self.data["sites"]["data"]["tick3d.yarden-zamir.com"]["live"] = False
        self.assertNotIn("https://tick3d.yarden-zamir.com", self.page(self.data))

    def test_an_empty_account_still_draws(self):
        self.data["github"]["data"]["repos"] = []
        self.page(self.data)

    def test_hidden_sites_stay_out(self):
        for host in ("www.shahar-zamir.com", "example.yarden-zamir.com", "shahar-zamir.yarden-zamir.com"):
            self.assertTrue(collect.hidden(host), host)
        self.assertFalse(collect.hidden("tick3d.yarden-zamir.com"))
        for host in ("pr.1.tick3d.yarden-zamir.com", "tal-raz-com-pr-3.yarden-zamir.com", "nimble-comet-55.yarden-zamir.com", "climbing-old.yarden-zamir.com"):
            self.assertTrue(collect.NOT_A_SITE.search(host), host)
        for host in ("free-oracle-vps.yarden-zamir.com", "gr52.yarden-zamir.com", "kitshn.com"):
            self.assertFalse(collect.NOT_A_SITE.search(host), host)

    def test_only_public_cards_in_shown_rooms_count(self):
        def card(host, room="a", public=True, who="everyone", links=()):
            return {"publicView": public, "grants": [{"leafId": who}], "links": [{"relation": x} for x in links], "roomId": room, "id": "app-thing-1234567-prod",
                    "capabilities": {"workload": {"config": {"hostname": host}}}, "status": None}
        rooms = [{"id": "a", "name": "Public sites"}, {"id": "b", "name": "Archive"}]
        cards = [card("yes.example"), card("closed.example", public=False), card("friend.example", who="dana"), card("old.example", "b"),
                 card("unknown.example", "c"), card("preview.example", links=["preview_of"]), card("shahar-zamir.com"), card("money.yarden-zamir.com", "b")]
        found = collect.public_hosts({"rooms": rooms, "cards": cards})
        self.assertEqual(found["shown"], ["money.yarden-zamir.com", "yes.example"])
        self.assertEqual(found["repos"]["yes.example"], 1234567)
        self.assertIn(collect.mark("old.example"), found["off"])
        self.assertNotIn("old.example", json.dumps(found))

    def check(self, known, answers, shown=(), off=(), icons={}):
        """Runs the site check with made-up answers, and returns the entries by host."""
        self.data["github"]["data"]["repos"] = []
        self.data["sites"] = {"data": known}
        self.data["kitshn"]["data"] = {"shown": ["up.yarden-zamir.com", *shown], "off": [collect.mark(h) for h in off]}
        answers = {"up.yarden-zamir.com": "Up"} | answers
        with mock.patch.object(collect, "certificates", return_value=set()), mock.patch.object(collect, "look", side_effect=lambda h: (answers.get(h), "", icons.get(h, []))):
            return collect.sites(self.data)

    def test_a_site_that_is_down_says_back_soon_for_three_days(self):
        host = "shop.yarden-zamir.com"
        was = {host: {"title": "Shop", "live": True, "since": "2026-01-01", "kitshn": False}}
        first = self.check(was, {host: None})[host]
        self.assertEqual((first["live"], first["down"]), (False, collect.NOW.strftime("%Y-%m-%d")))
        self.data = json.loads(collect.DATA.read_text())
        for source in self.data.values():
            source["at"] = collect.ago(0)
        for days, ticket in ((0, True), (2, True), (3, False), (9, False)):
            self.data["sites"]["data"][host] = first | {"down": collect.ago(days)[:10]}
            self.assertEqual("back soon" in self.page(self.data), ticket, days)
        again = self.check({host: first}, {host: "Shop"})[host]
        self.assertTrue(again["live"])
        self.assertNotIn("down", again)

    def test_a_site_that_yarden_takes_off_the_map_gets_no_sign(self):
        host = "shop.yarden-zamir.com"
        was = {host: {"title": "Shop", "live": True, "since": "2026-01-01", "kitshn": True}}
        self.assertNotIn(host, self.check(was, {host: "Shop"}, off=[host]))  # Moved to Archive, still open.
        self.assertNotIn("down", self.check(was, {host: ""})[host])  # Made private, so a login answers.
        self.assertIn("down", self.check(was, {host: None}, shown=[host])[host])  # Still on the map, but broken.

    def test_every_project_of_the_week_has_a_box(self):
        for n in (0, 1, 13, 14, 18, 30, 37):
            week = [{"name": f"thing-{i}", "nameWithOwner": f"me/thing-{i}", "week": n - i} for i in range(n)]
            p = draw.Picture(shop.WIDE, 0, draw.LIGHT, "")
            empty = draw.Picture(shop.WIDE, 0, draw.LIGHT, "")
            shop.checkout(p, week, "working")
            shop.checkout(empty, [], "working")
            boxes = sum(part.startswith("<rect") for part in p.parts) - sum(part.startswith("<rect") for part in empty.parts)
            self.assertEqual(boxes, n + min(n, shop.NAMED), n)  # A big box has a lid, which is a second shape.

    def test_a_fork_with_commits_is_on_the_belt(self):
        fork = next(r for r in self.data["github"]["data"]["repos"] if r["isFork"])
        fork |= {"name": "my-fork", "week": 0}
        self.assertNotIn("my-fork", self.page(self.data))
        fork["week"] = 7
        self.assertIn("my-fork 7", self.page(self.data))

    def test_a_site_shows_its_own_icon(self):
        png = lambda n: b"\x89PNG" + bytes([n])
        files = {"a": png(1), "b": png(2), "c": png(2), "d": b"<html>no icon</html>"}
        hosts = {name: f"{name}.yarden-zamir.com" for name in "abcde"}
        icons = {hosts[n]: [n] for n in "abcd"} | {hosts["e"]: ["down"]}
        was = {hosts["e"]: {"title": "E", "live": True, "since": "2026-01-01", "icon": "data:old"}}

        def fetch(link, tries):
            if link == "down":
                raise TimeoutError
            return files[link]
        with mock.patch.object(collect, "fetch", side_effect=fetch):
            found = self.check(was | {hosts[n]: {"title": n, "live": True, "since": "2026-01-01"} for n in "abcd"},
                               {host: name.upper() for name, host in hosts.items()}, icons=icons)
        self.assertEqual(found[hosts["a"]]["icon"], collect.as_picture(png(1)))
        self.assertEqual([found[hosts[n]]["icon"] for n in "bcd"], ["", "", ""])  # Two share one, and one has none.
        self.assertEqual(found[hosts["e"]]["icon"], "data:old")  # The icon did not answer today, so the last one stays.

    def test_a_project_icon_comes_from_its_site_or_its_files(self):
        files = ["mod/a/b/c/icon.png", "docs/icon.png", "web/public/favicon.ico", "public/favicon.svg", "src/icons.svg"]
        self.data["github"]["data"]["repos"] = [{"nameWithOwner": f"me/{n}", "week": w} for n, w in (("site", 2), ("files", 1), ("quiet", 0), ("bare", 1))]
        self.data["sites"]["data"] = {"site.example": {"repo": "me/site", "icon": "data:site"}}
        asked = []

        def fetch(link, headers=None, tries=4):
            asked.append(link)
            if "/git/trees/" in link:
                return json.dumps({"tree": [{"path": f, "size": 99} for f in (files if "me/files" in link else [])]}).encode()
            return b"\x89PNG" + link.encode()
        with mock.patch.object(collect, "fetch", side_effect=fetch), mock.patch.dict("os.environ", {"GITHUB_TOKEN": "x"}):
            icons = collect.project_icons(self.data)
        self.assertEqual((sorted(icons), icons["me/site"]), (["me/files", "me/site"], "data:site"))
        self.assertIn("https://raw.githubusercontent.com/me/files/HEAD/public/favicon.svg", asked)
        self.data["icons"] = {"data": {"me/files": "data:last"}}
        with mock.patch.object(collect, "fetch", side_effect=collect.http.client.IncompleteRead(b"")), mock.patch.dict("os.environ", {"GITHUB_TOKEN": "x"}):
            self.assertEqual(collect.project_icons(self.data), {"me/site": "data:site", "me/files": "data:last"})

    def test_an_icon_inside_the_page(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>'
        page = f"""<link rel="icon" href='data:image/svg+xml,{svg}' /><title>x</title>"""
        with mock.patch.object(collect, "fetch", side_effect=AssertionError):
            self.assertTrue(collect.icon_of(collect.icon_links(page)).startswith("data:image/svg+xml;base64,"))
        self.assertIsNone(collect.as_picture(svg[:-6].encode()))

    def test_the_best_icon_comes_first(self):
        page = """<link rel="apple-touch-icon" href="/big.png"><link rel=icon sizes="16x16" href=/16.png><link rel="icon" sizes="48x48" href="/48.png">
                  <link rel="mask-icon" href="/mask.svg"><link rel="stylesheet" href="/x.css"><link rel="shortcut icon" type="image/svg+xml" href='/a.svg?x=1&amp;y=2'>"""
        self.assertEqual(collect.icon_links(page), ["/a.svg?x=1&y=2", "/48.png", "/16.png", "/big.png"])

    def test_the_newest_commit_comes_first(self):
        sites = {f"{n}.yarden-zamir.com": {"title": n, "live": True, "since": "2026-12-26", "changed": day}
                 for n, day in (("aaa", ""), ("bbb", "2026-12-01"), ("ccc", "2026-12-25"))}
        self.data["sites"]["data"] = sites
        page = self.page(self.data)
        self.assertEqual(sorted(sites, key=lambda h: page.index(f'"https://{h}/"')), ["ccc.yarden-zamir.com", "bbb.yarden-zamir.com", "aaa.yarden-zamir.com"])

    def test_a_dead_project_with_a_new_commit_rises_for_a_week(self):
        repo = {"nameWithOwner": "Yarden-zamir/eldritch-gpt", "isFork": False, "createdAt": "2020-01-01", "last": "2023-06-13"}
        alive = repo | {"last": collect.ago(0)}
        now = collect.rise({"repos": [repo]}, {"repos": [alive]})
        self.assertIn(repo["nameWithOwner"], now["risen"])
        self.assertIn(repo["nameWithOwner"], collect.rise(now, {"repos": [alive]})["risen"])
        now["risen"] = {repo["nameWithOwner"]: collect.ago(8)[:10]}
        self.assertEqual(collect.rise(now, {"repos": [alive]})["risen"], {})
        self.data["github"]["data"]["risen"] = {repo["nameWithOwner"]: collect.ago(0)[:10]}
        self.page(self.data)

    def test_the_cat_has_a_mood_for_every_day(self):
        today = dt.date(2026, 12, 26)
        days = lambda *counts: [[str(today - dt.timedelta(days=len(counts) - 1 - i)), n] for i, n in enumerate(counts)]
        for counts, mood in (((5, 0, 0), "asleep"), ((5, 0, 0, 0, 0), "holiday"), ((0, 9, 0), "bored"), ((9, 10, 3), "working"),
                             ((0, 2, 50), "focused"), ((0, 100, 0), "amazed"), ((0, 0, 300), "overclocked")):
            self.assertEqual(shop.mood(days(*counts), "2014-07-16", False, today), mood)
        self.assertEqual(shop.mood(days(0, 0), "2014-07-16", True, today), "spooked")
        self.assertEqual(shop.mood(days(0, 0), "2014-12-26", True, today), "party")

    def test_old_account_numbers_are_reported(self):
        self.data["account"]["at"] = collect.ago(4)
        self.page(self.data)
        self.assertEqual(self.output.read_text(), "old=account\n")

    def test_a_broken_source_keeps_its_answer(self):
        path = Path(tempfile.mkdtemp()) / "data.json"
        path.write_text(json.dumps(self.data))
        broken = mock.Mock(side_effect=RuntimeError("down"))
        names = ("github", "modrinth", "tap", "sites", "curseforge", "releases", "kitshn_state", "project_icons")
        with mock.patch.multiple(collect, DATA=path, **{n: broken for n in names}):
            collect.main()
        self.assertEqual(json.loads(path.read_text()), self.data)


if __name__ == "__main__":
    unittest.main()
