import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import collect
import render


class Profile(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(collect.DATA.read_text())
        for source in self.data.values():
            source["at"] = collect.ago(0)
        root = Path(tempfile.mkdtemp())
        (root / "profile").mkdir()
        (root / "profile/intro.md").write_text("Hello")
        for name, value in (("HERE", root / "profile"), ("IMG", root / "profile/img")):
            patch = mock.patch.object(render, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.readme = root / "README.md"
        self.addCleanup(mock.patch.stopall)
        mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(root / "out"), "ACCOUNT_NUMBERS": ""}).start()
        self.output = root / "out"

    def draw(self, data):
        render.build(data)
        return self.readme.read_text()

    def test_fresh_numbers_have_no_warning(self):
        self.assertNotIn("are old", self.draw(self.data))
        self.assertEqual(self.output.read_text(), "old=\n")

    def test_one_old_source_is_reported(self):
        self.data["tap"]["at"] = collect.ago(4)
        self.assertIn("**Some of these numbers are old.**", self.draw(self.data))
        self.assertEqual(self.output.read_text(), "old=tap\n")

    def test_a_new_site_appears_by_itself(self):
        self.data["sites"]["data"]["brand-new.yarden-zamir.com"] = {"since": "2099-01-01", "title": "A <b>new</b> site", "live": True}
        page = self.draw(self.data)
        self.assertIn('<a href="https://brand-new.yarden-zamir.com/">', page)
        self.assertNotIn("<b>new", page)

    def test_a_site_that_is_down_has_no_ticket(self):
        self.data["sites"]["data"]["tick3d.yarden-zamir.com"]["live"] = False
        self.assertNotIn("https://tick3d.yarden-zamir.com", self.draw(self.data))

    def test_an_empty_account_still_draws(self):
        self.data["github"]["data"]["repos"] = []
        self.draw(self.data)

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
            return {"publicView": public, "grants": [{"leafId": who}], "links": [{"relation": x} for x in links], "roomId": room,
                    "capabilities": {"workload": {"config": {"hostname": host}}}, "status": None}
        rooms = [{"id": "a", "name": "Public sites"}, {"id": "b", "name": "Archive"}]
        cards = [card("yes.example"), card("closed.example", public=False), card("friend.example", who="dana"), card("old.example", "b"),
                 card("unknown.example", "c"), card("preview.example", links=["preview_of"]), card("shahar-zamir.com"), card("money.yarden-zamir.com", "b")]
        self.assertEqual(collect.public_hosts({"rooms": rooms, "cards": cards}), ["money.yarden-zamir.com", "yes.example"])

    def test_old_account_numbers_are_reported(self):
        self.data["account"]["at"] = collect.ago(4)
        self.draw(self.data)
        self.assertEqual(self.output.read_text(), "old=account\n")

    def test_a_broken_source_keeps_its_answer(self):
        path = Path(tempfile.mkdtemp()) / "data.json"
        path.write_text(json.dumps(self.data))
        broken = mock.Mock(side_effect=RuntimeError("down"))
        names = ("github", "modrinth", "tap", "sites", "curseforge", "releases", "kitshn_state")
        with mock.patch.multiple(collect, DATA=path, **{n: broken for n in names}):
            collect.main()
        self.assertEqual(json.loads(path.read_text()), self.data)


if __name__ == "__main__":
    unittest.main()
