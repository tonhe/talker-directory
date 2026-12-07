"""Only talkers the feed sees up get a file, and their ids hold while they are away."""
import os
import unittest

from helpers import TempBuild, all_up, load_json

ONLINE = ["bar", "foo", "shared-a", "shared-b"]


def listing(tb, sub, suffix):
    return sorted(n[:-len(suffix)] for n in os.listdir(tb.path(sub)) if n.endswith(suffix))


class OnlineTest(unittest.TestCase):
    def setUp(self):
        self.tb = TempBuild()
        self.addCleanup(self.tb.cleanup)

    def test_offline_talkers_get_no_files(self):
        self.assertTrue(self.tb.run())
        self.assertEqual(listing(self.tb, "talkers", ".json"), ONLINE)
        self.assertEqual(listing(self.tb, "notes", ".md"), ["bar", "foo"])
        self.assertEqual([t["id"] for t in load_json(self.tb.path("index.json"))["talkers"]], ONLINE)
        self.assertIn("castle", load_json(self.tb.path("data", "ids.json")))

    def test_going_offline_deletes_files_and_return_restores_them(self):
        self.assertTrue(self.tb.run(active=all_up()))
        castle = self.tb.snapshot()[os.path.join("talkers", "castle.json")]
        ids = load_json(self.tb.path("data", "ids.json"))
        self.assertTrue(self.tb.run())
        self.assertFalse(os.path.exists(self.tb.path("talkers", "castle.json")))
        self.assertEqual(load_json(self.tb.path("data", "ids.json")), ids)
        self.assertTrue(self.tb.run(active=all_up()))
        self.assertEqual(self.tb.snapshot()[os.path.join("talkers", "castle.json")], castle)
        self.assertEqual(load_json(self.tb.path("data", "ids.json")), ids)

    def test_merged_talker_online_keeps_its_file(self):
        self.tb.set_merges({"shared-b": "shared-a"})
        self.assertTrue(self.tb.run())
        self.assertEqual(self.tb.talker("shared-b")["mergedInto"], "shared-a")
        ids = [t["id"] for t in load_json(self.tb.path("index.json"))["talkers"]]
        self.assertEqual(ids, ["bar", "foo", "shared-a"])

    def test_other_files_in_output_dirs_left_alone(self):
        self.assertTrue(self.tb.run())
        keep = [self.tb.path("talkers", "README"), self.tb.path("talkers", "x.json.bak"),
                self.tb.path("notes", "x.txt")]
        for p in keep:
            with open(p, "w", encoding="utf-8") as f:
                f.write("keep\n")
        self.assertTrue(self.tb.run(force=True))
        for p in keep:
            self.assertTrue(os.path.exists(p), p)


if __name__ == "__main__":
    unittest.main()
