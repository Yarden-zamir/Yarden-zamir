import copy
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
        mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(root / "out")}).start()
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

    def test_a_new_project_appears_by_itself(self):
        repo = copy.deepcopy(next(r for r in self.data["github"]["data"]["repos"] if r["name"] == "tick3d"))
        repo |= dict(name="brand-new", nameWithOwner="Yarden-zamir/brand-new", description="A thing that <b>nobody</b> saw before", recent=99999)
        self.data["github"]["data"]["repos"].append(repo)
        self.data["sites"]["data"][repo["nameWithOwner"]] = "https://brand-new.example"
        page = self.draw(self.data)
        self.assertIn('<a href="https://brand-new.example">', page)
        self.assertNotIn("<b>", page)

    def test_an_empty_account_still_draws(self):
        self.data["github"]["data"]["repos"] = []
        self.draw(self.data)

    def test_other_peoples_sites_stay_out(self):
        page = self.draw(self.data)
        for name in ("noamzamir", "tal-raz", "wadiara", "shahar"):
            self.assertNotIn(name, page)

    def test_hidden_hosts_are_never_checked(self):
        with mock.patch("urllib.request.build_opener", side_effect=AssertionError):
            self.assertFalse(collect.is_live("https://www.shahar-zamir.com"))
            self.assertFalse(collect.is_live("https://example.yarden-zamir.com"))

    def test_names_leave_the_sentence(self):
        self.assertEqual(render.tidy("Create: Prepare to Dye an odd modpack about dye", "Create-Prepare-to-Dye-2"), "An odd modpack about dye")
        self.assertEqual(render.tidy("Riffle: a personal news reader", "riffle"), "A personal news reader")

    def test_a_broken_source_keeps_its_answer(self):
        path = Path(tempfile.mkdtemp()) / "data.json"
        path.write_text(json.dumps(self.data))
        broken = mock.Mock(side_effect=RuntimeError("down"))
        names = ("github", "modrinth", "tap", "sites", "curseforge", "releases")
        with mock.patch.multiple(collect, DATA=path, **{n: broken for n in names}):
            collect.main()
        self.assertEqual(json.loads(path.read_text()), self.data)


if __name__ == "__main__":
    unittest.main()
